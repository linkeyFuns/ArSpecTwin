"""Switchable smooth detector-count background in deterministic M1 recovery."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer.m1_counts import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
    make_m1_log_expected_count_forward,
)
from arspectwin.infer.m1_joint_backend_audit import validate_m1_joint_backend_audit
from arspectwin.infer.multistart import MultiStartResult, fit_wls_multistart
from arspectwin.instrument import GaussianLineInstrumentOperator, load_general_spectrometer_config
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_scenario_sweep import M1ScenarioSpec

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
Arm = Literal["off_reference", "on_modeled", "on_ignored"]
Status = Literal[
    "recovered",
    "boundary_limited",
    "disabled",
    "source_unavailable",
    "insufficient_pixels",
    "fit_failed",
]
ARMS: tuple[Arm, Arm, Arm] = ("off_reference", "on_modeled", "on_ignored")


class M1BackgroundAblationConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    ablation_id: str = Field(min_length=1)
    background_enabled: bool
    background_peak_fraction: float = Field(ge=0.0, lt=0.5)
    background_slope_fraction: float
    background_amplitude_lower_peak_fraction: float = Field(gt=0.0)
    background_amplitude_upper_peak_fraction: float = Field(gt=0.0)
    lower_bounds: tuple[float, float, float]
    upper_bounds: tuple[float, float, float]
    initial_points: tuple[tuple[float, float, float], ...] = Field(min_length=1, max_length=8)
    initial_background_amplitude_multipliers: tuple[float, ...] = Field(min_length=1, max_length=8)
    line_window_half_width_m: float = Field(gt=0.0)
    minimum_fit_pixels: int = Field(ge=5)
    relative_solution_tolerance_in_log_space: float = Field(gt=0.0)

    @model_validator(mode="after")
    def valid_assumptions(self) -> M1BackgroundAblationConfig:
        lower = np.asarray(self.lower_bounds, dtype=np.float64)
        upper = np.asarray(self.upper_bounds, dtype=np.float64)
        starts = np.asarray(self.initial_points, dtype=np.float64)
        multipliers = np.asarray(self.initial_background_amplitude_multipliers, dtype=np.float64)
        fields = (
            self.background_peak_fraction,
            self.background_slope_fraction,
            self.background_amplitude_lower_peak_fraction,
            self.background_amplitude_upper_peak_fraction,
            self.line_window_half_width_m,
            self.relative_solution_tolerance_in_log_space,
        )
        if (
            not np.all(np.isfinite(fields))
            or not np.all(np.isfinite(lower))
            or not np.all(np.isfinite(upper))
            or not np.all(np.isfinite(starts))
            or not np.all(np.isfinite(multipliers))
            or abs(self.background_slope_fraction) >= 1.0
            or self.background_enabled
            and self.background_peak_fraction <= 0.0
            or np.any(lower <= 0.0)
            or np.any(upper <= lower)
            or np.any(starts <= lower)
            or np.any(starts >= upper)
            or np.any(multipliers <= 0.0)
            or self.background_amplitude_lower_peak_fraction >= self.background_peak_fraction
            or self.background_amplitude_upper_peak_fraction <= self.background_peak_fraction
            or np.any(
                self.background_peak_fraction * multipliers
                <= self.background_amplitude_lower_peak_fraction
            )
            or np.any(
                self.background_peak_fraction * multipliers
                >= self.background_amplitude_upper_peak_fraction
            )
        ):
            raise ValueError("invalid M1 detector-background numerical assumptions")
        if len(self.initial_points) != len(self.initial_background_amplitude_multipliers):
            raise ValueError("background amplitude starts must align with physical starts")
        return self


@dataclass(frozen=True)
class M1BackgroundAblationAttempt:
    scenario_id: str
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
class M1BackgroundAblationRow:
    scenario_id: str
    arm: Arm
    status: Status
    fit_pixel_count: int
    successful_attempts: int
    chi_square: float | None
    relative_error: tuple[float, float, float] | None
    shift_from_off: tuple[float, float, float] | None
    fitted_background_amplitude_counts: float | None
    injected_background_amplitude_counts: float
    best_on_boundary: bool | None
    inconsistent_solutions: bool | None


@dataclass(frozen=True)
class M1BackgroundAblation:
    config: M1BackgroundAblationConfig
    input_files: tuple[tuple[str, Path, str], ...]
    pixel_centers_m: FloatArray
    background_shape: FloatArray
    fit_masks: BoolArray
    estimated_physical: FloatArray
    rows: tuple[M1BackgroundAblationRow, ...]
    attempts: tuple[M1BackgroundAblationAttempt, ...]


@dataclass(frozen=True)
class WrittenM1BackgroundAblation:
    directory: Path
    arrays_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1BackgroundAblation:
    row_count: int
    recovered_count: int
    boundary_limited_count: int
    manifest_file_sha256: str


def _background_shape(pixel_centers_m: FloatArray, slope_fraction: float) -> FloatArray:
    """Positive unit-midpoint, linear detector-count template over the full pixel span."""
    pixel = np.asarray(pixel_centers_m, dtype=np.float64)
    if (
        pixel.ndim != 1
        or pixel.size < 2
        or not np.all(np.isfinite(pixel))
        or np.any(np.diff(pixel) <= 0.0)
        or not np.isfinite(slope_fraction)
        or abs(slope_fraction) >= 1.0
    ):
        raise ValueError("invalid detector background pixel grid or slope")
    coordinate = 2.0 * (pixel - 0.5 * (pixel[0] + pixel[-1])) / (pixel[-1] - pixel[0])
    shape = 1.0 + slope_fraction * coordinate
    if np.any(shape <= 0.0):
        raise ValueError("background template must be positive")
    return np.asarray(shape, dtype=np.float64)


def load_m1_background_ablation_config(path: str | Path) -> M1BackgroundAblationConfig:
    payload: Any = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("M1 background config must be a YAML mapping")
    return M1BackgroundAblationConfig.model_validate(payload)


def _attempts(
    scenario_id: str,
    arm: Arm,
    fit: MultiStartResult,
) -> tuple[M1BackgroundAblationAttempt, ...]:
    return tuple(
        M1BackgroundAblationAttempt(
            scenario_id,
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


def _three(values: FloatArray) -> tuple[float, float, float]:
    if values.shape != (3,) or not np.all(np.isfinite(values)):
        raise ValueError("M1 background fit requires three finite physical parameters")
    return float(values[0]), float(values[1]), float(values[2])


def _with_background(
    line_forward: Callable[[FloatArray], FloatArray],
    template: FloatArray,
) -> Callable[[FloatArray], FloatArray]:
    def modeled_forward(parameters: FloatArray) -> FloatArray:
        if parameters.shape != (4,) or not np.all(np.isfinite(parameters)):
            raise ValueError("modeled background requires four log parameters")
        return np.asarray(
            line_forward(parameters[:3]) + np.exp(parameters[3]) * template,
            dtype=np.float64,
        )

    return modeled_forward


def run_m1_background_ablation(
    backend_directory: str | Path,
    config_path: str | Path,
) -> M1BackgroundAblation:
    """Run fixed-mask off, modeled-background, and omitted-background arms."""
    backend_root = Path(backend_directory).resolve()
    backend_valid = validate_m1_joint_backend_audit(backend_root)
    config_file = Path(config_path).resolve()
    config = load_m1_background_ablation_config(config_file)
    backend_manifest_path = backend_root / "m1-joint-backend.manifest.json"
    backend_arrays_path = backend_root / "m1-joint-backend.npz"
    backend = json.loads(backend_manifest_path.read_text(encoding="utf-8"))
    inputs = {item["label"]: item for item in backend["input_files"]}
    cpu_manifest = json.loads(Path(inputs["cpu_manifest"]["path"]).read_text(encoding="utf-8"))
    specs = tuple(M1ScenarioSpec.model_validate(x) for x in cpu_manifest["config"]["scenarios"])
    if tuple(x.scenario_id for x in specs) != tuple(backend["scenario_ids"]):
        raise ValueError("M1 background CPU/backend scenario order differs")
    atomic = load_atomic_snapshot(inputs["atomic_snapshot"]["path"])
    selection = load_line_selection(inputs["line_selection"]["path"])
    transitions = match_line_selection(atomic.snapshot, selection)
    if tuple(x.transition_id for x in transitions) != tuple(cpu_manifest["transition_ids"]):
        raise ValueError("M1 background transition order differs")
    instrument = load_general_spectrometer_config(inputs["instrument_config"]["path"])
    if not instrument.config.simulation_assumption_only:
        raise ValueError("M1 background ablation needs a simulation-only instrument")
    operator = GaussianLineInstrumentOperator.from_model(
        instrument.model, [x.wavelength_nm * 1e-9 for x in transitions]
    )
    with np.load(backend_arrays_path, allow_pickle=False) as arrays:
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        cpu = np.asarray(arrays["cpu_expected_counts"], dtype=np.float64)
    if not np.array_equal(pixel, instrument.model.pixel_centers_m):
        raise ValueError("M1 background pixel grid differs")
    shape = _background_shape(pixel, config.background_slope_fraction)
    lower = np.asarray(config.lower_bounds, dtype=np.float64)
    upper = np.asarray(config.upper_bounds, dtype=np.float64)
    starts3 = np.log(np.asarray(config.initial_points, dtype=np.float64))
    bounds3 = (np.log(lower), np.log(upper))
    truth = np.array(
        [
            (
                x.excitation_temperature_eV,
                x.total_upper_column_density_m2,
                x.intrinsic_gaussian_sigma_m,
            )
            for x in specs
        ],
        dtype=np.float64,
    )
    if np.any(truth <= lower) or np.any(truth >= upper):
        raise ValueError("M1 background truth lies outside configured interior bounds")
    line_window = np.any(
        np.abs(pixel[:, None] - operator.line_centers_m[None, :])
        <= config.line_window_half_width_m,
        axis=1,
    )
    masks = np.zeros(cpu.shape, dtype=np.bool_)
    estimates = np.full((len(specs), 3, 3), np.nan)
    rows: list[M1BackgroundAblationRow] = []
    attempts: list[M1BackgroundAblationAttempt] = []
    dark = instrument.model.dark_rate_counts_s * instrument.model.exposure_s
    for index, spec in enumerate(specs):
        scenario_id = spec.scenario_id
        source_ok = backend["rows"][index]["status"] in {"within_tolerance", "outside_tolerance"}
        peak = float(np.max(np.maximum(cpu[index] - dark, 0.0))) if source_ok else 0.0
        amplitude = config.background_peak_fraction * peak if config.background_enabled else 0.0
        if not source_ok:
            for arm in ARMS:
                rows.append(
                    M1BackgroundAblationRow(
                        scenario_id,
                        arm,
                        "source_unavailable",
                        0,
                        0,
                        None,
                        None,
                        None,
                        None,
                        amplitude,
                        None,
                        None,
                    )
                )
            continue
        on_observation = cpu[index] + amplitude * shape
        mask = (
            line_window
            & detector_count_fit_mask(cpu[index], instrument.model)
            & detector_count_fit_mask(on_observation, instrument.model)
        )
        masks[index] = mask
        count = int(np.count_nonzero(mask))
        if count < config.minimum_fit_pixels or peak <= 0.0:
            for arm in ARMS:
                status: Status = (
                    "disabled"
                    if arm != "off_reference" and not config.background_enabled
                    else "insufficient_pixels"
                )
                rows.append(
                    M1BackgroundAblationRow(
                        scenario_id,
                        arm,
                        status,
                        count,
                        0,
                        None,
                        None,
                        None,
                        None,
                        amplitude,
                        None,
                        None,
                    )
                )
            continue
        sigma = detector_count_standard_deviation_counts(on_observation, instrument.model)[mask]
        line_forward = make_m1_log_expected_count_forward(
            atomic.snapshot, transitions, operator, fit_mask=mask
        )
        off_physical: FloatArray | None = None
        for arm_index, arm in enumerate(ARMS):
            if arm != "off_reference" and not config.background_enabled:
                rows.append(
                    M1BackgroundAblationRow(
                        scenario_id,
                        arm,
                        "disabled",
                        count,
                        0,
                        None,
                        None,
                        None,
                        None,
                        amplitude,
                        None,
                        None,
                    )
                )
                continue
            if arm == "on_modeled":
                lower_amp = config.background_amplitude_lower_peak_fraction * peak
                upper_amp = config.background_amplitude_upper_peak_fraction * peak
                amp_starts = amplitude * np.asarray(
                    config.initial_background_amplitude_multipliers, dtype=np.float64
                )
                starts = np.column_stack((starts3, np.log(amp_starts)))
                bounds = (
                    np.append(bounds3[0], np.log(lower_amp)),
                    np.append(bounds3[1], np.log(upper_amp)),
                )

                forward: Callable[[FloatArray], FloatArray] = _with_background(
                    line_forward, shape[mask]
                )
            else:
                starts = starts3
                bounds = bounds3
                forward = line_forward
            observation = cpu[index, mask] if arm == "off_reference" else on_observation[mask]
            fit = fit_wls_multistart(
                observation,
                sigma,
                forward,
                initial_points=starts,
                parameter_scales=np.ones(starts.shape[1]),
                bounds=bounds,
                relative_solution_tolerance=config.relative_solution_tolerance_in_log_space,
            )
            attempts.extend(_attempts(scenario_id, arm, fit))
            if fit.best_parameters is None:
                rows.append(
                    M1BackgroundAblationRow(
                        scenario_id,
                        arm,
                        "fit_failed",
                        count,
                        fit.successful_attempts,
                        fit.best_objective,
                        None,
                        None,
                        None,
                        amplitude,
                        fit.best_solution_on_boundary,
                        fit.inconsistent_solutions,
                    )
                )
                continue
            physical = np.exp(fit.best_parameters[:3])
            estimates[index, arm_index] = physical
            if arm == "off_reference":
                off_physical = physical
            relative = _three((physical - truth[index]) / truth[index])
            shift = (
                _three((physical - off_physical) / truth[index])
                if off_physical is not None
                else None
            )
            fitted_amp = float(np.exp(fit.best_parameters[3])) if arm == "on_modeled" else None
            rows.append(
                M1BackgroundAblationRow(
                    scenario_id,
                    arm,
                    "boundary_limited" if fit.best_solution_on_boundary else "recovered",
                    count,
                    fit.successful_attempts,
                    fit.best_objective,
                    relative,
                    shift,
                    fitted_amp,
                    amplitude,
                    fit.best_solution_on_boundary,
                    fit.inconsistent_solutions,
                )
            )
    source_files = (
        ("backend_manifest", backend_manifest_path, backend_valid.manifest_file_sha256),
        ("backend_arrays", backend_arrays_path, file_sha256(backend_arrays_path)),
        ("ablation_config", config_file, file_sha256(config_file)),
        *((label, Path(item["path"]), item["sha256"]) for label, item in inputs.items()),
    )
    return M1BackgroundAblation(
        config,
        source_files,
        pixel,
        shape,
        masks,
        estimates,
        tuple(rows),
        tuple(attempts),
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_background_ablation(
    result: M1BackgroundAblation,
    directory: str | Path,
) -> WrittenM1BackgroundAblation:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 background source changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 background ablation: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path = root / "m1-background-ablation.npz"
    manifest_path = root / "m1-background-ablation.manifest.json"
    np.savez_compressed(
        arrays_path,
        pixel_centers_m=result.pixel_centers_m,
        background_shape=result.background_shape,
        fit_masks=result.fit_masks,
        estimated_physical=result.estimated_physical,
    )
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": "detector_count_additive_smooth_template_three_arm_noise_free_wls",
        "background_interpretation": "assumed_detector_level_counts_not_plasma_continuum_radiance",
        "arm_order": ARMS,
        "config": result.config.model_dump(mode="json"),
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
    return WrittenM1BackgroundAblation(root, arrays_path, manifest_path)


def validate_m1_background_ablation(directory: str | Path) -> ValidatedM1BackgroundAblation:
    root = Path(directory).resolve()
    manifest_path = root / "m1-background-ablation.manifest.json"
    arrays_path = root / "m1-background-ablation.npz"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method")
        != "detector_count_additive_smooth_template_three_arm_noise_free_wls"
        or payload.get("background_interpretation")
        != "assumed_detector_level_counts_not_plasma_continuum_radiance"
        or payload.get("arm_order") != list(ARMS)
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    ):
        raise ValueError("M1 background manifest identity is invalid")
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("M1 background arrays hash mismatch")
    config = M1BackgroundAblationConfig.model_validate(payload.get("config"))
    rows = payload.get("rows")
    attempts = payload.get("attempts")
    if not isinstance(rows, list) or len(rows) % 3 != 0 or not isinstance(attempts, list):
        raise ValueError("M1 background rows or attempts are invalid")
    inputs = payload.get("input_files")
    if not isinstance(inputs, list):
        raise ValueError("M1 background source identities are invalid")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 background source hash mismatch: {item['label']}")
    cpu_source = next(item for item in inputs if item["label"] == "cpu_manifest")
    cpu_manifest = json.loads(Path(cpu_source["path"]).read_text(encoding="utf-8"))
    backend_source = next(item for item in inputs if item["label"] == "backend_manifest")
    backend_manifest = json.loads(Path(backend_source["path"]).read_text(encoding="utf-8"))
    cpu_arrays_source = next(item for item in inputs if item["label"] == "cpu_arrays")
    with np.load(Path(cpu_arrays_source["path"]), allow_pickle=False) as source_arrays:
        cpu_expected = np.asarray(source_arrays["expected_linear_counts"], dtype=np.float64)
    instrument_source = next(item for item in inputs if item["label"] == "instrument_config")
    instrument = load_general_spectrometer_config(instrument_source["path"])
    dark = instrument.model.dark_rate_counts_s * instrument.model.exposure_s
    specs = tuple(
        M1ScenarioSpec.model_validate(item) for item in cpu_manifest["config"]["scenarios"]
    )
    if len(specs) * 3 != len(rows):
        raise ValueError("M1 background scenario count differs from CPU source")
    if cpu_expected.shape[0] != len(specs):
        raise ValueError("M1 background CPU source count differs")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        if set(arrays.files) != {
            "pixel_centers_m",
            "background_shape",
            "fit_masks",
            "estimated_physical",
        }:
            raise ValueError("M1 background array fields are invalid")
        pixel = arrays["pixel_centers_m"]
        shape = arrays["background_shape"]
        masks = arrays["fit_masks"]
        estimates = arrays["estimated_physical"]
        n = len(rows) // 3
        if (
            pixel.ndim != 1
            or shape.shape != pixel.shape
            or masks.shape != (n, pixel.size)
            or masks.dtype != np.dtype("bool")
            or estimates.shape != (n, 3, 3)
            or not np.allclose(shape, _background_shape(pixel, config.background_slope_fraction))
        ):
            raise ValueError("M1 background arrays are invalid")
        for scenario_index in range(n):
            group = rows[3 * scenario_index : 3 * scenario_index + 3]
            if [row["arm"] for row in group] != list(ARMS) or any(
                row["scenario_id"] != specs[scenario_index].scenario_id for row in group
            ):
                raise ValueError("M1 background arm ordering is invalid")
            truth = np.array(
                (
                    specs[scenario_index].excitation_temperature_eV,
                    specs[scenario_index].total_upper_column_density_m2,
                    specs[scenario_index].intrinsic_gaussian_sigma_m,
                ),
                dtype=np.float64,
            )
            source_success = backend_manifest["rows"][scenario_index]["status"] in {
                "within_tolerance",
                "outside_tolerance",
            }
            expected_amplitude = (
                config.background_peak_fraction
                * float(np.max(np.maximum(cpu_expected[scenario_index] - dark, 0.0)))
                if source_success and config.background_enabled
                else 0.0
            )
            for arm_index, row in enumerate(group):
                if not np.isclose(
                    row["injected_background_amplitude_counts"],
                    expected_amplitude,
                    rtol=1e-10,
                    atol=1e-10,
                ):
                    raise ValueError("M1 background injected amplitude disagrees with source")
                if row["fit_pixel_count"] != int(np.count_nonzero(masks[scenario_index])):
                    raise ValueError("M1 background mask count disagrees")
                estimate = estimates[scenario_index, arm_index]
                if row["status"] in {"recovered", "boundary_limited"}:
                    if not np.all(np.isfinite(estimate)) or np.any(estimate <= 0.0):
                        raise ValueError("M1 background recovered estimate is invalid")
                    expected_relative = (estimate - truth) / truth
                    if not np.allclose(
                        row["relative_error"], expected_relative, rtol=1e-10, atol=1e-10
                    ):
                        raise ValueError("M1 background relative error disagrees with estimate")
                    off = estimates[scenario_index, 0]
                    expected_shift = (estimate - off) / truth if np.all(np.isfinite(off)) else None
                    if (expected_shift is None) != (row["shift_from_off"] is None):
                        raise ValueError("M1 background reference shift availability disagrees")
                    if expected_shift is not None and not np.allclose(
                        row["shift_from_off"], expected_shift, rtol=1e-10, atol=1e-10
                    ):
                        raise ValueError("M1 background reference shift disagrees")
                    if arm_index == 1 and (
                        row["fitted_background_amplitude_counts"] is None
                        or row["fitted_background_amplitude_counts"] <= 0.0
                    ):
                        raise ValueError("M1 background modeled amplitude is invalid")
                    if arm_index != 1 and row["fitted_background_amplitude_counts"] is not None:
                        raise ValueError("M1 background unmodeled arm has fitted amplitude")
                    if (row["status"] == "boundary_limited") != row["best_on_boundary"]:
                        raise ValueError("M1 background boundary status disagrees")
                elif row["status"] in {
                    "disabled",
                    "source_unavailable",
                    "insufficient_pixels",
                    "fit_failed",
                }:
                    if not np.isnan(estimate).all():
                        raise ValueError("M1 background failed estimate must be NaN")
                else:
                    raise ValueError("M1 background status is invalid")
    keys = {(item["scenario_id"], item["arm"], item["attempt_index"]) for item in attempts}
    if len(keys) != len(attempts) or any(
        item["status"] not in {"success", "optimizer_failed", "exception"}
        or item["arm"] not in ARMS
        or item["attempt_index"] not in range(len(config.initial_points))
        for item in attempts
    ):
        raise ValueError("M1 background attempt identities are invalid")
    for row in rows:
        expected = (
            0
            if row["status"] in {"disabled", "source_unavailable", "insufficient_pixels"}
            else len(config.initial_points)
        )
        if (
            sum(
                item["scenario_id"] == row["scenario_id"] and item["arm"] == row["arm"]
                for item in attempts
            )
            != expected
        ):
            raise ValueError("M1 background attempt count disagrees")
    return ValidatedM1BackgroundAblation(
        len(rows),
        sum(row["status"] in {"recovered", "boundary_limited"} for row in rows),
        sum(row["status"] == "boundary_limited" for row in rows),
        file_sha256(manifest_path),
    )
