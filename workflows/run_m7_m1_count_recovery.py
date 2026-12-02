"""Recover M1 parameters from the stochastic M6 generic-instrument counts."""

from __future__ import annotations

import argparse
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
    simulate_general_spectrometer,
)
from arspectwin.simulate import batch_sample_detector_masks, load_batch_artifact_arrays
from arspectwin.spectra import atomic_m1_line_radiance, atomic_m1_spectrum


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


def _positive_array(mapping: dict[str, Any], key: str, shape: tuple[int, ...]) -> np.ndarray:
    values = np.asarray(mapping[key], dtype=np.float64)
    if values.shape != shape or not np.all(np.isfinite(values)) or np.any(values <= 0.0):
        raise ValueError(f"{key} must have shape {shape} and contain positive finite values")
    return values


def _backend_agreement(
    config: dict[str, Any],
    atomic: Any,
    transitions: Any,
    instrument: Any,
    operator: GaussianLineInstrumentOperator,
) -> list[dict[str, float]]:
    points = int(config["cpu_reference_source_grid_points"])
    source_wavelength_m = np.linspace(
        instrument.pixel_edges_m[0],
        instrument.pixel_edges_m[-1],
        points,
    )
    excitation_temperature_eV = float(config["reference_excitation_temperature_eV"])
    total_upper_column_density_m2 = float(
        config["reference_total_upper_column_density_m2"]
    )
    active_minimum = float(config["active_pixel_minimum_expected_counts"])
    maximum_l2 = float(config["maximum_relative_l2_error"])
    maximum_active = float(config["maximum_active_pixel_relative_error"])
    line_result = atomic_m1_line_radiance(
        atomic,
        transitions,
        excitation_temperature_eV=excitation_temperature_eV,
        total_upper_column_density_m2=total_upper_column_density_m2,
    )
    diagnostics: list[dict[str, float]] = []
    for intrinsic_sigma_m in config["intrinsic_gaussian_sigma_m"]:
        sigma = float(intrinsic_sigma_m)
        spectrum = atomic_m1_spectrum(
            atomic,
            transitions,
            source_wavelength_m,
            excitation_temperature_eV=excitation_temperature_eV,
            total_upper_column_density_m2=total_upper_column_density_m2,
            gaussian_sigma_m=sigma,
            lorentz_hwhm_m=0.0,
        )
        golden = simulate_general_spectrometer(
            spectrum.wavelength_m,
            spectrum.spectral_density_W_m2_sr_m,
            instrument,
        ).expected_linear_counts
        fast = operator.expected_linear_counts(
            line_result.integrated_line_radiance_W_m2_sr,
            sigma,
        )
        relative_l2 = float(np.linalg.norm(fast - golden) / np.linalg.norm(golden))
        active = golden > active_minimum
        active_relative = float(
            np.max(np.abs(fast[active] - golden[active]) / golden[active])
        )
        if relative_l2 > maximum_l2 or active_relative > maximum_active:
            raise ValueError("analytic line backend failed its CPU golden tolerance")
        diagnostics.append(
            {
                "intrinsic_gaussian_sigma_m": sigma,
                "relative_l2_error": relative_l2,
                "maximum_active_pixel_relative_error": active_relative,
            }
        )
    return diagnostics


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


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        default="configs/infer/ar_i_m1_count_recovery_v0.1.0.yaml",
        help="Recovery configuration path, relative to the repository root unless absolute.",
    )
    parser.add_argument(
        "--output-directory",
        default="reports/m7_ar_i_m1_count_recovery_v0.1.0",
        help="Report directory, relative to the repository root unless absolute.",
    )
    return parser.parse_args()


def _repo_path(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _validated_evaluation_protocol(
    root: Path, config: dict[str, Any]
) -> dict[str, object] | None:
    raw = config.get("evaluation_protocol")
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("evaluation_protocol must be a mapping")
    protocol: dict[str, object] = dict(raw)
    frozen_path_value = protocol.get("frozen_recovery_config")
    expected_hash = protocol.get("frozen_recovery_config_file_sha256")
    if not isinstance(frozen_path_value, str) or not isinstance(expected_hash, str):
        raise ValueError("evaluation_protocol must identify the frozen recovery config and hash")
    frozen_path = _repo_path(root, frozen_path_value)
    if file_sha256(frozen_path) != expected_hash:
        raise ValueError("frozen recovery configuration hash mismatch")
    frozen = _mapping(frozen_path)
    frozen_fields = ("backend_contract", "parameterization", "software_qc_thresholds")
    changed = [key for key in frozen_fields if config.get(key) != frozen.get(key)]
    observation_fields = (
        "quantity",
        "uncertainty_model",
        "saturation_margin_counts",
        "line_window_half_width_m",
    )
    process_fields = (
        "integrated_optically_thin_line_emission",
        "intrinsic_gaussian_line_profile",
        "constant_gaussian_ilsf",
        "flat_instrument_response",
        "detector_noise_in_observation",
        "adc_quantization_in_observation",
        "detector_nonlinearity",
    )
    for key in observation_fields:
        if config.get("observation_contract", {}).get(key) != frozen.get(
            "observation_contract", {}
        ).get(key):
            changed.append(f"observation_contract.{key}")
    for key in process_fields:
        if config.get("process_switches", {}).get(key) != frozen.get(
            "process_switches", {}
        ).get(key):
            changed.append(f"process_switches.{key}")
    if changed:
        raise ValueError(f"holdout recovery configuration changed frozen fields: {changed}")
    protocol["frozen_fields_unchanged"] = True
    return protocol


def main() -> None:
    arguments = _arguments()
    root = Path(__file__).resolve().parents[1]
    config_path = _repo_path(root, str(arguments.config))
    config = _mapping(config_path)
    evaluation_protocol = _validated_evaluation_protocol(root, config)
    source_manifest_path = root / str(config["source_dataset_manifest"])
    source_arrays_path = root / str(config["source_dataset_arrays"])
    atomic_path = root / str(config["atomic_snapshot"])
    selection_path = root / str(config["line_selection"])
    instrument_path = root / str(config["instrument"])
    output_directory = _repo_path(root, str(arguments.output_directory))
    output_directory.mkdir(parents=True, exist_ok=True)

    source = _mapping(source_manifest_path)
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
    if file_sha256(source_arrays_path).removeprefix("sha256:") != source["arrays_file_sha256"]:
        raise ValueError("source dataset arrays hash mismatch")

    batch_arrays = load_batch_artifact_arrays(source_manifest_path, source_arrays_path)
    mask_contract = config.get("mask_consumption_contract")
    required_masks = {
        "saturated_mask": False,
        "bad_pixel_mask": False,
        "cosmic_ray_mask": False,
    }
    legacy_reconstruction_allowed = True
    if mask_contract is not None:
        if not isinstance(mask_contract, dict):
            raise ValueError("mask_consumption_contract must be a mapping")
        required_schema = str(mask_contract["required_batch_schema_version"])
        if batch_arrays.schema_version != required_schema:
            raise ValueError("source batch schema does not meet the mask-consumption contract")
        contract_keys = {
            "saturated_mask": "require_saturated_mask_for_every_sample",
            "bad_pixel_mask": "require_bad_pixel_mask_for_every_sample",
            "cosmic_ray_mask": "require_cosmic_ray_mask_for_every_sample",
        }
        for mask_name, contract_key in contract_keys.items():
            value = mask_contract.get(contract_key)
            if not isinstance(value, bool):
                raise ValueError(f"{contract_key} must be boolean")
            required_masks[mask_name] = value
        legacy_value = mask_contract.get("legacy_reconstruction_allowed")
        if not isinstance(legacy_value, bool):
            raise ValueError("legacy_reconstruction_allowed must be boolean")
        legacy_reconstruction_allowed = legacy_value
    parameter_values = batch_arrays.parameter_values
    outputs = batch_arrays.outputs
    samples = source["samples"]
    if not isinstance(samples, list) or parameter_values.shape != (len(samples), 3):
        raise ValueError("source parameter array does not match the sample manifest")
    if outputs.shape != (len(samples), instrument.pixel_edges_m.size - 1):
        raise ValueError("source count array does not match samples and instrument pixels")

    centers_m = np.array(
        [transition.wavelength_nm * 1e-9 for transition in transitions],
        dtype=np.float64,
    )
    operator = GaussianLineInstrumentOperator.from_model(instrument, centers_m)
    backend_config = config["backend_contract"]
    observation_config = config["observation_contract"]
    parameterization = config["parameterization"]
    thresholds = config["software_qc_thresholds"]
    if not all(
        isinstance(section, dict)
        for section in (backend_config, observation_config, parameterization, thresholds)
    ):
        raise ValueError("invalid count-recovery configuration section")
    backend_diagnostics = _backend_agreement(
        backend_config,
        atomic.snapshot,
        transitions,
        instrument,
        operator,
    )
    lower = _positive_array(parameterization, "lower_bounds", (3,))
    upper = _positive_array(parameterization, "upper_bounds", (3,))
    starts = np.asarray(parameterization["initial_points"], dtype=np.float64)
    if starts.ndim != 2 or starts.shape[1:] != (3,) or np.any(starts <= 0.0):
        raise ValueError("initial_points must be a positive N-by-3 array")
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
    recovered_rows: list[np.ndarray] = []
    relative_error_rows: list[np.ndarray] = []
    for sample_index, sample in enumerate(samples):
        source_status = str(sample["status"])
        source_qc_flags = list(sample["qc_flags"])
        truth = parameter_values[sample_index]
        counts = outputs[sample_index]
        record: dict[str, Any] = {
            "sample_index": sample_index,
            "sample_id": str(sample["sample_id"]),
            "source_sample_status": source_status,
            "source_qc_flags": source_qc_flags,
            "truth_physical_parameters": truth.tolist(),
            "maximum_observed_counts": float(np.max(counts)),
            "maximum_line_window_counts": float(np.max(counts[line_window_mask])),
        }
        try:
            sample_masks = batch_sample_detector_masks(batch_arrays, sample_index)
            if (
                sample_masks.source == "legacy_unavailable"
                and not legacy_reconstruction_allowed
            ):
                raise ValueError("legacy detector-mask reconstruction is disabled")
            for mask_name, required in required_masks.items():
                if required and getattr(sample_masks, mask_name) is None:
                    raise ValueError(f"required {mask_name} is unavailable")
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
            )
            result = fit_wls_multistart(
                counts[fit_mask],
                standard_deviation[fit_mask],
                forward,
                initial_points=np.log(starts),
                parameter_scales=np.ones(3),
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
                        "saturated_pixel_count": int(
                            np.count_nonzero(sample_masks.saturated_mask)
                            if sample_masks.saturated_mask is not None
                            else np.count_nonzero(counts >= instrument.full_well_counts)
                        ),
                        "recovered_physical_parameters": None,
                        "relative_absolute_errors": None,
                        "attempts": [_attempt_payload(item) for item in result.attempts],
                    }
                )
                records.append(record)
                continue
            recovered = np.exp(result.best_parameters)
            errors = np.abs(recovered - truth) / truth
            qc_flags: list[str] = []
            limits = (
                float(thresholds["maximum_relative_excitation_temperature_error"]),
                float(thresholds["maximum_relative_total_upper_column_density_error"]),
                float(thresholds["maximum_relative_intrinsic_gaussian_sigma_error"]),
            )
            names = (
                "excitation_temperature_error_exceeded",
                "total_upper_column_density_error_exceeded",
                "intrinsic_gaussian_sigma_error_exceeded",
            )
            qc_flags.extend(
                name
                for name, error, limit in zip(names, errors, limits, strict=True)
                if error > limit
            )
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
            recovered_rows.append(recovered)
            relative_error_rows.append(errors)
            record.update(
                {
                    "recovery_status": "qc_failed" if qc_flags else "success",
                    "recovery_qc_flags": qc_flags,
                    "fit_pixel_count": fit_pixel_count,
                    "detector_mask_source": sample_masks.source,
                    "saturated_pixel_count": int(
                        np.count_nonzero(sample_masks.saturated_mask)
                        if sample_masks.saturated_mask is not None
                        else np.count_nonzero(counts >= instrument.full_well_counts)
                    ),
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
        except Exception as error:  # noqa: BLE001 - sample failures are retained by contract.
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
    error_array = (
        np.vstack(relative_error_rows)
        if relative_error_rows
        else np.empty((0, 3), dtype=np.float64)
    )
    payload: dict[str, Any] = {
        "schema_version": str(config["schema_version"]),
        "recovery_id": str(config["recovery_id"]),
        "purpose": str(config["purpose"]),
        "validation_status": str(config["validation_status"]),
        "evaluation_protocol": evaluation_protocol,
        "scope_statement": (
            "Recovery from synthetic stochastic generic-instrument counts; not calibrated "
            "instrument data or experimental validation."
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
            **expected_identity,
        },
        "detector_mask_policy": (
            "batch schema 1.1.0 consumes stored per-pixel masks; schema 1.0.0 may "
            "reconstruct masks only when the explicit consumption contract permits it"
        ),
        "mask_consumption_contract": mask_contract,
        "backend_contract": backend_config,
        "backend_cpu_agreement": backend_diagnostics,
        "observation_contract": observation_config,
        "parameterization": parameterization,
        "software_qc_thresholds": thresholds,
        "process_switches": config["process_switches"],
        "ablation_path": str(config["ablation_path"]),
        "parameter_names": list(source["parameter_names"]),
        "sample_count": len(records),
        "recovery_status_counts": status_counts,
        "source_sample_status_counts": {
            status: sum(record["source_sample_status"] == status for record in records)
            for status in ("success", "qc_failed", "model_failed")
        },
        "detector_mask_source_counts": {
            source_name: sum(
                record.get("detector_mask_source") == source_name for record in records
            )
            for source_name in ("stored_per_pixel", "legacy_unavailable")
        },
        "aggregate_relative_absolute_error_all_optimized_samples": {
            "maximum": np.max(error_array, axis=0).tolist() if error_array.size else None,
            "median": np.median(error_array, axis=0).tolist() if error_array.size else None,
        },
        "records": records,
    }
    content_hash = hashlib.sha256(_canonical_json(payload)).hexdigest()
    payload["content_sha256"] = content_hash
    report_path = output_directory / f"{config['recovery_id']}.json"
    report_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    data_card_path = output_directory / "DATA_CARD.md"
    maxima = payload["aggregate_relative_absolute_error_all_optimized_samples"]["maximum"]
    mask_source_counts = payload["detector_mask_source_counts"]
    if batch_arrays.schema_version == "1.1.0":
        mask_description = (
            "Batch schema 1.1.0 supplies stored saturation, bad-pixel, and cosmic-ray "
            "masks."
        )
    else:
        mask_description = (
            "This legacy batch artifact has no stored detector masks; reconstruction was "
            "explicitly permitted by the recovery contract."
        )
    data_card_path.write_text(
        "# M7 Ar I M1 generic-instrument count recovery\n\n"
        "This artifact evaluates multi-start WLS recovery from the stochastic M6 detector "
        f"counts. {mask_description} The recovery "
        "uses a restricted analytic flat-response, constant-Gaussian-ILSF backend that is "
        "checked against the CPU reference before fitting. It is not experimental validation. "
        "Excitation temperature is not electron temperature.\n\n"
        f"- Evaluation protocol: `{evaluation_protocol}`\n"
        f"- Samples: {len(records)}\n"
        f"- Detector-mask sources: `{mask_source_counts}`\n"
        f"- Recovery statuses: `{status_counts}`\n"
        f"- Preserved source QC-failed samples: "
        f"{payload['source_sample_status_counts']['qc_failed']}\n"
        f"- Maximum relative errors [excitation temperature, column density, intrinsic sigma]: "
        f"`{maxima}`\n"
        f"- Canonical content SHA-256: `{content_hash}`\n\n"
        "The software-QC thresholds are explicit in the configuration and report. Every start, "
        "failed attempt, boundary flag, solution-separation diagnostic, and source status is "
        "preserved in the JSON report.\n",
        encoding="utf-8",
    )
    print(report_path)
    print(data_card_path)
    print(f"content sha256: {content_hash}")
    print(f"recovery status counts: {status_counts}")
    print(f"maximum relative errors: {maxima}")


if __name__ == "__main__":
    main()
