"""Paired stochastic M1 recovery with source-propagated background."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import ArrayLike, NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer.m1_background_ablation import M1BackgroundAblationConfig
from arspectwin.infer.m1_counts import (
    detector_count_standard_deviation_counts,
    make_m1_log_expected_count_forward,
)
from arspectwin.infer.m1_source_background_recovery import ARMS, Arm, _with_source_background
from arspectwin.infer.multistart import MultiStartResult, fit_wls_multistart
from arspectwin.instrument import (
    GaussianLineInstrumentOperator,
    GeneralSpectrometerModel,
    load_general_spectrometer_config,
    sample_detector,
)
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_scenario_sweep import M1ScenarioSpec
from arspectwin.simulate.m1_source_continuum import validate_m1_source_continuum

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
NoiseMode = Literal["off", "shot_only", "shot_read"]
Status = Literal[
    "recovered",
    "boundary_limited",
    "disabled",
    "source_unavailable",
    "insufficient_pixels",
    "expected_saturated_fit_pixel",
    "saturated_fit_pixel",
    "fit_failed",
]
METHOD = "paired_source_background_poisson_read_adc_noise_wls"


class M1SourceBackgroundNoiseConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    ensemble_id: str = Field(min_length=1)
    noise_mode: NoiseMode
    seed: int = Field(ge=0, le=2**32 - 1)
    replicates_per_scenario: int = Field(ge=1, le=256)
    scenario_ids: tuple[str, ...] = Field(min_length=1, max_length=64)
    exposure_s: float | None = Field(default=None, gt=0.0)

    @model_validator(mode="after")
    def unique_scenarios(self) -> M1SourceBackgroundNoiseConfig:
        if len(set(self.scenario_ids)) != len(self.scenario_ids) or any(
            not item for item in self.scenario_ids
        ):
            raise ValueError("noise ensemble scenario IDs must be unique and nonempty")
        if len(self.scenario_ids) * self.replicates_per_scenario > 512:
            raise ValueError("noise ensemble exceeds 512 scenario draws")
        return self


@dataclass(frozen=True)
class M1SourceBackgroundNoiseAttempt:
    scenario_id: str
    replicate_index: int
    arm: Arm
    attempt_index: int
    status: str
    initial_parameters: tuple[float, ...]
    fitted_parameters: tuple[float, ...] | None
    chi_square: float | None
    evaluations: int | None
    error_type: str | None
    error_message: str | None


@dataclass(frozen=True)
class M1SourceBackgroundNoiseRow:
    scenario_id: str
    replicate_index: int
    arm: Arm
    status: Status
    fit_pixel_count: int
    successful_attempts: int
    chi_square: float | None
    relative_error: tuple[float, float, float] | None
    fitted_source_amplitude_W_m2_sr_m: float | None
    best_on_boundary: bool | None
    inconsistent_solutions: bool | None


@dataclass(frozen=True)
class M1SourceBackgroundNoise:
    config: M1SourceBackgroundNoiseConfig
    input_files: tuple[tuple[str, Path, str], ...]
    pixel_centers_m: FloatArray
    fit_masks: BoolArray
    sampled_counts: FloatArray
    estimated_physical: FloatArray
    rows: tuple[M1SourceBackgroundNoiseRow, ...]
    attempts: tuple[M1SourceBackgroundNoiseAttempt, ...]


@dataclass(frozen=True)
class WrittenM1SourceBackgroundNoise:
    directory: Path
    arrays_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1SourceBackgroundNoise:
    row_count: int
    solved_count: int
    boundary_limited_count: int
    manifest_file_sha256: str


def load_m1_source_background_noise_config(
    path: str | Path,
) -> M1SourceBackgroundNoiseConfig:
    payload: Any = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("M1 source-background noise config must be a YAML mapping")
    return M1SourceBackgroundNoiseConfig.model_validate(payload)


def sample_m1_detector_counts(
    mean_counts: ArrayLike,
    model: GeneralSpectrometerModel,
    mode: NoiseMode,
    rng: np.random.Generator,
) -> FloatArray:
    """Apply existing shot/read sampler and the generic detector's ADC rule."""
    mean = np.asarray(mean_counts, dtype=np.float64)
    if mean.ndim != 1 or not np.all(np.isfinite(mean)) or np.any(mean < 0.0):
        raise ValueError("detector mean counts must be finite, one-dimensional, non-negative")
    if mean.shape != model.pixel_centers_m.shape:
        raise ValueError("detector mean counts must match the model pixel grid")
    if mode == "off":
        return mean.copy()
    if mode not in {"shot_only", "shot_read"}:
        raise ValueError("unknown M1 detector noise mode")
    read_std = model.read_noise_std_counts if mode == "shot_read" else 0.0
    sampled = sample_detector(mean, read_std, rng)
    maximum_code = float(2**model.adc_bits - 1)
    codes = np.rint(np.clip(sampled / model.full_well_counts, 0.0, 1.0) * maximum_code)
    counts = np.asarray(codes * model.full_well_counts / maximum_code, dtype=np.float64)
    if model.bad_pixel_indices:
        counts[np.asarray(model.bad_pixel_indices, dtype=np.int64)] = 0.0
    return counts


def _three(values: FloatArray) -> tuple[float, float, float]:
    if values.shape != (3,) or not np.all(np.isfinite(values)):
        raise ValueError("M1 noisy fit requires three finite physical parameters")
    return float(values[0]), float(values[1]), float(values[2])


def _attempts(
    scenario_id: str, replicate_index: int, arm: Arm, fit: MultiStartResult
) -> tuple[M1SourceBackgroundNoiseAttempt, ...]:
    return tuple(
        M1SourceBackgroundNoiseAttempt(
            scenario_id,
            replicate_index,
            arm,
            item.attempt_index,
            item.status.value,
            tuple(float(x) for x in item.initial_parameters),
            tuple(float(x) for x in item.parameters)
            if item.parameters is not None and np.all(np.isfinite(item.parameters))
            else None,
            item.objective,
            item.evaluations,
            item.error_type,
            item.error_message,
        )
        for item in fit.attempts
    )


def run_m1_source_background_noise(
    source_directory: str | Path,
    config_path: str | Path,
    *,
    source_amplitude_reference_directory: str | Path | None = None,
) -> M1SourceBackgroundNoise:
    """Sample once per replicate and use that same draw in both inverse arms."""
    root = Path(source_directory).resolve()
    valid = validate_m1_source_continuum(root)
    config_file = Path(config_path).resolve()
    config = load_m1_source_background_noise_config(config_file)
    manifest_path = root / "m1-source-continuum.manifest.json"
    arrays_path = root / "m1-source-continuum.npz"
    source = json.loads(manifest_path.read_text(encoding="utf-8"))
    inputs = {item["label"]: item for item in source["input_files"]}
    background = json.loads(Path(inputs["background_manifest"]["path"]).read_text(encoding="utf-8"))
    backend = json.loads(Path(inputs["backend_manifest"]["path"]).read_text(encoding="utf-8"))
    cpu_manifest = json.loads(Path(inputs["cpu_manifest"]["path"]).read_text(encoding="utf-8"))
    fit_config = M1BackgroundAblationConfig.model_validate(background["config"])
    specs = tuple(M1ScenarioSpec.model_validate(x) for x in cpu_manifest["config"]["scenarios"])
    by_id = {spec.scenario_id: index for index, spec in enumerate(specs)}
    if len(by_id) != len(specs) or any(item not in by_id for item in config.scenario_ids):
        raise ValueError("noise ensemble scenario IDs must exist in the CPU source")
    if tuple(x.scenario_id for x in specs) != tuple(backend["scenario_ids"]):
        raise ValueError("noise ensemble CPU/backend scenario order differs")
    reference: dict[str, Any] | None = None
    reference_indices: dict[str, int] = {}
    reference_files: tuple[tuple[str, Path, str], ...] = ()
    if source_amplitude_reference_directory is not None:
        reference_root = Path(source_amplitude_reference_directory).resolve()
        reference_valid = validate_m1_source_continuum(reference_root)
        reference_manifest_path = reference_root / "m1-source-continuum.manifest.json"
        reference_arrays_path = reference_root / "m1-source-continuum.npz"
        reference = json.loads(reference_manifest_path.read_text(encoding="utf-8"))
        reference_indices = {
            row["scenario_id"]: index for index, row in enumerate(reference["rows"])
        }
        reference_inputs = {item["label"]: item for item in reference["input_files"]}
        reference_cpu = json.loads(
            Path(reference_inputs["cpu_manifest"]["path"]).read_text(encoding="utf-8")
        )
        reference_specs = {
            item["scenario_id"]: item for item in reference_cpu["config"]["scenarios"]
        }
        source_preview = yaml.safe_load(
            Path(inputs["preview_config"]["path"]).read_text(encoding="utf-8")
        )
        reference_preview = yaml.safe_load(
            Path(reference_inputs["preview_config"]["path"]).read_text(encoding="utf-8")
        )
        if (
            any(scenario_id not in reference_indices for scenario_id in config.scenario_ids)
            or any(
                reference_specs.get(scenario_id)
                != cpu_manifest["config"]["scenarios"][by_id[scenario_id]]
                for scenario_id in config.scenario_ids
            )
            or any(
                reference_inputs[label]["sha256"] != inputs[label]["sha256"]
                for label in ("atomic_snapshot", "line_selection", "ablation_config")
            )
            or any(
                source_preview[key] != reference_preview[key]
                for key in ("source_wavelength_min_nm", "source_wavelength_max_nm")
            )
            or not reference["background_enabled"]
        ):
            raise ValueError("amplitude reference has different physical scenario or line source")
        reference_files = (
            (
                "amplitude_reference_manifest",
                reference_manifest_path,
                reference_valid.manifest_file_sha256,
            ),
            (
                "amplitude_reference_arrays",
                reference_arrays_path,
                file_sha256(reference_arrays_path),
            ),
        )
    atomic = load_atomic_snapshot(inputs["atomic_snapshot"]["path"])
    selection = load_line_selection(inputs["line_selection"]["path"])
    transitions = match_line_selection(atomic.snapshot, selection)
    if tuple(x.transition_id for x in transitions) != tuple(cpu_manifest["transition_ids"]):
        raise ValueError("noise ensemble transition order differs")
    instrument = load_general_spectrometer_config(inputs["instrument_config"]["path"])
    base_model = instrument.model
    if not instrument.config.simulation_assumption_only or base_model.nonlinearity_curvature != 0.0:
        raise ValueError("noise ensemble requires a simulation-only linear-count instrument")
    exposure_s = config.exposure_s if config.exposure_s is not None else base_model.exposure_s
    exposure_scale = exposure_s / base_model.exposure_s
    model = replace(base_model, exposure_s=exposure_s)
    operator = GaussianLineInstrumentOperator.from_model(
        model, [x.wavelength_nm * 1e-9 for x in transitions]
    )
    with np.load(arrays_path, allow_pickle=False) as arrays:
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        all_masks = np.asarray(arrays["fit_masks"], dtype=np.bool_)
        unit = np.asarray(arrays["unit_source_background_signal_counts"], dtype=np.float64)
        source_counts = np.asarray(arrays["source_background_counts"], dtype=np.float64)
        detector_counts = np.asarray(arrays["detector_background_counts"], dtype=np.float64)
    with np.load(Path(inputs["backend_arrays"]["path"]), allow_pickle=False) as arrays:
        cpu = np.asarray(arrays["cpu_expected_counts"], dtype=np.float64)
    if not np.array_equal(pixel, model.pixel_centers_m) or cpu.shape != all_masks.shape:
        raise ValueError("noise ensemble source and instrument arrays differ")
    unit = unit * exposure_scale
    source_counts = source_counts * exposure_scale
    detector_counts = detector_counts * exposure_scale
    cpu = cpu * exposure_scale
    n = len(config.scenario_ids)
    repeats = config.replicates_per_scenario
    sampled_counts = np.full((n, repeats, pixel.size), np.nan)
    estimates = np.full((n, repeats, 2, 3), np.nan)
    masks = np.zeros((n, pixel.size), dtype=np.bool_)
    rows: list[M1SourceBackgroundNoiseRow] = []
    attempts: list[M1SourceBackgroundNoiseAttempt] = []
    lower = np.asarray(fit_config.lower_bounds, dtype=np.float64)
    upper = np.asarray(fit_config.upper_bounds, dtype=np.float64)
    starts3 = np.log(np.asarray(fit_config.initial_points, dtype=np.float64))
    bounds3 = np.log(lower), np.log(upper)
    for selected_index, scenario_id in enumerate(config.scenario_ids):
        source_index = by_id[scenario_id]
        spec = specs[source_index]
        source_row = source["rows"][source_index]
        mask = all_masks[source_index]
        masks[selected_index] = mask
        count = int(np.count_nonzero(mask))
        amplitude = source_row["source_amplitude_W_m2_sr_m"]
        if reference is not None:
            reference_row = reference["rows"][reference_indices[scenario_id]]
            if reference_row["status"] != "compared":
                raise ValueError("amplitude reference scenario is unavailable")
            amplitude = reference_row["source_amplitude_W_m2_sr_m"]
            source_counts[source_index] = float(amplitude) * unit
        if not source["background_enabled"]:
            base_status: Status | None = "disabled"
        elif source_row["status"] != "compared":
            base_status = "source_unavailable"
        elif count < fit_config.minimum_fit_pixels:
            base_status = "insufficient_pixels"
        elif np.any(
            (cpu[source_index] + source_counts[source_index])[mask] >= model.full_well_counts
        ):
            base_status = "expected_saturated_fit_pixel"
        else:
            base_status = None
        if base_status is None:
            assert amplitude is not None
            peak = float(
                np.max(
                    np.maximum(cpu[source_index] - model.dark_rate_counts_s * model.exposure_s, 0.0)
                )
            )
            midpoint = int(np.argmin(np.abs(pixel - (pixel[0] + pixel[-1]) / 2.0)))
            unit_mid = float(unit[midpoint])
            amp_lower = fit_config.background_amplitude_lower_peak_fraction * peak / unit_mid
            amp_upper = fit_config.background_amplitude_upper_peak_fraction * peak / unit_mid
            amp_starts = float(amplitude) * np.asarray(
                fit_config.initial_background_amplitude_multipliers, dtype=np.float64
            )
            starts4 = np.column_stack((starts3, np.log(amp_starts)))
            bounds4 = (
                np.append(bounds3[0], np.log(amp_lower)),
                np.append(bounds3[1], np.log(amp_upper)),
            )
            if not (0.0 < amp_lower < np.min(amp_starts) <= np.max(amp_starts) < amp_upper):
                raise ValueError("noise ensemble background amplitude bounds are invalid")
            weight_mean = cpu[source_index] + (
                source_counts[source_index]
                if reference is not None else detector_counts[source_index]
            )
            sigma = detector_count_standard_deviation_counts(weight_mean, model)[mask]
            line_forward = make_m1_log_expected_count_forward(
                atomic.snapshot, transitions, operator, fit_mask=mask
            )
            modeled_forward: Callable[[FloatArray], FloatArray] = _with_source_background(
                line_forward, unit[mask]
            )
            expected = cpu[source_index] + source_counts[source_index]
            truth = np.asarray(
                (
                    spec.excitation_temperature_eV,
                    spec.total_upper_column_density_m2,
                    spec.intrinsic_gaussian_sigma_m,
                ),
                dtype=np.float64,
            )
        for replicate_index in range(repeats):
            if base_status is None:
                rng = np.random.default_rng(
                    np.random.SeedSequence([
                        config.seed,
                        reference_indices[scenario_id] if reference is not None else source_index,
                        replicate_index,
                    ])
                )
                sampled = sample_m1_detector_counts(expected, model, config.noise_mode, rng)
                sampled_counts[selected_index, replicate_index] = sampled
                status: Status | None = (
                    "saturated_fit_pixel"
                    if np.any(sampled[mask] >= model.full_well_counts)
                    else None
                )
            else:
                status = base_status
            for arm_index, arm in enumerate(ARMS):
                if status is not None:
                    rows.append(
                        M1SourceBackgroundNoiseRow(
                            scenario_id,
                            replicate_index,
                            arm,
                            status,
                            count,
                            0,
                            None,
                            None,
                            None,
                            None,
                            None,
                        )
                    )
                    continue
                if arm == "source_modeled":
                    starts, bounds, forward = starts4, bounds4, modeled_forward
                else:
                    starts, bounds, forward = starts3, bounds3, line_forward
                fit = fit_wls_multistart(
                    sampled[mask],
                    sigma,
                    forward,
                    initial_points=starts,
                    parameter_scales=np.ones(starts.shape[1]),
                    bounds=bounds,
                    relative_solution_tolerance=fit_config.relative_solution_tolerance_in_log_space,
                )
                attempts.extend(_attempts(scenario_id, replicate_index, arm, fit))
                if fit.best_parameters is None:
                    rows.append(
                        M1SourceBackgroundNoiseRow(
                            scenario_id,
                            replicate_index,
                            arm,
                            "fit_failed",
                            count,
                            fit.successful_attempts,
                            fit.best_objective,
                            None,
                            None,
                            fit.best_solution_on_boundary,
                            fit.inconsistent_solutions,
                        )
                    )
                    continue
                physical = np.exp(fit.best_parameters[:3])
                estimates[selected_index, replicate_index, arm_index] = physical
                rows.append(
                    M1SourceBackgroundNoiseRow(
                        scenario_id,
                        replicate_index,
                        arm,
                        "boundary_limited" if fit.best_solution_on_boundary else "recovered",
                        count,
                        fit.successful_attempts,
                        fit.best_objective,
                        _three((physical - truth) / truth),
                        float(np.exp(fit.best_parameters[3])) if arm_index == 0 else None,
                        fit.best_solution_on_boundary,
                        fit.inconsistent_solutions,
                    )
                )
    source_files = (
        ("source_manifest", manifest_path, valid.manifest_file_sha256),
        ("source_arrays", arrays_path, file_sha256(arrays_path)),
        ("noise_config", config_file, file_sha256(config_file)),
        *reference_files,
        *((label, Path(item["path"]), item["sha256"]) for label, item in inputs.items()),
    )
    return M1SourceBackgroundNoise(
        config,
        source_files,
        pixel,
        masks,
        sampled_counts,
        estimates,
        tuple(rows),
        tuple(attempts),
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_source_background_noise(
    result: M1SourceBackgroundNoise, directory: str | Path
) -> WrittenM1SourceBackgroundNoise:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 noise input changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 source-background noise: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path = root / "m1-source-background-noise.npz"
    manifest_path = root / "m1-source-background-noise.manifest.json"
    np.savez_compressed(
        arrays_path,
        pixel_centers_m=result.pixel_centers_m,
        fit_masks=result.fit_masks,
        sampled_counts=result.sampled_counts,
        estimated_physical=result.estimated_physical,
    )
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "config": result.config.model_dump(mode="json"),
        "arm_order": ARMS,
        "weighting": (
            "fixed_source_template_on_expected_counts"
            if any(label == "amplitude_reference_manifest" for label, _, _ in result.input_files)
            else "fixed_detector_template_on_expected_counts"
        ),
        "source_amplitude_policy": (
            "fixed_reference_source_radiance"
            if any(label == "amplitude_reference_manifest" for label, _, _ in result.input_files)
            else "source_artifact_midpoint_1pct"
        ),
        "sampling": "off_or_poisson_shot_then_gaussian_read_clip_full_well_adc_no_cosmic",
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in result.input_files
        ],
        "rows": [asdict(row) for row in result.rows],
        "attempts": [asdict(item) for item in result.attempts],
        "arrays_file_sha256": file_sha256(arrays_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1SourceBackgroundNoise(root, arrays_path, manifest_path)


def validate_m1_source_background_noise(
    directory: str | Path,
) -> ValidatedM1SourceBackgroundNoise:
    root = Path(directory).resolve()
    manifest_path = root / "m1-source-background-noise.manifest.json"
    arrays_path = root / "m1-source-background-noise.npz"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method") != METHOD
        or payload.get("arm_order") != list(ARMS)
        or payload.get("weighting") not in {
            "fixed_detector_template_on_expected_counts",
            "fixed_source_template_on_expected_counts",
        }
        or payload.get("sampling")
        != "off_or_poisson_shot_then_gaussian_read_clip_full_well_adc_no_cosmic"
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    ):
        raise ValueError("M1 noise manifest identity is invalid")
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("M1 noise arrays hash mismatch")
    config = M1SourceBackgroundNoiseConfig.model_validate(payload.get("config"))
    inputs = payload.get("input_files")
    if not isinstance(inputs, list):
        raise ValueError("M1 noise input identities are invalid")
    by_label = {item["label"]: item for item in inputs}
    if len(by_label) != len(inputs) or not {
        "source_manifest",
        "source_arrays",
        "noise_config",
        "cpu_manifest",
        "backend_arrays",
        "instrument_config",
        "background_manifest",
    }.issubset(by_label):
        raise ValueError("M1 noise input identities are incomplete")
    has_reference = "amplitude_reference_manifest" in by_label
    if has_reference != ("amplitude_reference_arrays" in by_label) or (
        payload.get("source_amplitude_policy", "source_artifact_midpoint_1pct")
        != ("fixed_reference_source_radiance" if has_reference else "source_artifact_midpoint_1pct")
    ) or payload["weighting"] != (
        "fixed_source_template_on_expected_counts"
        if has_reference else "fixed_detector_template_on_expected_counts"
    ):
        raise ValueError("M1 noise amplitude reference policy is inconsistent")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 noise input hash mismatch: {item['label']}")
    if load_m1_source_background_noise_config(by_label["noise_config"]["path"]) != config:
        raise ValueError("M1 noise configuration differs from source")
    validate_m1_source_continuum(Path(by_label["source_manifest"]["path"]).parent)
    source = json.loads(Path(by_label["source_manifest"]["path"]).read_text(encoding="utf-8"))
    cpu = json.loads(Path(by_label["cpu_manifest"]["path"]).read_text(encoding="utf-8"))
    reference: dict[str, Any] | None = None
    reference_indices: dict[str, int] = {}
    if has_reference:
        reference_path = Path(by_label["amplitude_reference_manifest"]["path"])
        if Path(by_label["amplitude_reference_arrays"]["path"]).resolve() != (
            reference_path.parent / "m1-source-continuum.npz"
        ).resolve():
            raise ValueError("M1 noise amplitude reference arrays path differs")
        validate_m1_source_continuum(reference_path.parent)
        reference = json.loads(reference_path.read_text(encoding="utf-8"))
        reference_indices = {
            row["scenario_id"]: index for index, row in enumerate(reference["rows"])
        }
        reference_inputs = {item["label"]: item for item in reference["input_files"]}
        reference_cpu = json.loads(
            Path(reference_inputs["cpu_manifest"]["path"]).read_text(encoding="utf-8")
        )
        source_inputs = {item["label"]: item for item in source["input_files"]}
        source_specs = {item["scenario_id"]: item for item in cpu["config"]["scenarios"]}
        reference_specs = {
            item["scenario_id"]: item for item in reference_cpu["config"]["scenarios"]
        }
        source_preview = yaml.safe_load(
            Path(source_inputs["preview_config"]["path"]).read_text(encoding="utf-8")
        )
        reference_preview = yaml.safe_load(
            Path(reference_inputs["preview_config"]["path"]).read_text(encoding="utf-8")
        )
        if (
            any(scenario_id not in reference_indices for scenario_id in config.scenario_ids)
            or any(
                reference_specs.get(scenario_id) != source_specs.get(scenario_id)
                for scenario_id in config.scenario_ids
            )
            or any(
                reference_inputs[label]["sha256"] != source_inputs[label]["sha256"]
                for label in ("atomic_snapshot", "line_selection", "ablation_config")
            )
            or any(
                source_preview[key] != reference_preview[key]
                for key in ("source_wavelength_min_nm", "source_wavelength_max_nm")
            )
            or not reference["background_enabled"]
        ):
            raise ValueError("M1 noise amplitude reference physical identity differs")
    background = json.loads(
        Path(by_label["background_manifest"]["path"]).read_text(encoding="utf-8")
    )
    fit_config = M1BackgroundAblationConfig.model_validate(background["config"])
    instrument = load_general_spectrometer_config(by_label["instrument_config"]["path"])
    exposure_s = config.exposure_s if config.exposure_s is not None else instrument.model.exposure_s
    exposure_scale = exposure_s / instrument.model.exposure_s
    exposure_model = replace(instrument.model, exposure_s=exposure_s)
    specs = {
        x.scenario_id: x
        for x in (M1ScenarioSpec.model_validate(item) for item in cpu["config"]["scenarios"])
    }
    rows = payload.get("rows")
    attempts = payload.get("attempts")
    n, repeats = len(config.scenario_ids), config.replicates_per_scenario
    if not isinstance(rows, list) or len(rows) != 2 * n * repeats or not isinstance(attempts, list):
        raise ValueError("M1 noise rows or attempts are invalid")
    with np.load(Path(by_label["source_arrays"]["path"]), allow_pickle=False) as arrays:
        source_pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        source_masks = np.asarray(arrays["fit_masks"], dtype=np.bool_)
        source_counts = np.asarray(arrays["source_background_counts"], dtype=np.float64)
        unit_source = np.asarray(
            arrays["unit_source_background_signal_counts"], dtype=np.float64
        )
    with np.load(Path(by_label["backend_arrays"]["path"]), allow_pickle=False) as arrays:
        cpu_counts = np.asarray(arrays["cpu_expected_counts"], dtype=np.float64)
    source_index = {row["scenario_id"]: index for index, row in enumerate(source["rows"])}
    with np.load(arrays_path, allow_pickle=False) as arrays:
        if set(arrays.files) != {
            "pixel_centers_m",
            "fit_masks",
            "sampled_counts",
            "estimated_physical",
        }:
            raise ValueError("M1 noise array fields are invalid")
        pixel, masks = arrays["pixel_centers_m"], arrays["fit_masks"]
        sampled, estimates = arrays["sampled_counts"], arrays["estimated_physical"]
        if (
            not np.array_equal(pixel, source_pixel)
            or masks.shape != (n, pixel.size)
            or masks.dtype != np.dtype("bool")
            or sampled.shape != (n, repeats, pixel.size)
            or estimates.shape != (n, repeats, 2, 3)
        ):
            raise ValueError("M1 noise array shapes are invalid")
        for selected_index, scenario_id in enumerate(config.scenario_ids):
            if scenario_id not in specs or scenario_id not in source_index:
                raise ValueError("M1 noise scenario is absent from source")
            if not np.array_equal(masks[selected_index], source_masks[source_index[scenario_id]]):
                raise ValueError("M1 noise fit mask differs from source")
            spec = specs[scenario_id]
            truth = np.asarray(
                (
                    spec.excitation_temperature_eV,
                    spec.total_upper_column_density_m2,
                    spec.intrinsic_gaussian_sigma_m,
                ),
                dtype=np.float64,
            )
            for replicate_index in range(repeats):
                source_row = source["rows"][source_index[scenario_id]]
                expected_saturated = False
                if (
                    source_row["status"] == "compared"
                    and source["background_enabled"]
                    and int(np.count_nonzero(masks[selected_index]))
                    >= fit_config.minimum_fit_pixels
                ):
                    if reference is not None:
                        reference_row = reference["rows"][reference_indices[scenario_id]]
                        if reference_row["status"] != "compared":
                            raise ValueError("M1 noise amplitude reference scenario unavailable")
                        background_counts = (
                            float(reference_row["source_amplitude_W_m2_sr_m"])
                            * unit_source
                        )
                        seed_index = reference_indices[scenario_id]
                    else:
                        background_counts = source_counts[source_index[scenario_id]]
                        seed_index = source_index[scenario_id]
                    expected_counts = (
                        cpu_counts[source_index[scenario_id]] + background_counts
                    ) * exposure_scale
                    expected_saturated = bool(
                        np.any(
                            expected_counts[masks[selected_index]]
                            >= exposure_model.full_well_counts
                        )
                    )
                    if not expected_saturated:
                        rng = np.random.default_rng(
                            np.random.SeedSequence(
                                [config.seed, seed_index, replicate_index]
                            )
                        )
                        expected_sample = sample_m1_detector_counts(
                            expected_counts, exposure_model, config.noise_mode, rng
                        )
                        if not np.array_equal(
                            sampled[selected_index, replicate_index], expected_sample
                        ):
                            raise ValueError("M1 noise sampled draw differs from seeded detector")
                group_index = 2 * (selected_index * repeats + replicate_index)
                group = rows[group_index : group_index + 2]
                if [row["arm"] for row in group] != list(ARMS) or any(
                    row["scenario_id"] != scenario_id or row["replicate_index"] != replicate_index
                    for row in group
                ):
                    raise ValueError("M1 noise row order is invalid")
                for arm_index, row in enumerate(group):
                    status = row["status"]
                    if expected_saturated and status != "expected_saturated_fit_pixel":
                        raise ValueError("M1 noise expected saturation status disagrees")
                    estimate = estimates[selected_index, replicate_index, arm_index]
                    if row["fit_pixel_count"] != int(np.count_nonzero(masks[selected_index])):
                        raise ValueError("M1 noise pixel count disagrees")
                    if status in {"recovered", "boundary_limited"}:
                        if not np.all(np.isfinite(sampled[selected_index, replicate_index])):
                            raise ValueError("M1 noise sampled counts are invalid")
                        if not np.all(np.isfinite(estimate)) or np.any(estimate <= 0.0):
                            raise ValueError("M1 noise recovered estimate is invalid")
                        if not np.allclose(
                            row["relative_error"],
                            (estimate - truth) / truth,
                            rtol=1e-10,
                            atol=1e-10,
                        ):
                            raise ValueError("M1 noise relative error disagrees")
                        if (status == "boundary_limited") != row["best_on_boundary"]:
                            raise ValueError("M1 noise boundary status disagrees")
                        if arm_index == 0 and not (
                            row["fitted_source_amplitude_W_m2_sr_m"] is not None
                            and row["fitted_source_amplitude_W_m2_sr_m"] > 0.0
                        ):
                            raise ValueError("M1 noise modeled amplitude is invalid")
                        if arm_index == 1 and row["fitted_source_amplitude_W_m2_sr_m"] is not None:
                            raise ValueError("M1 noise ignored arm has fitted amplitude")
                    elif status in {
                        "disabled",
                        "source_unavailable",
                        "insufficient_pixels",
                        "expected_saturated_fit_pixel",
                        "saturated_fit_pixel",
                        "fit_failed",
                    }:
                        if not np.isnan(estimate).all():
                            raise ValueError("M1 noise failed estimate must be NaN")
                    else:
                        raise ValueError("M1 noise row status is invalid")
                    if (
                        status
                        in {
                            "disabled",
                            "source_unavailable",
                            "insufficient_pixels",
                            "expected_saturated_fit_pixel",
                        }
                        and not np.isnan(sampled[selected_index, replicate_index]).all()
                    ):
                        raise ValueError("M1 noise unavailable draw must be NaN")
                    expected_attempts = (
                        0
                        if status
                        in {
                            "disabled",
                            "source_unavailable",
                            "insufficient_pixels",
                            "expected_saturated_fit_pixel",
                            "saturated_fit_pixel",
                        }
                        else len(fit_config.initial_points)
                    )
                    actual_attempts = sum(
                        item["scenario_id"] == scenario_id
                        and item["replicate_index"] == replicate_index
                        and item["arm"] == row["arm"]
                        for item in attempts
                    )
                    if actual_attempts != expected_attempts:
                        raise ValueError("M1 noise attempt count disagrees")
    keys = {
        (item["scenario_id"], item["replicate_index"], item["arm"], item["attempt_index"])
        for item in attempts
    }
    if len(keys) != len(attempts) or any(
        item["status"] not in {"success", "optimizer_failed", "exception"}
        or item["arm"] not in ARMS
        or item["scenario_id"] not in config.scenario_ids
        or item["replicate_index"] not in range(repeats)
        or item["attempt_index"] not in range(len(fit_config.initial_points))
        for item in attempts
    ):
        raise ValueError("M1 noise attempt identities are invalid")
    return ValidatedM1SourceBackgroundNoise(
        len(rows),
        sum(row["status"] in {"recovered", "boundary_limited"} for row in rows),
        sum(row["status"] == "boundary_limited" for row in rows),
        file_sha256(manifest_path),
    )
