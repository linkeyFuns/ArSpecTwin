"""Run an auditable exact-line M1 multi-start recovery baseline."""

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
from arspectwin.infer import fit_wls_multistart
from arspectwin.spectra import (
    atomic_m1_line_radiance,
    make_atomic_m1_log_line_radiance_forward,
)


def _canonical_json(payload: object) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _load_mapping(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        payload = json.load(stream) if path.suffix == ".json" else yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError(f"expected a mapping in {path}")
    return payload


def _require_pair(mapping: dict[str, Any], key: str) -> np.ndarray:
    values = np.asarray(mapping[key], dtype=np.float64)
    if values.shape != (2,) or not np.all(np.isfinite(values)) or np.any(values <= 0.0):
        raise ValueError(f"{key} must contain two positive finite values")
    return values


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    config_path = root / "configs" / "infer" / "ar_i_m1_line_recovery_v0.1.0.yaml"
    config = _load_mapping(config_path)
    source_manifest_path = root / str(config["source_dataset_manifest"])
    atomic_path = root / str(config["atomic_snapshot"])
    selection_path = root / str(config["line_selection"])
    output_directory = root / "reports" / "m7_ar_i_m1_line_recovery_v0.1.0"
    output_directory.mkdir(parents=True, exist_ok=True)

    source = _load_mapping(source_manifest_path)
    atomic = load_atomic_snapshot(atomic_path)
    selection = load_line_selection(selection_path)
    transitions = match_line_selection(atomic.snapshot, selection)
    source_identity = source["input_identity"]
    if not isinstance(source_identity, dict):
        raise ValueError("source dataset input_identity must be a mapping")
    expected_identities = {
        "atomic_snapshot_id": atomic.snapshot.snapshot_id,
        "atomic_snapshot_file_sha256": atomic.file_hash,
        "line_selection_id": selection.selection_id,
        "line_selection_file_sha256": file_sha256(selection_path),
    }
    for key, expected in expected_identities.items():
        if source_identity.get(key) != expected:
            raise ValueError(f"source dataset identity mismatch for {key}")

    parameterization = config["parameterization"]
    observation_contract = config["observation_contract"]
    if not isinstance(parameterization, dict) or not isinstance(observation_contract, dict):
        raise ValueError("invalid recovery configuration sections")
    lower = _require_pair(parameterization, "lower_bounds")
    upper = _require_pair(parameterization, "upper_bounds")
    starts = np.asarray(parameterization["initial_points"], dtype=np.float64)
    if starts.ndim != 2 or starts.shape[1:] != (2,) or np.any(starts <= 0.0):
        raise ValueError("initial_points must be a positive N-by-2 array")
    relative_sigma = float(observation_contract["relative_standard_deviation_for_weighting"])
    solution_tolerance = float(
        parameterization["relative_solution_tolerance_in_log_space"]
    )
    model = make_atomic_m1_log_line_radiance_forward(atomic.snapshot, transitions)

    records: list[dict[str, Any]] = []
    temperature_errors: list[float] = []
    column_errors: list[float] = []
    samples = source["samples"]
    if not isinstance(samples, list):
        raise ValueError("source dataset samples must be a list")
    for sample in samples:
        if not isinstance(sample, dict) or not isinstance(sample.get("parameters"), dict):
            raise ValueError("invalid source sample record")
        parameters = sample["parameters"]
        excitation_temperature_eV = float(parameters["excitation_temperature_eV"])
        total_upper_column_density_m2 = float(parameters["total_upper_column_density_m2"])
        observation = atomic_m1_line_radiance(
            atomic.snapshot,
            transitions,
            excitation_temperature_eV=excitation_temperature_eV,
            total_upper_column_density_m2=total_upper_column_density_m2,
        ).integrated_line_radiance_W_m2_sr
        standard_deviation = np.maximum(
            observation * relative_sigma,
            np.finfo(np.float64).tiny,
        )
        result = fit_wls_multistart(
            observation,
            standard_deviation,
            model,
            initial_points=np.log(starts),
            parameter_scales=np.ones(2),
            bounds=(np.log(lower), np.log(upper)),
            relative_solution_tolerance=solution_tolerance,
        )
        recovered = (
            None if result.best_parameters is None else np.exp(result.best_parameters)
        )
        if recovered is None:
            recovery_status = "optimizer_failed"
            relative_errors = None
        else:
            recovery_status = "success"
            truth = np.array(
                [excitation_temperature_eV, total_upper_column_density_m2],
                dtype=np.float64,
            )
            relative_errors_array = np.abs(recovered - truth) / truth
            relative_errors = relative_errors_array.tolist()
            temperature_errors.append(float(relative_errors_array[0]))
            column_errors.append(float(relative_errors_array[1]))
        records.append(
            {
                "sample_index": int(sample["sample_index"]),
                "sample_id": str(sample["sample_id"]),
                "source_sample_status": str(sample["status"]),
                "source_qc_flags": list(sample["qc_flags"]),
                "recovery_status": recovery_status,
                "truth": {
                    "excitation_temperature_eV": excitation_temperature_eV,
                    "total_upper_column_density_m2": total_upper_column_density_m2,
                },
                "recovered": None
                if recovered is None
                else {
                    "excitation_temperature_eV": float(recovered[0]),
                    "total_upper_column_density_m2": float(recovered[1]),
                },
                "relative_absolute_error": None
                if relative_errors is None
                else {
                    "excitation_temperature": relative_errors[0],
                    "total_upper_column_density": relative_errors[1],
                },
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
                "attempts": [
                    {
                        "attempt_index": attempt.attempt_index,
                        "initial_physical_parameters": np.exp(
                            attempt.initial_parameters
                        ).tolist(),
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
                    for attempt in result.attempts
                ],
            }
        )

    successful_count = sum(record["recovery_status"] == "success" for record in records)
    payload: dict[str, Any] = {
        "schema_version": str(config["schema_version"]),
        "recovery_id": str(config["recovery_id"]),
        "purpose": str(config["purpose"]),
        "validation_status": str(config["validation_status"]),
        "scope_statement": (
            "Exact integrated-line software closure only; no line profile, instrument "
            "response, detector noise, calibration uncertainty, or experimental data."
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
            **expected_identities,
        },
        "observation_contract": observation_contract,
        "parameterization": parameterization,
        "process_switches": config["process_switches"],
        "ablation_path": str(config["ablation_path"]),
        "transition_count": len(transitions),
        "sample_count": len(records),
        "recovery_status_counts": {
            "success": successful_count,
            "optimizer_failed": len(records) - successful_count,
        },
        "source_sample_status_counts": {
            status: sum(record["source_sample_status"] == status for record in records)
            for status in ("success", "qc_failed", "model_failed")
        },
        "aggregate_relative_absolute_error": {
            "excitation_temperature_max": max(temperature_errors, default=None),
            "excitation_temperature_median": (
                float(np.median(temperature_errors)) if temperature_errors else None
            ),
            "total_upper_column_density_max": max(column_errors, default=None),
            "total_upper_column_density_median": (
                float(np.median(column_errors)) if column_errors else None
            ),
        },
        "records": records,
    }
    content_hash = hashlib.sha256(_canonical_json(payload)).hexdigest()
    payload["content_sha256"] = content_hash

    report_path = output_directory / "ar-i-m1-line-recovery-v0.1.0.json"
    report_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    data_card_path = output_directory / "DATA_CARD.md"
    error_summary = payload["aggregate_relative_absolute_error"]
    data_card_path.write_text(
        "# M7 Ar I M1 exact-line recovery\n\n"
        "This artifact tests software closure for multi-start weighted least squares over "
        "12 integrated Ar I line radiances. It does not invert detector counts and is not "
        "an experimental validation. The fitted excitation temperature is not electron "
        "temperature.\n\n"
        f"- Samples: {len(records)}\n"
        f"- Successful recoveries: {successful_count}\n"
        f"- Preserved source QC-failed samples: "
        f"{payload['source_sample_status_counts']['qc_failed']}\n"
        f"- Maximum relative excitation-temperature error: "
        f"{error_summary['excitation_temperature_max']:.6e}\n"
        f"- Maximum relative column-density error: "
        f"{error_summary['total_upper_column_density_max']:.6e}\n"
        f"- Canonical content SHA-256: `{content_hash}`\n\n"
        "See the JSON report for every start, optimizer status, boundary flag, solution "
        "separation, source status, and source QC flag.\n",
        encoding="utf-8",
    )
    print(report_path)
    print(data_card_path)
    print(f"content sha256: {content_hash}")
    print(f"successful recoveries: {successful_count}/{len(records)}")
    print(f"max errors: {error_summary}")


if __name__ == "__main__":
    main()
