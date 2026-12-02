"""Noise-free M1 recovery comparison: full-CPU spectra versus fast-self spectra."""

from __future__ import annotations

import hashlib
import json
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
RecoveryStatus = Literal["recovered", "source_unavailable", "insufficient_pixels", "fit_failed"]
ObservationKind = Literal["fast_self", "full_cpu"]


class M1JointRecoveryBiasConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    recovery_id: str = Field(min_length=1)
    lower_bounds: tuple[float, float, float]
    upper_bounds: tuple[float, float, float]
    initial_points: tuple[tuple[float, float, float], ...] = Field(min_length=1, max_length=8)
    line_window_half_width_m: float = Field(gt=0.0)
    minimum_fit_pixels: int = Field(ge=4)
    relative_solution_tolerance_in_log_space: float = Field(gt=0.0)

    @model_validator(mode="after")
    def valid_numerical_assumptions(self) -> M1JointRecoveryBiasConfig:
        lower = np.asarray(self.lower_bounds, dtype=np.float64)
        upper = np.asarray(self.upper_bounds, dtype=np.float64)
        starts = np.asarray(self.initial_points, dtype=np.float64)
        if (
            not np.all(np.isfinite(lower))
            or not np.all(np.isfinite(upper))
            or not np.all(np.isfinite(starts))
            or np.any(lower <= 0.0)
            or np.any(upper <= lower)
            or np.any(starts <= lower)
            or np.any(starts >= upper)
            or not np.isfinite(self.line_window_half_width_m)
            or not np.isfinite(self.relative_solution_tolerance_in_log_space)
        ):
            raise ValueError("M1 joint recovery bounds and starts must be finite and interior")
        return self


@dataclass(frozen=True)
class M1JointRecoveryAttempt:
    scenario_id: str
    observation_kind: ObservationKind
    attempt_index: int
    status: str
    initial_log_parameters: tuple[float, float, float]
    fitted_log_parameters: tuple[float, float, float] | None
    chi_square: float | None
    evaluations: int | None
    on_boundary: bool | None
    error_type: str | None
    error_message: str | None


@dataclass(frozen=True)
class M1JointRecoveryRow:
    scenario_id: str
    status: RecoveryStatus
    truth_physical: tuple[float, float, float]
    fit_pixel_count: int
    fast_self_successful_attempts: int
    full_cpu_successful_attempts: int
    fast_self_chi_square: float | None
    full_cpu_chi_square: float | None
    fast_self_relative_error: tuple[float, float, float] | None
    full_cpu_relative_error: tuple[float, float, float] | None
    backend_induced_relative_shift: tuple[float, float, float] | None
    fast_self_inconsistent_solutions: bool | None
    full_cpu_inconsistent_solutions: bool | None
    fast_self_best_on_boundary: bool | None
    full_cpu_best_on_boundary: bool | None


@dataclass(frozen=True)
class M1JointRecoveryBias:
    config: M1JointRecoveryBiasConfig
    input_files: tuple[tuple[str, Path, str], ...]
    pixel_centers_m: FloatArray
    fit_masks: BoolArray
    estimated_physical: FloatArray
    rows: tuple[M1JointRecoveryRow, ...]
    attempts: tuple[M1JointRecoveryAttempt, ...]


@dataclass(frozen=True)
class WrittenM1JointRecoveryBias:
    directory: Path
    arrays_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1JointRecoveryBias:
    row_count: int
    recovered_count: int
    manifest_file_sha256: str


def load_m1_joint_recovery_bias_config(path: str | Path) -> M1JointRecoveryBiasConfig:
    payload: Any = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("M1 joint recovery config must be a YAML mapping")
    return M1JointRecoveryBiasConfig.model_validate(payload)


def _three(values: FloatArray) -> tuple[float, float, float]:
    if values.shape != (3,) or not np.all(np.isfinite(values)):
        raise ValueError("M1 recovery parameter vector must contain three finite values")
    return float(values[0]), float(values[1]), float(values[2])


def _attempt_records(
    scenario_id: str,
    kind: ObservationKind,
    result: MultiStartResult,
) -> tuple[M1JointRecoveryAttempt, ...]:
    records: list[M1JointRecoveryAttempt] = []
    for item in result.attempts:
        fitted = (
            _three(item.parameters)
            if item.parameters is not None and np.all(np.isfinite(item.parameters))
            else None
        )
        records.append(
            M1JointRecoveryAttempt(
                scenario_id=scenario_id,
                observation_kind=kind,
                attempt_index=item.attempt_index,
                status=item.status.value,
                initial_log_parameters=_three(item.initial_parameters),
                fitted_log_parameters=fitted,
                chi_square=item.objective,
                evaluations=item.evaluations,
                on_boundary=(
                    bool(np.any(item.active_bounds != 0))
                    if item.active_bounds is not None
                    else None
                ),
                error_type=item.error_type,
                error_message=item.error_message,
            )
        )
    return tuple(records)


def _relative_tuple(numerator: FloatArray, denominator: FloatArray) -> tuple[float, float, float]:
    values = np.asarray(numerator / denominator, dtype=np.float64)
    return _three(values)


def run_m1_joint_recovery_bias(
    backend_directory: str | Path,
    config_path: str | Path,
) -> M1JointRecoveryBias:
    """Fit both saved deterministic observations with identical masks, weights, and starts."""
    root = Path(backend_directory).resolve()
    backend_valid = validate_m1_joint_backend_audit(root)
    config_file = Path(config_path).resolve()
    config = load_m1_joint_recovery_bias_config(config_file)
    manifest_path = root / "m1-joint-backend.manifest.json"
    arrays_path = root / "m1-joint-backend.npz"
    backend_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    inputs = {item["label"]: item for item in backend_manifest["input_files"]}
    cpu_manifest = json.loads(Path(inputs["cpu_manifest"]["path"]).read_text(encoding="utf-8"))
    specs = tuple(M1ScenarioSpec.model_validate(x) for x in cpu_manifest["config"]["scenarios"])
    atomic = load_atomic_snapshot(inputs["atomic_snapshot"]["path"])
    selection = load_line_selection(inputs["line_selection"]["path"])
    transitions = match_line_selection(atomic.snapshot, selection)
    instrument = load_general_spectrometer_config(inputs["instrument_config"]["path"])
    if not instrument.config.simulation_assumption_only:
        raise ValueError("M1 joint recovery requires a simulation-only instrument")
    if tuple(x.scenario_id for x in specs) != tuple(backend_manifest["scenario_ids"]):
        raise ValueError("M1 joint recovery CPU and backend scenario order differs")
    if tuple(x.transition_id for x in transitions) != tuple(cpu_manifest["transition_ids"]):
        raise ValueError("M1 joint recovery transition order differs")
    operator = GaussianLineInstrumentOperator.from_model(
        instrument.model, [line.wavelength_nm * 1e-9 for line in transitions]
    )
    with np.load(arrays_path, allow_pickle=False) as arrays:
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        cpu = np.asarray(arrays["cpu_expected_counts"], dtype=np.float64)
        fast = np.asarray(arrays["fast_expected_counts"], dtype=np.float64)
    if not np.array_equal(pixel, instrument.model.pixel_centers_m):
        raise ValueError("M1 joint recovery pixel grid differs from instrument")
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
    lower = np.asarray(config.lower_bounds, dtype=np.float64)
    upper = np.asarray(config.upper_bounds, dtype=np.float64)
    if np.any(truth <= lower) or np.any(truth >= upper):
        raise ValueError("M1 joint recovery truth lies outside configured interior bounds")
    line_window = np.any(
        np.abs(pixel[:, None] - operator.line_centers_m[None, :])
        <= config.line_window_half_width_m,
        axis=1,
    )
    starts = np.log(np.asarray(config.initial_points, dtype=np.float64))
    bounds = (np.log(lower), np.log(upper))
    fit_masks = np.zeros(cpu.shape, dtype=np.bool_)
    estimates = np.full((len(specs), 2, 3), np.nan)
    rows: list[M1JointRecoveryRow] = []
    attempts: list[M1JointRecoveryAttempt] = []
    for index, spec in enumerate(specs):
        scenario_id = spec.scenario_id
        truth_tuple = _three(truth[index])
        backend_status = backend_manifest["rows"][index]["status"]
        if backend_status not in {"within_tolerance", "outside_tolerance"}:
            rows.append(
                M1JointRecoveryRow(
                    scenario_id,
                    "source_unavailable",
                    truth_tuple,
                    0,
                    0,
                    0,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                )
            )
            continue
        mask = (
            line_window
            & detector_count_fit_mask(cpu[index], instrument.model)
            & detector_count_fit_mask(fast[index], instrument.model)
        )
        fit_masks[index] = mask
        count = int(np.count_nonzero(mask))
        if count < config.minimum_fit_pixels:
            rows.append(
                M1JointRecoveryRow(
                    scenario_id,
                    "insufficient_pixels",
                    truth_tuple,
                    count,
                    0,
                    0,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                )
            )
            continue
        sigma = detector_count_standard_deviation_counts(cpu[index], instrument.model)[mask]
        forward = make_m1_log_expected_count_forward(
            atomic.snapshot, transitions, operator, fit_mask=mask
        )
        self_fit = fit_wls_multistart(
            fast[index, mask],
            sigma,
            forward,
            initial_points=starts,
            parameter_scales=np.ones(3),
            bounds=bounds,
            relative_solution_tolerance=config.relative_solution_tolerance_in_log_space,
        )
        cpu_fit = fit_wls_multistart(
            cpu[index, mask],
            sigma,
            forward,
            initial_points=starts,
            parameter_scales=np.ones(3),
            bounds=bounds,
            relative_solution_tolerance=config.relative_solution_tolerance_in_log_space,
        )
        attempts.extend(_attempt_records(scenario_id, "fast_self", self_fit))
        attempts.extend(_attempt_records(scenario_id, "full_cpu", cpu_fit))
        if self_fit.best_parameters is None or cpu_fit.best_parameters is None:
            rows.append(
                M1JointRecoveryRow(
                    scenario_id,
                    "fit_failed",
                    truth_tuple,
                    count,
                    self_fit.successful_attempts,
                    cpu_fit.successful_attempts,
                    self_fit.best_objective,
                    cpu_fit.best_objective,
                    None,
                    None,
                    None,
                    self_fit.inconsistent_solutions,
                    cpu_fit.inconsistent_solutions,
                    self_fit.best_solution_on_boundary,
                    cpu_fit.best_solution_on_boundary,
                )
            )
            continue
        self_physical = np.exp(self_fit.best_parameters)
        cpu_physical = np.exp(cpu_fit.best_parameters)
        estimates[index, 0] = self_physical
        estimates[index, 1] = cpu_physical
        rows.append(
            M1JointRecoveryRow(
                scenario_id,
                "recovered",
                truth_tuple,
                count,
                self_fit.successful_attempts,
                cpu_fit.successful_attempts,
                self_fit.best_objective,
                cpu_fit.best_objective,
                _relative_tuple(self_physical - truth[index], truth[index]),
                _relative_tuple(cpu_physical - truth[index], truth[index]),
                _relative_tuple(cpu_physical - self_physical, truth[index]),
                self_fit.inconsistent_solutions,
                cpu_fit.inconsistent_solutions,
                self_fit.best_solution_on_boundary,
                cpu_fit.best_solution_on_boundary,
            )
        )
    source_files = (
        ("backend_manifest", manifest_path, backend_valid.manifest_file_sha256),
        ("backend_arrays", arrays_path, file_sha256(arrays_path)),
        ("recovery_config", config_file, file_sha256(config_file)),
        *((label, Path(item["path"]), item["sha256"]) for label, item in inputs.items()),
    )
    return M1JointRecoveryBias(
        config, source_files, pixel, fit_masks, estimates, tuple(rows), tuple(attempts)
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_joint_recovery_bias(
    result: M1JointRecoveryBias,
    directory: str | Path,
) -> WrittenM1JointRecoveryBias:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 joint recovery source changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 joint recovery: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path = root / "m1-joint-recovery.npz"
    manifest_path = root / "m1-joint-recovery.manifest.json"
    np.savez_compressed(
        arrays_path,
        pixel_centers_m=result.pixel_centers_m,
        fit_masks=result.fit_masks,
        estimated_physical=result.estimated_physical,
    )
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": "paired_noise_free_wls_fast_self_vs_full_cpu_fixed_mask_weight_starts",
        "observation_kinds": ["fast_self", "full_cpu"],
        "weight_model": "plug_in_cpu_expected_shot_read_adc_diagonal",
        "config": result.config.model_dump(mode="json"),
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in result.input_files
        ],
        "rows": [asdict(row) for row in result.rows],
        "attempts": [asdict(attempt) for attempt in result.attempts],
        "arrays_file_sha256": file_sha256(arrays_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1JointRecoveryBias(root, arrays_path, manifest_path)


def validate_m1_joint_recovery_bias(directory: str | Path) -> ValidatedM1JointRecoveryBias:
    root = Path(directory).resolve()
    manifest_path = root / "m1-joint-recovery.manifest.json"
    arrays_path = root / "m1-joint-recovery.npz"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method")
        != "paired_noise_free_wls_fast_self_vs_full_cpu_fixed_mask_weight_starts"
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    ):
        raise ValueError("M1 joint recovery manifest identity is invalid")
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("M1 joint recovery arrays hash mismatch")
    config = M1JointRecoveryBiasConfig.model_validate(payload.get("config"))
    rows = payload.get("rows")
    attempts = payload.get("attempts")
    if not isinstance(rows, list) or not isinstance(attempts, list):
        raise ValueError("M1 joint recovery rows or attempts are invalid")
    inputs = payload.get("input_files")
    if not isinstance(inputs, list):
        raise ValueError("M1 joint recovery input files are invalid")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 joint recovery input hash mismatch: {item['label']}")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        if set(arrays.files) != {"pixel_centers_m", "fit_masks", "estimated_physical"}:
            raise ValueError("M1 joint recovery array fields are invalid")
        pixel = arrays["pixel_centers_m"]
        masks = arrays["fit_masks"]
        estimates = arrays["estimated_physical"]
        if (
            pixel.ndim != 1
            or masks.shape != (len(rows), pixel.size)
            or masks.dtype != np.dtype("bool")
            or estimates.shape != (len(rows), 2, 3)
        ):
            raise ValueError("M1 joint recovery array shapes are invalid")
        for index, row in enumerate(rows):
            if row["fit_pixel_count"] != int(np.count_nonzero(masks[index])):
                raise ValueError("M1 joint recovery fit mask count disagrees")
            if row["status"] == "recovered":
                if not np.all(np.isfinite(estimates[index])) or np.any(estimates[index] <= 0.0):
                    raise ValueError("M1 joint recovery estimates are invalid")
                truth = np.asarray(row["truth_physical"], dtype=np.float64)
                expected = (
                    (estimates[index, 0] - truth) / truth,
                    (estimates[index, 1] - truth) / truth,
                    (estimates[index, 1] - estimates[index, 0]) / truth,
                )
                for field, value in zip(
                    (
                        "fast_self_relative_error",
                        "full_cpu_relative_error",
                        "backend_induced_relative_shift",
                    ),
                    expected,
                    strict=True,
                ):
                    if not np.allclose(row[field], value, rtol=1e-10, atol=1e-10):
                        raise ValueError("M1 joint recovery relative bias disagrees")
            elif row["status"] in {"source_unavailable", "insufficient_pixels", "fit_failed"}:
                if not np.isnan(estimates[index]).all():
                    raise ValueError("failed M1 joint recovery estimates must be NaN")
            else:
                raise ValueError("M1 joint recovery status is invalid")
    attempted_ids = {
        (x["scenario_id"], x["observation_kind"], x["attempt_index"]) for x in attempts
    }
    if len(attempted_ids) != len(attempts) or any(
        x["attempt_index"] < 0
        or x["attempt_index"] >= len(config.initial_points)
        or x["observation_kind"] not in {"fast_self", "full_cpu"}
        or x["status"] not in {"success", "optimizer_failed", "exception"}
        for x in attempts
    ):
        raise ValueError("M1 joint recovery attempt identities are invalid")
    for row in rows:
        expected_count = (
            0
            if row["status"] in {"source_unavailable", "insufficient_pixels"}
            else len(config.initial_points)
        )
        for kind in ("fast_self", "full_cpu"):
            if (
                sum(
                    x["scenario_id"] == row["scenario_id"] and x["observation_kind"] == kind
                    for x in attempts
                )
                != expected_count
            ):
                raise ValueError("M1 joint recovery attempt count disagrees")
    return ValidatedM1JointRecoveryBias(
        len(rows),
        sum(row["status"] == "recovered" for row in rows),
        file_sha256(manifest_path),
    )
