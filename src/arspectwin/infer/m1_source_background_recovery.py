"""Paired M1 inverse test for source-propagated smooth background."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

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
from arspectwin.infer.multistart import MultiStartResult, fit_wls_multistart
from arspectwin.instrument import GaussianLineInstrumentOperator, load_general_spectrometer_config
from arspectwin.simulate.m1_scenario_sweep import M1ScenarioSpec
from arspectwin.simulate.m1_source_continuum import validate_m1_source_continuum

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
Arm = Literal["source_modeled", "source_ignored"]
Status = Literal[
    "recovered",
    "boundary_limited",
    "disabled",
    "source_unavailable",
    "insufficient_pixels",
    "fit_failed",
]
ARMS: tuple[Arm, Arm] = ("source_modeled", "source_ignored")
METHOD = "source_propagated_background_paired_noise_free_wls_vs_detector_template"


@dataclass(frozen=True)
class M1SourceBackgroundAttempt:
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
class M1SourceBackgroundRow:
    scenario_id: str
    arm: Arm
    status: Status
    fit_pixel_count: int
    successful_attempts: int
    chi_square: float | None
    detector_template_chi_square: float | None
    relative_error: tuple[float, float, float] | None
    shift_from_detector_template: tuple[float, float, float] | None
    shift_from_off: tuple[float, float, float] | None
    fitted_source_amplitude_W_m2_sr_m: float | None
    injected_source_amplitude_W_m2_sr_m: float | None
    best_on_boundary: bool | None
    inconsistent_solutions: bool | None


@dataclass(frozen=True)
class M1SourceBackgroundRecovery:
    input_files: tuple[tuple[str, Path, str], ...]
    pixel_centers_m: FloatArray
    fit_masks: BoolArray
    estimated_physical: FloatArray
    rows: tuple[M1SourceBackgroundRow, ...]
    attempts: tuple[M1SourceBackgroundAttempt, ...]


@dataclass(frozen=True)
class WrittenM1SourceBackgroundRecovery:
    directory: Path
    arrays_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1SourceBackgroundRecovery:
    row_count: int
    solved_count: int
    boundary_limited_count: int
    manifest_file_sha256: str


def _three(values: FloatArray) -> tuple[float, float, float]:
    if values.shape != (3,) or not np.all(np.isfinite(values)):
        raise ValueError("M1 source background requires three finite physical parameters")
    return float(values[0]), float(values[1]), float(values[2])


def _with_source_background(
    line_forward: Callable[[FloatArray], FloatArray], template: FloatArray
) -> Callable[[FloatArray], FloatArray]:
    def forward(parameters: FloatArray) -> FloatArray:
        if parameters.shape != (4,) or not np.all(np.isfinite(parameters)):
            raise ValueError("source-background fit requires four log parameters")
        return np.asarray(
            line_forward(parameters[:3]) + np.exp(parameters[3]) * template,
            dtype=np.float64,
        )

    return forward


def _attempts(
    scenario_id: str, arm: Arm, fit: MultiStartResult
) -> tuple[M1SourceBackgroundAttempt, ...]:
    return tuple(
        M1SourceBackgroundAttempt(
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


def run_m1_source_background_recovery(
    source_directory: str | Path,
) -> M1SourceBackgroundRecovery:
    """Keep the prior mask and weights fixed; change only the source-background profile."""
    root = Path(source_directory).resolve()
    valid = validate_m1_source_continuum(root)
    manifest_path = root / "m1-source-continuum.manifest.json"
    arrays_path = root / "m1-source-continuum.npz"
    source = json.loads(manifest_path.read_text(encoding="utf-8"))
    inputs = {item["label"]: item for item in source["input_files"]}
    background = json.loads(Path(inputs["background_manifest"]["path"]).read_text(encoding="utf-8"))
    backend = json.loads(Path(inputs["backend_manifest"]["path"]).read_text(encoding="utf-8"))
    cpu_manifest = json.loads(Path(inputs["cpu_manifest"]["path"]).read_text(encoding="utf-8"))
    config = M1BackgroundAblationConfig.model_validate(background["config"])
    specs = tuple(M1ScenarioSpec.model_validate(x) for x in cpu_manifest["config"]["scenarios"])
    atomic = load_atomic_snapshot(inputs["atomic_snapshot"]["path"])
    selection = load_line_selection(inputs["line_selection"]["path"])
    transitions = match_line_selection(atomic.snapshot, selection)
    if tuple(x.transition_id for x in transitions) != tuple(cpu_manifest["transition_ids"]):
        raise ValueError("M1 source-background transition order differs")
    if tuple(x.scenario_id for x in specs) != tuple(backend["scenario_ids"]):
        raise ValueError("M1 source-background scenario order differs")
    instrument = load_general_spectrometer_config(inputs["instrument_config"]["path"])
    if not instrument.config.simulation_assumption_only:
        raise ValueError("M1 source-background recovery needs a simulation-only instrument")
    operator = GaussianLineInstrumentOperator.from_model(
        instrument.model, [x.wavelength_nm * 1e-9 for x in transitions]
    )
    with np.load(arrays_path, allow_pickle=False) as arrays:
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        masks = np.asarray(arrays["fit_masks"], dtype=np.bool_)
        unit = np.asarray(arrays["unit_source_background_signal_counts"], dtype=np.float64)
        source_counts = np.asarray(arrays["source_background_counts"], dtype=np.float64)
        detector_counts = np.asarray(arrays["detector_background_counts"], dtype=np.float64)
    with np.load(Path(inputs["backend_arrays"]["path"]), allow_pickle=False) as arrays:
        cpu = np.asarray(arrays["cpu_expected_counts"], dtype=np.float64)
    with np.load(Path(inputs["background_arrays"]["path"]), allow_pickle=False) as arrays:
        previous_estimates = np.asarray(arrays["estimated_physical"], dtype=np.float64)
    if not np.array_equal(pixel, instrument.model.pixel_centers_m):
        raise ValueError("M1 source-background instrument pixel grid differs")
    if cpu.shape != masks.shape or previous_estimates.shape != (len(specs), 3, 3):
        raise ValueError("M1 source-background reference array shapes differ")
    lower = np.asarray(config.lower_bounds, dtype=np.float64)
    upper = np.asarray(config.upper_bounds, dtype=np.float64)
    starts3 = np.log(np.asarray(config.initial_points, dtype=np.float64))
    bounds3 = np.log(lower), np.log(upper)
    estimates = np.full((len(specs), 2, 3), np.nan)
    rows: list[M1SourceBackgroundRow] = []
    attempts: list[M1SourceBackgroundAttempt] = []
    for index, spec in enumerate(specs):
        source_row = source["rows"][index]
        count = int(np.count_nonzero(masks[index]))
        amplitude = source_row["source_amplitude_W_m2_sr_m"]
        prior_rows = background["rows"][3 * index : 3 * index + 3]
        if not source["background_enabled"]:
            status: Status | None = "disabled"
        elif source_row["status"] != "compared":
            status = "source_unavailable"
        elif count < config.minimum_fit_pixels:
            status = "insufficient_pixels"
        else:
            status = None
        if status is not None:
            for arm in ARMS:
                rows.append(
                    M1SourceBackgroundRow(
                        spec.scenario_id,
                        arm,
                        status,
                        count,
                        0,
                        None,
                        None,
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
        assert amplitude is not None
        truth = np.asarray(
            (
                spec.excitation_temperature_eV,
                spec.total_upper_column_density_m2,
                spec.intrinsic_gaussian_sigma_m,
            ),
            dtype=np.float64,
        )
        peak = float(
            np.max(
                np.maximum(
                    cpu[index] - instrument.model.dark_rate_counts_s * instrument.model.exposure_s,
                    0.0,
                )
            )
        )
        unit_mid = float(source_row["target_mid_background_counts"]) / float(amplitude)
        amp_lower = config.background_amplitude_lower_peak_fraction * peak / unit_mid
        amp_upper = config.background_amplitude_upper_peak_fraction * peak / unit_mid
        amp_starts = float(amplitude) * np.asarray(
            config.initial_background_amplitude_multipliers, dtype=np.float64
        )
        if not (0.0 < amp_lower < np.min(amp_starts) <= np.max(amp_starts) < amp_upper):
            raise ValueError("M1 source-background amplitude bounds are invalid")
        mask = masks[index]
        sigma = detector_count_standard_deviation_counts(
            cpu[index] + detector_counts[index], instrument.model
        )[mask]
        observed = cpu[index, mask] + source_counts[index, mask]
        line_forward = make_m1_log_expected_count_forward(
            atomic.snapshot, transitions, operator, fit_mask=mask
        )
        for arm_index, arm in enumerate(ARMS):
            if arm == "source_modeled":
                starts = np.column_stack((starts3, np.log(amp_starts)))
                bounds = (
                    np.append(bounds3[0], np.log(amp_lower)),
                    np.append(bounds3[1], np.log(amp_upper)),
                )
                forward: Callable[[FloatArray], FloatArray] = _with_source_background(
                    line_forward, unit[mask]
                )
                prior_index = 1
            else:
                starts = starts3
                bounds = bounds3
                forward = line_forward
                prior_index = 2
            fit = fit_wls_multistart(
                observed,
                sigma,
                forward,
                initial_points=starts,
                parameter_scales=np.ones(starts.shape[1]),
                bounds=bounds,
                relative_solution_tolerance=config.relative_solution_tolerance_in_log_space,
            )
            attempts.extend(_attempts(spec.scenario_id, arm, fit))
            prior_chi = prior_rows[prior_index]["chi_square"]
            if fit.best_parameters is None:
                rows.append(
                    M1SourceBackgroundRow(
                        spec.scenario_id,
                        arm,
                        "fit_failed",
                        count,
                        fit.successful_attempts,
                        fit.best_objective,
                        prior_chi,
                        None,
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
            previous = previous_estimates[index, prior_index]
            off = previous_estimates[index, 0]
            shift_previous = (
                _three((physical - previous) / truth) if np.all(np.isfinite(previous)) else None
            )
            shift_off = _three((physical - off) / truth) if np.all(np.isfinite(off)) else None
            rows.append(
                M1SourceBackgroundRow(
                    spec.scenario_id,
                    arm,
                    "boundary_limited" if fit.best_solution_on_boundary else "recovered",
                    count,
                    fit.successful_attempts,
                    fit.best_objective,
                    prior_chi,
                    _three((physical - truth) / truth),
                    shift_previous,
                    shift_off,
                    float(np.exp(fit.best_parameters[3])) if arm == "source_modeled" else None,
                    amplitude,
                    fit.best_solution_on_boundary,
                    fit.inconsistent_solutions,
                )
            )
    source_files = (
        ("source_manifest", manifest_path, valid.manifest_file_sha256),
        ("source_arrays", arrays_path, file_sha256(arrays_path)),
        *((label, Path(item["path"]), item["sha256"]) for label, item in inputs.items()),
    )
    return M1SourceBackgroundRecovery(
        source_files, pixel, masks, estimates, tuple(rows), tuple(attempts)
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_source_background_recovery(
    result: M1SourceBackgroundRecovery, directory: str | Path
) -> WrittenM1SourceBackgroundRecovery:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 source-background input changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 source-background recovery: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path = root / "m1-source-background-recovery.npz"
    manifest_path = root / "m1-source-background-recovery.manifest.json"
    np.savez_compressed(
        arrays_path,
        pixel_centers_m=result.pixel_centers_m,
        fit_masks=result.fit_masks,
        estimated_physical=result.estimated_physical,
    )
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "arm_order": ARMS,
        "weighting": "detector_template_on_expected_counts_fixed_across_source_arms",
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
    return WrittenM1SourceBackgroundRecovery(root, arrays_path, manifest_path)


def validate_m1_source_background_recovery(
    directory: str | Path,
) -> ValidatedM1SourceBackgroundRecovery:
    root = Path(directory).resolve()
    manifest_path = root / "m1-source-background-recovery.manifest.json"
    arrays_path = root / "m1-source-background-recovery.npz"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method") != METHOD
        or payload.get("arm_order") != list(ARMS)
        or payload.get("weighting")
        != "detector_template_on_expected_counts_fixed_across_source_arms"
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    ):
        raise ValueError("M1 source-background manifest identity is invalid")
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("M1 source-background arrays hash mismatch")
    inputs = payload.get("input_files")
    if not isinstance(inputs, list):
        raise ValueError("M1 source-background input identities are invalid")
    by_label = {item["label"]: item for item in inputs}
    if len(by_label) != len(inputs) or not {
        "source_manifest",
        "source_arrays",
        "background_manifest",
        "background_arrays",
        "cpu_manifest",
    }.issubset(by_label):
        raise ValueError("M1 source-background input identities are incomplete")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 source-background source hash mismatch: {item['label']}")
    validate_m1_source_continuum(Path(by_label["source_manifest"]["path"]).parent)
    source = json.loads(Path(by_label["source_manifest"]["path"]).read_text(encoding="utf-8"))
    background = json.loads(
        Path(by_label["background_manifest"]["path"]).read_text(encoding="utf-8")
    )
    cpu = json.loads(Path(by_label["cpu_manifest"]["path"]).read_text(encoding="utf-8"))
    config = M1BackgroundAblationConfig.model_validate(background["config"])
    specs = tuple(M1ScenarioSpec.model_validate(x) for x in cpu["config"]["scenarios"])
    rows = payload.get("rows")
    attempts = payload.get("attempts")
    if not isinstance(rows, list) or len(rows) != 2 * len(specs) or not isinstance(attempts, list):
        raise ValueError("M1 source-background rows or attempts are invalid")
    with np.load(Path(by_label["source_arrays"]["path"]), allow_pickle=False) as arrays:
        source_masks = np.asarray(arrays["fit_masks"], dtype=np.bool_)
        source_pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
    with np.load(Path(by_label["background_arrays"]["path"]), allow_pickle=False) as arrays:
        prior_estimates = np.asarray(arrays["estimated_physical"], dtype=np.float64)
    with np.load(arrays_path, allow_pickle=False) as arrays:
        if set(arrays.files) != {"pixel_centers_m", "fit_masks", "estimated_physical"}:
            raise ValueError("M1 source-background array fields are invalid")
        pixel = arrays["pixel_centers_m"]
        masks = arrays["fit_masks"]
        estimates = arrays["estimated_physical"]
        if (
            not np.array_equal(pixel, source_pixel)
            or not np.array_equal(masks, source_masks)
            or masks.shape != (len(specs), pixel.size)
            or estimates.shape != (len(specs), 2, 3)
        ):
            raise ValueError("M1 source-background array shapes disagree")
        for index, spec in enumerate(specs):
            group = rows[2 * index : 2 * index + 2]
            if [row["arm"] for row in group] != list(ARMS) or any(
                row["scenario_id"] != spec.scenario_id for row in group
            ):
                raise ValueError("M1 source-background arm ordering is invalid")
            truth = np.asarray(
                (
                    spec.excitation_temperature_eV,
                    spec.total_upper_column_density_m2,
                    spec.intrinsic_gaussian_sigma_m,
                ),
                dtype=np.float64,
            )
            for arm_index, row in enumerate(group):
                status = row["status"]
                estimate = estimates[index, arm_index]
                prior_index = arm_index + 1
                prior_row = background["rows"][3 * index + prior_index]
                if row["fit_pixel_count"] != int(np.count_nonzero(masks[index])):
                    raise ValueError("M1 source-background pixel count disagrees")
                if (
                    row["injected_source_amplitude_W_m2_sr_m"]
                    != source["rows"][index]["source_amplitude_W_m2_sr_m"]
                ):
                    raise ValueError("M1 source-background injected amplitude disagrees")
                if status in {"recovered", "boundary_limited"}:
                    if not np.all(np.isfinite(estimate)) or np.any(estimate <= 0.0):
                        raise ValueError("M1 source-background recovered estimate is invalid")
                    if not np.allclose(
                        row["relative_error"], (estimate - truth) / truth, rtol=1e-10, atol=1e-10
                    ):
                        raise ValueError("M1 source-background relative error disagrees")
                    for name, reference in (
                        ("shift_from_detector_template", prior_estimates[index, prior_index]),
                        ("shift_from_off", prior_estimates[index, 0]),
                    ):
                        expected = (
                            (estimate - reference) / truth
                            if np.all(np.isfinite(reference))
                            else None
                        )
                        if (expected is None) != (row[name] is None):
                            raise ValueError(f"M1 source-background {name} availability disagrees")
                        if expected is not None and not np.allclose(
                            row[name], expected, rtol=1e-10, atol=1e-10
                        ):
                            raise ValueError(f"M1 source-background {name} disagrees")
                    if arm_index == 0 and not (
                        row["fitted_source_amplitude_W_m2_sr_m"] is not None
                        and row["fitted_source_amplitude_W_m2_sr_m"] > 0.0
                    ):
                        raise ValueError("M1 source-background fitted amplitude is invalid")
                    if arm_index == 1 and row["fitted_source_amplitude_W_m2_sr_m"] is not None:
                        raise ValueError("M1 source-background ignored arm has amplitude")
                    if (status == "boundary_limited") != row["best_on_boundary"]:
                        raise ValueError("M1 source-background boundary status disagrees")
                elif status in {
                    "disabled",
                    "source_unavailable",
                    "insufficient_pixels",
                    "fit_failed",
                }:
                    if not np.isnan(estimate).all():
                        raise ValueError("M1 source-background failed estimate must be NaN")
                else:
                    raise ValueError("M1 source-background status is invalid")
                if row["detector_template_chi_square"] != (
                    None
                    if status in {"disabled", "source_unavailable", "insufficient_pixels"}
                    else prior_row["chi_square"]
                ):
                    raise ValueError("M1 source-background detector reference chi-square disagrees")
                n_attempts = sum(
                    item["scenario_id"] == spec.scenario_id and item["arm"] == row["arm"]
                    for item in attempts
                )
                expected_attempts = (
                    0
                    if status in {"disabled", "source_unavailable", "insufficient_pixels"}
                    else len(config.initial_points)
                )
                if n_attempts != expected_attempts:
                    raise ValueError("M1 source-background attempt count disagrees")
    keys = {(item["scenario_id"], item["arm"], item["attempt_index"]) for item in attempts}
    if len(keys) != len(attempts) or any(
        item["status"] not in {"success", "optimizer_failed", "exception"}
        or item["arm"] not in ARMS
        or item["attempt_index"] not in range(len(config.initial_points))
        for item in attempts
    ):
        raise ValueError("M1 source-background attempt identities are invalid")
    return ValidatedM1SourceBackgroundRecovery(
        len(rows),
        sum(row["status"] in {"recovered", "boundary_limited"} for row in rows),
        sum(row["status"] == "boundary_limited" for row in rows),
        file_sha256(manifest_path),
    )
