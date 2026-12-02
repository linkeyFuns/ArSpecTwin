"""Run the non-deployable known-intrinsic-width M1 count-recovery ablation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
    fit_wls_multistart,
    make_m1_log_expected_count_forward,
)
from arspectwin.instrument import (
    GaussianLineInstrumentOperator,
    load_general_spectrometer_config,
)
from arspectwin.simulate import batch_sample_detector_masks, load_batch_artifact_arrays


def _canonical_json(payload: object) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _mapping(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        payload = json.load(stream) if path.suffix == ".json" else yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError(f"expected a mapping in {path}")
    return payload


def _validate_content_hash(payload: dict[str, Any], *, label: str) -> str:
    copied = dict(payload)
    expected = str(copied.pop("content_sha256"))
    actual = hashlib.sha256(_canonical_json(copied)).hexdigest()
    if actual != expected:
        raise ValueError(f"{label} canonical content hash mismatch")
    return expected


def _attempt_payload(attempt: Any) -> dict[str, Any]:
    return {
        "attempt_index": attempt.attempt_index,
        "initial_physical_parameters": np.exp(attempt.initial_parameters).tolist(),
        "status": attempt.status.value,
        "recovered_physical_parameters": None
        if attempt.parameters is None
        else np.exp(attempt.parameters).tolist(),
        "objective": attempt.objective,
        "message": attempt.message,
        "evaluations": attempt.evaluations,
        "active_bounds": None
        if attempt.active_bounds is None
        else attempt.active_bounds.tolist(),
        "error_type": attempt.error_type,
        "error_message": attempt.error_message,
    }


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    config_path = (
        root
        / "configs"
        / "infer"
        / "ar_i_m1_count_recovery_known_width_ablation_v0.1.0.yaml"
    )
    config = _mapping(config_path)
    source_manifest_path = root / str(config["source_dataset_manifest"])
    source_arrays_path = root / str(config["source_dataset_arrays"])
    baseline_path = root / str(config["baseline_recovery_report"])
    atomic_path = root / str(config["atomic_snapshot"])
    selection_path = root / str(config["line_selection"])
    instrument_path = root / str(config["instrument"])
    output_directory = root / "reports" / "m7_ar_i_m1_known_width_ablation_v0.1.0"
    output_directory.mkdir(parents=True, exist_ok=True)

    source = _mapping(source_manifest_path)
    baseline = _mapping(baseline_path)
    baseline_content_hash = _validate_content_hash(baseline, label="baseline recovery")
    atomic = load_atomic_snapshot(atomic_path)
    selection = load_line_selection(selection_path)
    transitions = match_line_selection(atomic.snapshot, selection)
    loaded_instrument = load_general_spectrometer_config(instrument_path)
    instrument = loaded_instrument.model
    source_identity = source["input_identity"]
    if not isinstance(source_identity, dict):
        raise ValueError("source input_identity must be a mapping")
    expected_identity = {
        "atomic_snapshot_id": atomic.snapshot.snapshot_id,
        "atomic_snapshot_file_sha256": atomic.file_hash,
        "line_selection_id": selection.selection_id,
        "line_selection_file_sha256": file_sha256(selection_path),
        "instrument_model_id": instrument.model_id,
        "instrument_config_sha256": loaded_instrument.file_hash,
    }
    for key, expected in expected_identity.items():
        if source_identity.get(key) != expected:
            raise ValueError(f"source dataset identity mismatch for {key}")
    if baseline["input_identity"]["source_dataset_content_sha256"] != source["content_sha256"]:
        raise ValueError("baseline and ablation source datasets do not match")
    if file_sha256(source_arrays_path).removeprefix("sha256:") != source["arrays_file_sha256"]:
        raise ValueError("source dataset arrays hash mismatch")

    batch_arrays = load_batch_artifact_arrays(source_manifest_path, source_arrays_path)
    parameter_values = batch_arrays.parameter_values
    outputs = batch_arrays.outputs
    samples = source["samples"]
    baseline_records = baseline["records"]
    if not isinstance(samples, list) or not isinstance(baseline_records, list):
        raise ValueError("source and baseline records must be lists")
    if len(samples) != len(baseline_records) or parameter_values.shape != (len(samples), 3):
        raise ValueError("source, baseline, and parameter rows do not align")

    centers_m = np.array(
        [transition.wavelength_nm * 1e-9 for transition in transitions],
        dtype=np.float64,
    )
    operator = GaussianLineInstrumentOperator.from_model(instrument, centers_m)
    observation_config = config["observation_contract"]
    parameterization = config["parameterization"]
    thresholds = config["software_qc_thresholds"]
    if not all(
        isinstance(section, dict)
        for section in (observation_config, parameterization, thresholds)
    ):
        raise ValueError("invalid known-width configuration section")
    lower = np.asarray(parameterization["lower_bounds"], dtype=np.float64)
    upper = np.asarray(parameterization["upper_bounds"], dtype=np.float64)
    starts = np.asarray(parameterization["initial_points"], dtype=np.float64)
    if (
        lower.shape != (2,)
        or upper.shape != (2,)
        or starts.ndim != 2
        or starts.shape[1:] != (2,)
        or np.any(lower <= 0.0)
        or np.any(upper <= lower)
        or np.any(starts <= 0.0)
    ):
        raise ValueError("invalid positive two-parameter bounds or initial points")
    solution_tolerance = float(
        parameterization["relative_solution_tolerance_in_log_space"]
    )
    saturation_margin = float(observation_config["saturation_margin_counts"])
    window_half_width_m = float(observation_config["line_window_half_width_m"])
    line_window_mask = np.any(
        np.abs(instrument.pixel_centers_m[:, np.newaxis] - centers_m[np.newaxis, :])
        <= window_half_width_m,
        axis=1,
    )

    records: list[dict[str, Any]] = []
    error_rows: list[np.ndarray] = []
    for sample_index, (sample, baseline_record) in enumerate(
        zip(samples, baseline_records, strict=True)
    ):
        truth = parameter_values[sample_index]
        counts = outputs[sample_index]
        record: dict[str, Any] = {
            "sample_index": sample_index,
            "sample_id": str(sample["sample_id"]),
            "source_sample_status": str(sample["status"]),
            "source_qc_flags": list(sample["qc_flags"]),
            "baseline_recovery_status": str(baseline_record["recovery_status"]),
            "truth_fitted_physical_parameters": truth[:2].tolist(),
            "oracle_fixed_intrinsic_gaussian_sigma_m": float(truth[2]),
            "maximum_line_window_counts": float(np.max(counts[line_window_mask])),
        }
        try:
            sample_masks = batch_sample_detector_masks(batch_arrays, sample_index)
            fit_mask = detector_count_fit_mask(
                counts,
                instrument,
                saturated_mask=sample_masks.saturated_mask,
                bad_pixel_mask=sample_masks.bad_pixel_mask,
                cosmic_ray_mask=sample_masks.cosmic_ray_mask,
                saturation_margin_counts=saturation_margin,
            ) & line_window_mask
            fit_pixel_count = int(np.count_nonzero(fit_mask))
            if fit_pixel_count < int(thresholds["minimum_fit_pixels"]):
                raise ValueError("too few usable line-window pixels")
            standard_deviation = detector_count_standard_deviation_counts(counts, instrument)
            forward = make_m1_log_expected_count_forward(
                atomic.snapshot,
                transitions,
                operator,
                fit_mask=fit_mask,
                fixed_intrinsic_gaussian_sigma_m=float(truth[2]),
            )
            result = fit_wls_multistart(
                counts[fit_mask],
                standard_deviation[fit_mask],
                forward,
                initial_points=np.log(starts),
                parameter_scales=np.ones(2),
                bounds=(np.log(lower), np.log(upper)),
                relative_solution_tolerance=solution_tolerance,
            )
            if result.best_parameters is None:
                record.update(
                    {
                        "recovery_status": "optimizer_failed",
                        "recovery_qc_flags": [],
                        "fit_pixel_count": fit_pixel_count,
                        "detector_mask_source": sample_masks.source,
                        "recovered_physical_parameters": None,
                        "relative_absolute_errors": None,
                        "attempts": [_attempt_payload(item) for item in result.attempts],
                    }
                )
                records.append(record)
                continue
            recovered = np.exp(result.best_parameters)
            errors = np.abs(recovered - truth[:2]) / truth[:2]
            qc_flags: list[str] = []
            if errors[0] > float(
                thresholds["maximum_relative_excitation_temperature_error"]
            ):
                qc_flags.append("excitation_temperature_error_exceeded")
            if errors[1] > float(
                thresholds["maximum_relative_total_upper_column_density_error"]
            ):
                qc_flags.append("total_upper_column_density_error_exceeded")
            if (
                bool(thresholds["reject_best_solution_on_boundary"])
                and result.best_solution_on_boundary
            ):
                qc_flags.append("best_solution_on_boundary")
            if (
                bool(thresholds["reject_inconsistent_solutions"])
                and result.inconsistent_solutions
            ):
                qc_flags.append("inconsistent_multistart_solutions")
            error_rows.append(errors)
            record.update(
                {
                    "recovery_status": "qc_failed" if qc_flags else "success",
                    "recovery_qc_flags": qc_flags,
                    "fit_pixel_count": fit_pixel_count,
                    "detector_mask_source": sample_masks.source,
                    "recovered_physical_parameters": recovered.tolist(),
                    "relative_absolute_errors": errors.tolist(),
                    "diagnostics": {
                        "successful_attempts": result.successful_attempts,
                        "attempt_count": len(result.attempts),
                        "best_attempt_index": result.best_attempt_index,
                        "best_chi_square": result.best_objective,
                        "best_solution_on_boundary": result.best_solution_on_boundary,
                        "maximum_scaled_solution_separation": (
                            result.maximum_scaled_solution_separation
                        ),
                        "inconsistent_solutions": result.inconsistent_solutions,
                    },
                    "attempts": [_attempt_payload(item) for item in result.attempts],
                }
            )
        except Exception as error:  # noqa: BLE001 - preserve every failed sample.
            record.update(
                {
                    "recovery_status": "model_failed",
                    "recovery_qc_flags": [],
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                }
            )
        records.append(record)

    status_counts = {
        status: sum(record["recovery_status"] == status for record in records)
        for status in ("success", "qc_failed", "optimizer_failed", "model_failed")
    }
    error_array = np.vstack(error_rows) if error_rows else np.empty((0, 2))
    baseline_pass = sum(record["recovery_status"] == "success" for record in baseline_records)
    payload: dict[str, Any] = {
        "schema_version": str(config["schema_version"]),
        "recovery_id": str(config["recovery_id"]),
        "purpose": str(config["purpose"]),
        "validation_status": str(config["validation_status"]),
        "scope_statement": (
            "Non-deployable oracle ablation: every sample uses its synthetic true intrinsic "
            "Gaussian width. This is a conditional software upper bound, not a diagnostic claim."
        ),
        "temperature_semantics": (
            "excitation_temperature_eV is an effective excitation temperature, not "
            "electron temperature"
        ),
        "input_identity": {
            "config_file_sha256": file_sha256(config_path),
            "source_dataset_id": str(source["dataset_id"]),
            "source_dataset_content_sha256": str(source["content_sha256"]),
            "source_dataset_manifest_file_sha256": file_sha256(source_manifest_path),
            "source_dataset_arrays_file_sha256": file_sha256(source_arrays_path),
            "source_batch_schema_version": batch_arrays.schema_version,
            "baseline_recovery_content_sha256": baseline_content_hash,
            "baseline_recovery_file_sha256": file_sha256(baseline_path),
            **expected_identity,
        },
        "detector_mask_policy": (
            "stored per-pixel masks required for batch schema 1.1.0; explicit legacy "
            "reconstruction allowed only for schema 1.0.0"
        ),
        "observation_contract": observation_config,
        "parameterization": parameterization,
        "software_qc_thresholds": thresholds,
        "process_switches": config["process_switches"],
        "ablation_path": str(config["ablation_path"]),
        "sample_count": len(records),
        "recovery_status_counts": status_counts,
        "baseline_success_count": baseline_pass,
        "success_count_change_from_baseline": status_counts["success"] - baseline_pass,
        "aggregate_relative_absolute_error": {
            "maximum": np.max(error_array, axis=0).tolist() if error_array.size else None,
            "median": np.median(error_array, axis=0).tolist() if error_array.size else None,
            "p90": np.quantile(error_array, 0.9, axis=0).tolist()
            if error_array.size
            else None,
        },
        "records": records,
    }
    content_hash = hashlib.sha256(_canonical_json(payload)).hexdigest()
    payload["content_sha256"] = content_hash
    report_path = output_directory / "ar-i-m1-known-width-ablation-v0.1.0.json"
    report_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    data_card_path = output_directory / "DATA_CARD.md"
    data_card_path.write_text(
        "# M7 known-intrinsic-width oracle ablation\n\n"
        "Each synthetic sample is fitted with its true intrinsic Gaussian width fixed. This is "
        "a non-deployable conditional upper bound used only to isolate width-related "
        "identifiability. It is not an experimental or practical diagnostic claim. Excitation "
        "temperature is not electron temperature.\n\n"
        f"- Samples: {len(records)}\n"
        f"- Recovery statuses: `{status_counts}`\n"
        f"- Three-parameter baseline pass count: {baseline_pass}\n"
        f"- Pass-count change: {status_counts['success'] - baseline_pass:+d}\n"
        f"- Relative-error summary: `{payload['aggregate_relative_absolute_error']}`\n"
        f"- Canonical content SHA-256: `{content_hash}`\n",
        encoding="utf-8",
    )
    print(report_path)
    print(data_card_path)
    print(f"content sha256: {content_hash}")
    print(f"recovery status counts: {status_counts}")
    print(f"pass-count change from baseline: {status_counts['success'] - baseline_pass:+d}")
    print(f"relative-error summary: {payload['aggregate_relative_absolute_error']}")


if __name__ == "__main__":
    main()
