"""Noise-scaled M1 scenario differences under generic, uncalibrated exposure assumptions."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.simulate.m1_scenario_sweep import validate_m1_scenario_sweep_artifact

ContrastStatus = Literal[
    "compared", "scenario_unavailable", "reference_unavailable",
    "no_usable_pixels", "model_failed",
]
BrightnessProfileStatus = Literal[
    "profiled", "saturation_limited", "reference_zero_signal", "profile_failed",
    "unavailable",
]


@dataclass(frozen=True)
class M1ScenarioNoiseExposureRow:
    exposure_s: float
    scenario_id: str
    status: ContrastStatus
    usable_pixel_count: int | None
    excluded_saturated_pixel_count: int | None
    max_pixel_standardized_difference: float | None
    aggregate_standardized_distance: float | None
    error_type: str | None = None
    error_message: str | None = None
    brightness_profile_status: BrightnessProfileStatus = "unavailable"
    profiled_brightness_scale: float | None = None
    profiled_aggregate_standardized_distance: float | None = None
    brightness_profile_error_message: str | None = None


@dataclass(frozen=True)
class M1ScenarioNoiseExposureReport:
    sweep_id: str
    reference_scenario_id: str
    scenario_manifest_path: Path
    scenario_arrays_path: Path
    instrument_config_path: Path
    scenario_manifest_file_sha256: str
    scenario_arrays_file_sha256: str
    instrument_config_file_sha256: str
    instrument_model_id: str
    base_exposure_s: float
    read_noise_std_counts: float
    adc_quantization_step_counts: float
    exposures_s: tuple[float, ...]
    rows: tuple[M1ScenarioNoiseExposureRow, ...]

    @property
    def status_counts(self) -> dict[str, int]:
        return {
            status: sum(row.status == status for row in self.rows)
            for status in (
                "compared", "scenario_unavailable", "reference_unavailable",
                "no_usable_pixels", "model_failed",
            )
        }

    @property
    def brightness_profile_status_counts(self) -> dict[str, int]:
        return {
            status: sum(row.brightness_profile_status == status for row in self.rows)
            for status in (
                "profiled", "saturation_limited", "reference_zero_signal",
                "profile_failed", "unavailable",
            )
        }


@dataclass(frozen=True)
class ValidatedM1ScenarioNoiseExposureReport:
    row_count: int
    status_counts: dict[str, int]
    file_sha256: str


def _profile_brightness_distance(
    reference_signal_counts: np.ndarray,
    alternative_signal_counts: np.ndarray,
    difference_variance_counts2: np.ndarray,
    reference_signal_headroom_counts: np.ndarray,
) -> tuple[float, float, bool]:
    """Profile one non-negative source scale at fixed variance and fixed usable pixels."""

    reference = np.asarray(reference_signal_counts, dtype=np.float64)
    alternative = np.asarray(alternative_signal_counts, dtype=np.float64)
    variance = np.asarray(difference_variance_counts2, dtype=np.float64)
    headroom = np.asarray(reference_signal_headroom_counts, dtype=np.float64)
    if (
        reference.ndim != 1 or reference.size == 0
        or any(value.shape != reference.shape for value in (alternative, variance, headroom))
        or any(not np.all(np.isfinite(value)) for value in (
            reference, alternative, variance, headroom
        ))
        or np.any(reference < 0.0) or np.any(alternative < 0.0)
        or np.any(variance <= 0.0) or np.any(headroom <= reference)
    ):
        raise ValueError("invalid brightness-profile inputs")
    nonzero = reference > 0.0
    if not np.any(nonzero):
        raise ValueError("zero reference signal prevents brightness profiling")
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        denominator = float(np.sum(reference**2 / variance))
        numerator = float(np.sum(reference * alternative / variance))
        unconstrained = numerator / denominator
        saturation_cap = float(np.min(headroom[nonzero] / reference[nonzero]))
        maximum_scale = float(np.nextafter(saturation_cap, 0.0))
        scale = min(max(unconstrained, 0.0), maximum_scale)
        distance = float(np.linalg.norm((alternative - scale * reference) / np.sqrt(variance)))
    if (
        not np.isfinite(denominator) or denominator <= 0.0
        or not np.isfinite(unconstrained) or not np.isfinite(scale)
        or not np.isfinite(distance)
    ):
        raise ValueError("nonfinite brightness-profile solution")
    return scale, distance, unconstrained > maximum_scale


def compare_m1_scenario_noise_exposures(
    scenario_directory: str | Path,
    instrument_config_path: str | Path,
    *,
    exposures_s: tuple[float, ...],
) -> M1ScenarioNoiseExposureReport:
    """Compare independent expected frames using diagonal shot/read/ADC count variance.

    The saved full-CPU expected counts are scaled in exposure only. This requires a zero-
    nonlinearity detector and unchanged source, response and ILSF assumptions. The resulting
    distances are planning diagnostics, not detection probabilities or calibrated SNRs.
    """

    axis = np.asarray(exposures_s, dtype=np.float64)
    if (
        axis.ndim != 1 or axis.size == 0 or not np.all(np.isfinite(axis))
        or np.any(axis <= 0.0) or np.any(np.diff(axis) <= 0.0)
    ):
        raise ValueError("exposures_s must be positive, finite, and strictly increasing")
    directory = Path(scenario_directory).resolve()
    validated = validate_m1_scenario_sweep_artifact(directory)
    manifest_path = directory / "m1-scenarios.manifest.json"
    arrays_path = directory / "m1-scenarios.npz"
    manifest_hash = validated.manifest_file_sha256
    arrays_hash = file_sha256(arrays_path)
    payload: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    instrument = load_general_spectrometer_config(instrument_config_path)
    inputs = {item["label"]: item["sha256"] for item in payload["input_files"]}
    if instrument.file_hash != inputs["instrument_config"]:
        raise ValueError("M1 scenario instrument hash does not match saved artifact")
    model = instrument.model
    if not instrument.config.simulation_assumption_only:
        raise ValueError("M1 scenario noise comparison requires a simulation-only instrument")
    if model.nonlinearity_curvature != 0.0:
        raise ValueError("M1 scenario exposure scaling requires zero detector nonlinearity")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        expected_base = np.asarray(arrays["expected_linear_counts"], dtype=np.float64)
        pixel_centers = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
    if expected_base.shape[1] != model.pixel_centers_m.size or not np.array_equal(
        pixel_centers, model.pixel_centers_m
    ):
        raise ValueError("M1 scenario pixels do not match the bound instrument")
    scenario_rows = payload["scenario_rows"]
    reference_id: str = scenario_rows[0]["scenario_id"]
    if payload["schema_version"] == "1.1.0":
        reference_available = scenario_rows[0].get("comparison_status") == "compared"
    else:
        reference_signal = expected_base[0] - model.dark_rate_counts_s * model.exposure_s
        reference_available = (
            scenario_rows[0]["status"] == "success"
            and float(np.sum(np.maximum(reference_signal, 0.0))) > 0.0
        )
    bad = np.zeros(model.pixel_centers_m.size, dtype=np.bool_)
    if model.bad_pixel_indices:
        bad[np.asarray(model.bad_pixel_indices, dtype=np.int64)] = True
    rows: list[M1ScenarioNoiseExposureRow] = []
    for exposure_s in axis:
        with np.errstate(over="ignore", invalid="ignore"):
            scaled_expected = expected_base * (float(exposure_s) / model.exposure_s)
        for index, scenario in enumerate(scenario_rows):
            scenario_id = str(scenario["scenario_id"])
            if scenario["status"] != "success":
                rows.append(M1ScenarioNoiseExposureRow(
                    exposure_s=float(exposure_s), scenario_id=scenario_id,
                    status="scenario_unavailable", usable_pixel_count=None,
                    excluded_saturated_pixel_count=None,
                    max_pixel_standardized_difference=None,
                    aggregate_standardized_distance=None,
                ))
                continue
            if not reference_available:
                rows.append(M1ScenarioNoiseExposureRow(
                    exposure_s=float(exposure_s), scenario_id=scenario_id,
                    status="reference_unavailable", usable_pixel_count=None,
                    excluded_saturated_pixel_count=None,
                    max_pixel_standardized_difference=None,
                    aggregate_standardized_distance=None,
                ))
                continue
            reference = scaled_expected[0]
            alternative = scaled_expected[index]
            if (
                not np.all(np.isfinite(reference)) or not np.all(np.isfinite(alternative))
                or np.any(reference < 0.0) or np.any(alternative < 0.0)
            ):
                rows.append(M1ScenarioNoiseExposureRow(
                    exposure_s=float(exposure_s), scenario_id=scenario_id,
                    status="model_failed", usable_pixel_count=None,
                    excluded_saturated_pixel_count=None,
                    max_pixel_standardized_difference=None,
                    aggregate_standardized_distance=None,
                    error_type="nonfinite_expected_counts",
                    error_message="exposure scaling produced nonfinite expected counts",
                ))
                continue
            saturated = (reference >= model.full_well_counts) | (
                alternative >= model.full_well_counts
            )
            usable = ~saturated & ~bad
            usable_count = int(np.count_nonzero(usable))
            excluded_count = int(np.count_nonzero(saturated & ~bad))
            if usable_count == 0:
                rows.append(M1ScenarioNoiseExposureRow(
                    exposure_s=float(exposure_s), scenario_id=scenario_id,
                    status="no_usable_pixels", usable_pixel_count=0,
                    excluded_saturated_pixel_count=excluded_count,
                    max_pixel_standardized_difference=None,
                    aggregate_standardized_distance=None,
                ))
                continue
            std_reference = detector_count_standard_deviation_counts(reference, model)
            std_alternative = detector_count_standard_deviation_counts(alternative, model)
            with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
                standardized = (alternative[usable] - reference[usable]) / np.hypot(
                    std_reference[usable], std_alternative[usable]
                )
                aggregate = float(np.linalg.norm(standardized))
            if not np.all(np.isfinite(standardized)) or not np.isfinite(aggregate):
                rows.append(M1ScenarioNoiseExposureRow(
                    exposure_s=float(exposure_s), scenario_id=scenario_id,
                    status="model_failed", usable_pixel_count=usable_count,
                    excluded_saturated_pixel_count=excluded_count,
                    max_pixel_standardized_difference=None,
                    aggregate_standardized_distance=None,
                    error_type="nonfinite_standardized_distance",
                    error_message="count-variance scaling produced nonfinite distance",
                ))
                continue
            profile_status: BrightnessProfileStatus
            profile_scale: float | None = None
            profile_distance: float | None = None
            profile_error: str | None = None
            dark_counts = model.dark_rate_counts_s * float(exposure_s)
            try:
                profile_scale, profile_distance, limited = _profile_brightness_distance(
                    np.maximum(reference[usable] - dark_counts, 0.0),
                    np.maximum(alternative[usable] - dark_counts, 0.0),
                    std_reference[usable] ** 2 + std_alternative[usable] ** 2,
                    np.full(usable_count, model.full_well_counts - dark_counts),
                )
                profile_status = "saturation_limited" if limited else "profiled"
            except ValueError as error:
                profile_error = str(error)
                profile_status = (
                    "reference_zero_signal" if "zero reference signal" in profile_error
                    else "profile_failed"
                )
            rows.append(M1ScenarioNoiseExposureRow(
                exposure_s=float(exposure_s), scenario_id=scenario_id,
                status="compared", usable_pixel_count=usable_count,
                excluded_saturated_pixel_count=excluded_count,
                max_pixel_standardized_difference=float(np.max(np.abs(standardized))),
                aggregate_standardized_distance=aggregate,
                brightness_profile_status=profile_status,
                profiled_brightness_scale=profile_scale,
                profiled_aggregate_standardized_distance=profile_distance,
                brightness_profile_error_message=profile_error,
            ))
    if (
        file_sha256(manifest_path) != manifest_hash
        or file_sha256(arrays_path) != arrays_hash
        or file_sha256(instrument.path) != instrument.file_hash
    ):
        raise ValueError("M1 scenario noise-comparison input changed during run")
    return M1ScenarioNoiseExposureReport(
        sweep_id=validated.sweep_id,
        reference_scenario_id=reference_id,
        scenario_manifest_path=manifest_path,
        scenario_arrays_path=arrays_path,
        instrument_config_path=instrument.path,
        scenario_manifest_file_sha256=manifest_hash,
        scenario_arrays_file_sha256=arrays_hash,
        instrument_config_file_sha256=instrument.file_hash,
        instrument_model_id=model.model_id,
        base_exposure_s=model.exposure_s,
        read_noise_std_counts=model.read_noise_std_counts,
        adc_quantization_step_counts=model.full_well_counts / float(2**model.adc_bits - 1),
        exposures_s=tuple(float(value) for value in axis),
        rows=tuple(rows),
    )


def _canonical_json(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_scenario_noise_exposure_report(
    report: M1ScenarioNoiseExposureReport, output_path: str | Path
) -> Path:
    """Write a new, checksummed result without changing a previous report."""

    destination = Path(output_path).resolve()
    for source_path, expected_hash in (
        (report.scenario_manifest_path, report.scenario_manifest_file_sha256),
        (report.scenario_arrays_path, report.scenario_arrays_file_sha256),
        (report.instrument_config_path, report.instrument_config_file_sha256),
    ):
        if file_sha256(source_path) != expected_hash:
            raise ValueError(f"M1 scenario noise input changed before write: {source_path}")
    payload: dict[str, Any] = {
        "schema_version": "1.1.0",
        "validation_status": "simulation_assumptions_only",
        "comparison_assumption": "independent_frames_diagonal_count_variance",
        "brightness_profile_assumption": "nonnegative_scale_fixed_noise_weights",
        "sweep_id": report.sweep_id,
        "reference_scenario_id": report.reference_scenario_id,
        "scenario_manifest_path": str(report.scenario_manifest_path),
        "scenario_arrays_path": str(report.scenario_arrays_path),
        "instrument_config_path": str(report.instrument_config_path),
        "scenario_manifest_file_sha256": report.scenario_manifest_file_sha256,
        "scenario_arrays_file_sha256": report.scenario_arrays_file_sha256,
        "instrument_config_file_sha256": report.instrument_config_file_sha256,
        "instrument_model_id": report.instrument_model_id,
        "base_exposure_s": report.base_exposure_s,
        "read_noise_std_counts": report.read_noise_std_counts,
        "adc_quantization_step_counts": report.adc_quantization_step_counts,
        "exposures_s": report.exposures_s,
        "rows": [asdict(row) for row in report.rows],
        "status_counts": report.status_counts,
        "brightness_profile_status_counts": report.brightness_profile_status_counts,
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical_json(payload)).hexdigest()
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destination.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    except FileExistsError as error:
        message = f"refusing to overwrite M1 scenario noise report: {destination}"
        raise FileExistsError(message) from error
    return destination


def validate_m1_scenario_noise_exposure_report(
    path: str | Path,
) -> ValidatedM1ScenarioNoiseExposureReport:
    """Check a saved report's content identity and complete exposure-by-scenario rows."""

    resolved = Path(path).resolve()
    payload: Any = json.loads(resolved.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") not in {
        "1.0.0", "1.1.0"
    }:
        raise ValueError("M1 scenario noise report schema is invalid")
    has_profile = payload["schema_version"] == "1.1.0"
    checksum = payload.pop("content_sha256", None)
    expected = "sha256:" + hashlib.sha256(_canonical_json(payload)).hexdigest()
    if checksum != expected:
        raise ValueError("M1 scenario noise report content hash mismatch")
    if payload.get("validation_status") != "simulation_assumptions_only" or payload.get(
        "comparison_assumption"
    ) != "independent_frames_diagonal_count_variance":
        raise ValueError("M1 scenario noise report assumptions are invalid")
    if has_profile and payload.get("brightness_profile_assumption") != (
        "nonnegative_scale_fixed_noise_weights"
    ):
        raise ValueError("M1 scenario brightness-profile assumption is invalid")
    for field in (
        "scenario_manifest_file_sha256", "scenario_arrays_file_sha256",
        "instrument_config_file_sha256",
    ):
        value = payload.get(field)
        if not isinstance(value, str) or re.fullmatch(r"sha256:[0-9a-f]{64}", value) is None:
            raise ValueError(f"M1 scenario noise report {field} is invalid")
    axis = payload.get("exposures_s")
    rows = payload.get("rows")
    if (
        not isinstance(axis, list) or not axis
        or any(not isinstance(value, (int, float)) or isinstance(value, bool)
               or not np.isfinite(value) or value <= 0.0 for value in axis)
        or any(right <= left for left, right in zip(axis, axis[1:], strict=False))
        or not isinstance(rows, list) or not rows
        or len(rows) % len(axis) != 0
    ):
        raise ValueError("M1 scenario noise report exposure rows are invalid")
    statuses = (
        "compared", "scenario_unavailable", "reference_unavailable",
        "no_usable_pixels", "model_failed",
    )
    counts = {status: 0 for status in statuses}
    profile_counts = {
        status: 0 for status in (
            "profiled", "saturation_limited", "reference_zero_signal",
            "profile_failed", "unavailable",
        )
    }
    scenario_count = len(rows) // len(axis)
    for index, row in enumerate(rows):
        if (
            not isinstance(row, dict)
            or row.get("exposure_s") != axis[index // scenario_count]
            or not isinstance(row.get("scenario_id"), str)
            or row.get("status") not in counts
        ):
            raise ValueError("M1 scenario noise report row is invalid")
        counts[row["status"]] += 1
        if has_profile:
            profile_status = row.get("brightness_profile_status")
            if profile_status not in profile_counts:
                raise ValueError("M1 scenario brightness-profile status is invalid")
            profile_counts[profile_status] += 1
            scale = row.get("profiled_brightness_scale")
            distance = row.get("profiled_aggregate_standardized_distance")
            profile_error = row.get("brightness_profile_error_message")
            if profile_status in {"profiled", "saturation_limited"}:
                fixed_distance = row.get("aggregate_standardized_distance")
                if (
                    row["status"] != "compared"
                    or any(isinstance(value, bool) or not isinstance(value, (int, float))
                           or not np.isfinite(value) or value < 0.0
                           for value in (scale, distance, fixed_distance))
                    or profile_error is not None
                ):
                    raise ValueError("M1 scenario brightness-profile values are invalid")
                assert isinstance(distance, (int, float))
                assert isinstance(fixed_distance, (int, float))
                if distance > fixed_distance + 1e-10 * max(1.0, fixed_distance):
                    raise ValueError("M1 scenario brightness profile exceeds fixed distance")
            elif (
                scale is not None or distance is not None
                or (profile_status == "unavailable" and row["status"] == "compared")
                or (profile_status != "unavailable" and row["status"] != "compared")
                or (profile_status in {"profile_failed", "reference_zero_signal"}
                    and not isinstance(profile_error, str))
            ):
                raise ValueError("M1 scenario unavailable brightness profile is invalid")
    if payload.get("status_counts") != counts:
        raise ValueError("M1 scenario noise report status counts do not match rows")
    if has_profile and payload.get("brightness_profile_status_counts") != profile_counts:
        raise ValueError("M1 scenario brightness-profile counts do not match rows")
    return ValidatedM1ScenarioNoiseExposureReport(
        row_count=len(rows), status_counts=counts, file_sha256=file_sha256(resolved)
    )
