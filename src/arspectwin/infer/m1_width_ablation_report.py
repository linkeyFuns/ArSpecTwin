"""Replayable M1 width states from saved CPU spectra and optional reviewed ILSF data."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
import yaml
from numpy.typing import NDArray

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer.ilsf_width_constraint import require_independent_ilsf_width_constraint
from arspectwin.infer.m1_constrained_width import fit_m1_constrained_width
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.infer.m1_systematic_mismatch import _classify_mismatch, _load_source

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
Arm = Literal["fixed_ilsf", "independent_constraint", "no_constraint"]
Status = Literal[
    "recovered",
    "boundary_limited",
    "fit_failed",
    "not_identifiable",
    "source_unavailable",
    "insufficient_pixels",
    "invalid_expected_counts",
    "expected_saturated_fit_pixel",
    "saturated_fit_pixel",
]
ARMS: tuple[Arm, Arm] = ("fixed_ilsf", "no_constraint")
CONSTRAINED_ARMS: tuple[Arm, Arm, Arm] = (
    "fixed_ilsf", "independent_constraint", "no_constraint"
)
METHOD = "cpu_truth_fixed_ilsf_vs_explicit_no_independent_constraint"
CONSTRAINED_METHOD = "cpu_truth_fixed_vs_reviewed_ilsf_constraint_vs_no_constraint"


@dataclass(frozen=True)
class M1WidthAblationRow:
    case_id: str
    scenario_id: str
    truth_ilsf_fwhm_m: float
    arm: Arm
    status: Status
    fit_pixel_count: int
    successful_attempts: int
    data_chi_square: float | None
    relative_error: tuple[float, float, float] | None
    fitted_source_amplitude_W_m2_sr_m: float | None
    fitted_ilsf_fwhm_m: float | None
    inconsistent_solutions: bool | None
    constraint_chi_square: float | None = None


@dataclass(frozen=True)
class M1WidthAblationAttempt:
    case_id: str
    scenario_id: str
    arm: Arm
    attempt_index: int
    status: str
    initial_log_parameters: tuple[float, ...]
    fitted_log_parameters: tuple[float, ...] | None
    objective: float | None
    evaluations: int | None
    error_type: str | None
    error_message: str | None


@dataclass(frozen=True)
class M1WidthAblationReport:
    case_ids: tuple[str, ...]
    scenario_ids: tuple[str, ...]
    input_files: tuple[tuple[str, Path, str], ...]
    pixel_centers_m: FloatArray
    fit_masks: BoolArray
    observed_expected_counts: FloatArray
    estimated_physical: FloatArray
    rows: tuple[M1WidthAblationRow, ...]
    attempts: tuple[M1WidthAblationAttempt, ...]
    arms: tuple[Arm, ...] = ARMS
    ilsf_fwhm_bounds_m: tuple[float, float] | None = None


@dataclass(frozen=True)
class WrittenM1WidthAblationReport:
    directory: Path
    arrays_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1WidthAblationReport:
    row_count: int
    case_count: int
    not_identifiable_count: int
    manifest_file_sha256: str


def _case_id(truth_fwhm_m: float, nominal_fwhm_m: float) -> str:
    if truth_fwhm_m == nominal_fwhm_m:
        return "control"
    return f"ilsf_fwhm_{truth_fwhm_m * 1e9:.6g}nm"


def _json_items(
    items: Sequence[M1WidthAblationRow] | Sequence[M1WidthAblationAttempt],
    *, include_constraint: bool = False,
) -> list[dict[str, Any]]:
    records = [asdict(item) for item in items]
    if not include_constraint:
        for record in records:
            record.pop("constraint_chi_square", None)
    return cast(
        list[dict[str, Any]],
        json.loads(json.dumps(records, allow_nan=False)),
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def build_m1_width_ablation_report(
    nominal_source_directory: str | Path,
    amplitude_reference_directory: str | Path,
    truth_source_directories: Sequence[str | Path],
    *,
    scenario_ids: tuple[str, ...] | None = None,
    constraint_snapshot_path: str | Path | None = None,
    constraint_source_path: str | Path | None = None,
    ilsf_fwhm_bounds_m: tuple[float, float] | None = None,
    source_unit_endpoint_directories: tuple[str | Path, str | Path] | None = None,
) -> M1WidthAblationReport:
    """Use validated source/CPU artifacts; do not synthesize a calibration constraint."""
    nominal = _load_source(nominal_source_directory)
    reference = _load_source(amplitude_reference_directory)
    if not truth_source_directories:
        raise ValueError("M1 width ablation needs at least one truth source")
    ids = scenario_ids or tuple(item.scenario_id for item in nominal.specs)
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("M1 width ablation scenario IDs must be unique")
    nominal_indices = {spec.scenario_id: index for index, spec in enumerate(nominal.specs)}
    reference_indices = {spec.scenario_id: index for index, spec in enumerate(reference.specs)}
    if any(item not in nominal_indices or item not in reference_indices for item in ids):
        raise ValueError("M1 width ablation scenario absent from nominal or reference")
    if any(
        reference.specs[reference_indices[item]] != nominal.specs[nominal_indices[item]]
        for item in ids
    ):
        raise ValueError("M1 width ablation amplitude-reference scenario differs")
    for label in ("atomic_snapshot", "line_selection"):
        if nominal.inputs[label]["sha256"] != reference.inputs[label]["sha256"]:
            raise ValueError("M1 width ablation amplitude-reference physical source differs")
    amplitudes: dict[str, float] = {}
    for item in ids:
        row = reference.manifest["rows"][reference_indices[item]]
        if row["status"] != "compared":
            raise ValueError("M1 width ablation amplitude reference is unavailable")
        amplitudes[item] = float(row["source_amplitude_W_m2_sr_m"])
    atomic = load_atomic_snapshot(nominal.inputs["atomic_snapshot"]["path"])
    selection = load_line_selection(nominal.inputs["line_selection"]["path"])
    transitions = match_line_selection(atomic.snapshot, selection)
    optional = (
        constraint_snapshot_path,
        constraint_source_path,
        ilsf_fwhm_bounds_m,
        source_unit_endpoint_directories,
    )
    if any(item is not None for item in optional) and not all(
        item is not None for item in optional
    ):
        raise ValueError("all four independent-constraint inputs are required together")
    constrained = all(item is not None for item in optional)
    arms = CONSTRAINED_ARMS if constrained else ARMS
    constraint = None
    endpoints = None
    if constrained:
        assert constraint_snapshot_path is not None
        assert constraint_source_path is not None
        assert ilsf_fwhm_bounds_m is not None
        assert source_unit_endpoint_directories is not None
        constraint = require_independent_ilsf_width_constraint(
            constraint_snapshot_path,
            constraint_source_path,
            nominal.model,
            np.asarray([line.wavelength_nm * 1e-9 for line in transitions]),
        )
        if len(ilsf_fwhm_bounds_m) != 2 or not (
            0.0 < ilsf_fwhm_bounds_m[0]
            < constraint.snapshot.ilsf_fwhm_m
            < ilsf_fwhm_bounds_m[1]
        ):
            raise ValueError("ILSF FWHM bounds must contain the reviewed measurement")
        if len(source_unit_endpoint_directories) != 2:
            raise ValueError("exactly two ILSF endpoint source directories are required")
        endpoints = tuple(_load_source(path) for path in source_unit_endpoint_directories)
    common_config = nominal.config.model_dump(mode="json", exclude={"ablation_id"})
    nominal_preview = yaml.safe_load(
        Path(nominal.inputs["preview_config"]["path"]).read_text(encoding="utf-8")
    )
    fit_masks = np.asarray([nominal.masks[nominal_indices[item]] for item in ids], dtype=np.bool_)
    observed = np.full((len(truth_source_directories), len(ids), nominal.pixel.size), np.nan)
    estimates = np.full((len(truth_source_directories), len(ids), len(arms), 5), np.nan)
    inputs: list[tuple[str, Path, str]] = [
        ("nominal_source_manifest", nominal.manifest_path, nominal.manifest_sha256),
        ("nominal_source_arrays", nominal.arrays_path, nominal.arrays_sha256),
        ("amplitude_reference_manifest", reference.manifest_path, reference.manifest_sha256),
        ("amplitude_reference_arrays", reference.arrays_path, reference.arrays_sha256),
    ]
    if constraint is not None and endpoints is not None and ilsf_fwhm_bounds_m is not None:
        inputs.extend((
            ("constraint_snapshot", constraint.snapshot_path, constraint.snapshot_file_sha256),
            ("constraint_source", constraint.source_path, constraint.source_file_sha256),
        ))
        for label, endpoint, bound in zip(
            ("lower", "upper"), endpoints, ilsf_fwhm_bounds_m, strict=True
        ):
            kind = _classify_mismatch(
                nominal.model, endpoint.model,
                nominal.config.background_slope_fraction,
                endpoint.config.background_slope_fraction,
            )
            if kind not in {"control", "ilsf_fwhm"} or not np.isclose(
                endpoint.model.ilsf_fwhm_m[0], bound, rtol=1e-12, atol=0.0
            ):
                raise ValueError(f"{label} ILSF endpoint does not match its width bound")
            if not np.array_equal(endpoint.pixel, nominal.pixel) or not np.array_equal(
                endpoint.masks, nominal.masks
            ) or endpoint.config.model_dump(mode="json", exclude={"ablation_id"}) != (
                nominal.config.model_dump(mode="json", exclude={"ablation_id"})
            ) or endpoint.specs != nominal.specs or any(
                endpoint.inputs[key]["sha256"] != nominal.inputs[key]["sha256"]
                for key in ("atomic_snapshot", "line_selection", "preview_config")
            ):
                raise ValueError(f"{label} ILSF endpoint differs beyond width factor")
            inputs.extend((
                (f"{label}_endpoint_manifest", endpoint.manifest_path, endpoint.manifest_sha256),
                (f"{label}_endpoint_arrays", endpoint.arrays_path, endpoint.arrays_sha256),
            ))
    case_ids: list[str] = []
    rows: list[M1WidthAblationRow] = []
    attempts: list[M1WidthAblationAttempt] = []
    for case_index, directory in enumerate(truth_source_directories):
        truth = _load_source(directory)
        kind = _classify_mismatch(
            nominal.model,
            truth.model,
            nominal.config.background_slope_fraction,
            truth.config.background_slope_fraction,
        )
        if kind not in {"control", "ilsf_fwhm"}:
            raise ValueError("M1 width ablation permits only ILSF-width truth changes")
        truth_fwhm_m = float(truth.model.ilsf_fwhm_m[0])
        nominal_fwhm_m = float(nominal.model.ilsf_fwhm_m[0])
        case_id = _case_id(truth_fwhm_m, nominal_fwhm_m)
        if case_id in case_ids:
            raise ValueError("duplicate M1 width-ablation truth case")
        case_ids.append(case_id)
        truth_indices = {spec.scenario_id: index for index, spec in enumerate(truth.specs)}
        truth_preview = yaml.safe_load(
            Path(truth.inputs["preview_config"]["path"]).read_text(encoding="utf-8")
        )
        if (
            truth.config.model_dump(mode="json", exclude={"ablation_id"}) != common_config
            or any(
                truth.inputs[label]["sha256"] != nominal.inputs[label]["sha256"]
                for label in ("atomic_snapshot", "line_selection")
            )
            or any(
                truth_preview[key] != nominal_preview[key]
                for key in ("source_wavelength_min_nm", "source_wavelength_max_nm")
            )
            or any(
                item not in truth_indices
                or truth.specs[truth_indices[item]] != nominal.specs[nominal_indices[item]]
                for item in ids
            )
            or not np.array_equal(truth.pixel, nominal.pixel)
            or any(
                not np.array_equal(truth.masks[truth_indices[item]], fit_masks[index])
                for index, item in enumerate(ids)
            )
        ):
            raise ValueError("M1 width ablation truth differs beyond ILSF-width factor")
        inputs.extend(
            (
                (f"truth_manifest_{case_id}", truth.manifest_path, truth.manifest_sha256),
                (f"truth_arrays_{case_id}", truth.arrays_path, truth.arrays_sha256),
            )
        )
        for selected_index, scenario_id in enumerate(ids):
            truth_index = truth_indices[scenario_id]
            nominal_index = nominal_indices[scenario_id]
            mask = fit_masks[selected_index]
            fit_count = int(np.count_nonzero(mask))
            amplitude = amplitudes[scenario_id]
            expected = truth.cpu[truth_index] + amplitude * truth.unit
            observed[case_index, selected_index] = expected
            source_status: Status | None = None
            if (
                truth.manifest["rows"][truth_index]["status"] != "compared"
                or nominal.manifest["rows"][nominal_index]["status"] != "compared"
            ):
                source_status = "source_unavailable"
            elif fit_count < nominal.config.minimum_fit_pixels:
                source_status = "insufficient_pixels"
            elif not np.all(np.isfinite(expected)) or np.any(expected < 0.0):
                source_status = "invalid_expected_counts"
            elif np.any(expected[mask] >= nominal.model.full_well_counts):
                source_status = "expected_saturated_fit_pixel"
            if source_status is not None:
                for arm in arms:
                    rows.append(
                        M1WidthAblationRow(
                            case_id,
                            scenario_id,
                            truth_fwhm_m,
                            arm,
                            source_status,
                            fit_count,
                            0,
                            None,
                            None,
                            None,
                            None,
                            None,
                        )
                    )
                continue
            peak = float(
                np.max(
                    truth.cpu[truth_index]
                    - nominal.model.dark_rate_counts_s * nominal.model.exposure_s
                )
            )
            midpoint = int(
                np.argmin(np.abs(nominal.pixel - 0.5 * (nominal.pixel[0] + nominal.pixel[-1])))
            )
            unit_mid = float(nominal.unit[midpoint])
            amp_lower = nominal.config.background_amplitude_lower_peak_fraction * peak / unit_mid
            amp_upper = nominal.config.background_amplitude_upper_peak_fraction * peak / unit_mid
            amp_starts = amplitude * np.asarray(
                nominal.config.initial_background_amplitude_multipliers, dtype=np.float64
            )
            starts3 = np.asarray(nominal.config.initial_points, dtype=np.float64)
            if not (0.0 < amp_lower < np.min(amp_starts) <= np.max(amp_starts) < amp_upper):
                raise ValueError("M1 width ablation source-amplitude fit bounds are invalid")
            starts4 = tuple(
                (float(row[0]), float(row[1]), float(row[2]), float(amp_starts[index]))
                for index, row in enumerate(starts3)
            )
            common = dict(
                snapshot=atomic.snapshot,
                transitions=transitions,
                instrument=nominal.model,
                observed_counts=expected,
                standard_deviation_counts=detector_count_standard_deviation_counts(
                    expected, nominal.model
                ),
                fit_mask=mask,
                source_background_unit_counts=nominal.unit,
                lower_bounds=(*nominal.config.lower_bounds, amp_lower),
                upper_bounds=(*nominal.config.upper_bounds, amp_upper),
                initial_points=starts4,
                minimum_fit_pixels=nominal.config.minimum_fit_pixels,
                relative_solution_tolerance_in_log_space=(
                    nominal.config.relative_solution_tolerance_in_log_space
                ),
            )
            spec = nominal.specs[nominal_index]
            truth_physical = np.asarray(
                (
                    spec.excitation_temperature_eV,
                    spec.total_upper_column_density_m2,
                    spec.intrinsic_gaussian_sigma_m,
                ),
                dtype=np.float64,
            )
            for arm_index, arm in enumerate(arms):
                if arm == "independent_constraint" and endpoints is not None and any(
                    endpoint.manifest["rows"][nominal_index]["status"] != "compared"
                    for endpoint in endpoints
                ):
                    rows.append(M1WidthAblationRow(
                        case_id, scenario_id, truth_fwhm_m, arm, "source_unavailable",
                        fit_count, 0, None, None, None, None, None,
                    ))
                    continue
                extra: dict[str, Any] = {}
                if arm == "independent_constraint":
                    assert constraint is not None and endpoints is not None
                    assert ilsf_fwhm_bounds_m is not None
                    extra = {
                        "constraint": constraint,
                        "ilsf_fwhm_bounds_m": ilsf_fwhm_bounds_m,
                        "source_unit_at_ilsf_bounds_counts": (endpoints[0].unit, endpoints[1].unit),
                        "minimum_fit_pixels": max(6, nominal.config.minimum_fit_pixels),
                    }
                fit = fit_m1_constrained_width(mode=arm, **(common | extra))
                for fit_attempt in fit.attempts:
                    attempts.append(
                        M1WidthAblationAttempt(
                            case_id,
                            scenario_id,
                            arm,
                            fit_attempt.attempt_index,
                            fit_attempt.status.value,
                            tuple(float(value) for value in fit_attempt.initial_parameters),
                            tuple(float(value) for value in fit_attempt.parameters)
                            if fit_attempt.parameters is not None
                            and np.all(np.isfinite(fit_attempt.parameters))
                            else None,
                            fit_attempt.objective,
                            fit_attempt.evaluations,
                            fit_attempt.error_type,
                            fit_attempt.error_message,
                        )
                    )
                estimate = fit.estimated_physical
                relative_error = (
                    tuple(
                        float(value)
                        for value in (np.asarray(estimate[:3], dtype=np.float64) - truth_physical)
                        / truth_physical
                    )
                    if estimate is not None
                    else None
                )
                if estimate is not None and fit.ilsf_fwhm_m is not None:
                    estimates[case_index, selected_index, arm_index] = (*estimate, fit.ilsf_fwhm_m)
                rows.append(
                    M1WidthAblationRow(
                        case_id=case_id,
                        scenario_id=scenario_id,
                        truth_ilsf_fwhm_m=truth_fwhm_m,
                        arm=arm,
                        status=fit.status,
                        fit_pixel_count=fit.fit_pixel_count,
                        successful_attempts=fit.successful_attempts,
                        data_chi_square=fit.data_chi_square,
                        relative_error=cast(tuple[float, float, float] | None, relative_error),
                        fitted_source_amplitude_W_m2_sr_m=(
                            estimate[3] if estimate is not None else None
                        ),
                        fitted_ilsf_fwhm_m=fit.ilsf_fwhm_m,
                        inconsistent_solutions=fit.inconsistent_solutions,
                        constraint_chi_square=fit.constraint_chi_square,
                    )
                )
    return M1WidthAblationReport(
        tuple(case_ids),
        ids,
        tuple(inputs),
        nominal.pixel,
        fit_masks,
        observed,
        estimates,
        tuple(rows),
        tuple(attempts),
        arms,
        ilsf_fwhm_bounds_m,
    )


def write_m1_width_ablation_report(
    result: M1WidthAblationReport, directory: str | Path
) -> WrittenM1WidthAblationReport:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 width ablation input changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 width ablation: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path = root / "m1-width-ablation.npz"
    manifest_path = root / "m1-width-ablation.manifest.json"
    np.savez_compressed(
        arrays_path,
        pixel_centers_m=result.pixel_centers_m,
        fit_masks=result.fit_masks,
        observed_expected_counts=result.observed_expected_counts,
        estimated_physical=result.estimated_physical,
    )
    payload: dict[str, Any] = {
        "schema_version": "1.1.0" if result.ilsf_fwhm_bounds_m is not None else "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": CONSTRAINED_METHOD if result.ilsf_fwhm_bounds_m is not None else METHOD,
        "noise_mode": "off_asimov_expected_counts",
        "arm_order": list(result.arms),
        "case_ids": list(result.case_ids),
        "scenario_ids": list(result.scenario_ids),
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in result.input_files
        ],
        "rows": _json_items(result.rows, include_constraint=result.ilsf_fwhm_bounds_m is not None),
        "attempts": _json_items(result.attempts),
        "arrays_file_sha256": file_sha256(arrays_path),
    }
    if result.ilsf_fwhm_bounds_m is not None:
        payload["ilsf_fwhm_bounds_m"] = list(result.ilsf_fwhm_bounds_m)
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1WidthAblationReport(root, arrays_path, manifest_path)


def validate_m1_width_ablation_report(directory: str | Path) -> ValidatedM1WidthAblationReport:
    root = Path(directory).resolve()
    manifest_path = root / "m1-width-ablation.manifest.json"
    arrays_path = root / "m1-width-ablation.npz"
    payload: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    constrained = payload.get("schema_version") == "1.1.0"
    if (
        payload.get("schema_version") not in {"1.0.0", "1.1.0"}
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method") != (CONSTRAINED_METHOD if constrained else METHOD)
        or payload.get("noise_mode") != "off_asimov_expected_counts"
        or payload.get("arm_order") != list(CONSTRAINED_ARMS if constrained else ARMS)
        or (constrained and not isinstance(payload.get("ilsf_fwhm_bounds_m"), list))
        or (not constrained and "ilsf_fwhm_bounds_m" in payload)
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
        or file_sha256(arrays_path) != payload.get("arrays_file_sha256")
    ):
        raise ValueError("M1 width ablation manifest identity is invalid")
    inputs = payload.get("input_files")
    if not isinstance(inputs, list) or len(inputs) < (12 if constrained else 6) or len(inputs) % 2:
        raise ValueError("M1 width ablation input list is invalid")
    expected_prefix = [
        "nominal_source_manifest", "nominal_source_arrays",
        "amplitude_reference_manifest", "amplitude_reference_arrays",
    ]
    if constrained:
        expected_prefix.extend((
            "constraint_snapshot", "constraint_source",
            "lower_endpoint_manifest", "lower_endpoint_arrays",
            "upper_endpoint_manifest", "upper_endpoint_arrays",
        ))
    if [item.get("label") for item in inputs[:len(expected_prefix)]] != expected_prefix:
        raise ValueError("M1 width ablation input labels are invalid")
    truth_start = len(expected_prefix)
    case_ids = payload.get("case_ids")
    if not isinstance(case_ids, list) or len(inputs) != truth_start + 2 * len(case_ids):
        raise ValueError("M1 width ablation truth input labels are invalid")
    if any(
        inputs[index].get("label") != f"truth_manifest_{case_ids[(index - truth_start) // 2]}"
        or inputs[index + 1].get("label")
        != f"truth_arrays_{case_ids[(index - truth_start) // 2]}"
        for index in range(truth_start, len(inputs), 2)
    ):
        raise ValueError("M1 width ablation truth input labels are invalid")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 width ablation input hash mismatch: {item['label']}")
    extra: dict[str, Any] = {}
    if constrained:
        bounds = payload["ilsf_fwhm_bounds_m"]
        if len(bounds) != 2 or not all(isinstance(value, (int, float)) for value in bounds):
            raise ValueError("M1 width ablation ILSF bounds are invalid")
        extra = {
            "constraint_snapshot_path": Path(inputs[4]["path"]),
            "constraint_source_path": Path(inputs[5]["path"]),
            "ilsf_fwhm_bounds_m": (float(bounds[0]), float(bounds[1])),
            "source_unit_endpoint_directories": (
                Path(inputs[6]["path"]).parent, Path(inputs[8]["path"]).parent
            ),
        }
    rebuilt = build_m1_width_ablation_report(
        Path(inputs[0]["path"]).parent,
        Path(inputs[2]["path"]).parent,
        [Path(inputs[index]["path"]).parent for index in range(truth_start, len(inputs), 2)],
        scenario_ids=tuple(payload["scenario_ids"]),
        **extra,
    )
    if (
        payload.get("case_ids") != list(rebuilt.case_ids)
        or payload.get("rows") != _json_items(rebuilt.rows, include_constraint=constrained)
        or payload.get("attempts") != _json_items(rebuilt.attempts)
        or inputs
        != [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in rebuilt.input_files
        ]
    ):
        raise ValueError("M1 width ablation rows differ from source replay")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        if set(arrays.files) != {
            "pixel_centers_m",
            "fit_masks",
            "observed_expected_counts",
            "estimated_physical",
        }:
            raise ValueError("M1 width ablation array fields are invalid")
        for field in arrays.files:
            if not np.array_equal(arrays[field], getattr(rebuilt, field), equal_nan=True):
                raise ValueError(f"M1 width ablation array differs: {field}")
    return ValidatedM1WidthAblationReport(
        row_count=len(rebuilt.rows),
        case_count=len(rebuilt.case_ids),
        not_identifiable_count=sum(row.status == "not_identifiable" for row in rebuilt.rows),
        manifest_file_sha256=file_sha256(manifest_path),
    )
