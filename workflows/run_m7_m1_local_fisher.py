"""Evaluate local Fisher diagnostics for the M1 stochastic count recovery."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from scipy.stats import spearmanr

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.identifiability import (
    finite_difference_jacobian,
    fisher_diagnostics,
    validate_fixed_rule_holdout,
)
from arspectwin.infer import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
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


def _validated_content_hash(payload: dict[str, Any]) -> str:
    copied = dict(payload)
    expected = str(copied.pop("content_sha256"))
    actual = hashlib.sha256(_canonical_json(copied)).hexdigest()
    if actual != expected:
        raise ValueError("source recovery report canonical content hash mismatch")
    return expected


def _safe_rate(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _generation_contract(config: dict[str, Any]) -> dict[str, object]:
    input_identity = config.get("input_identity")
    if not isinstance(input_identity, dict):
        raise ValueError("batch input_identity must be a mapping")
    stable_identity = {
        key: value
        for key, value in input_identity.items()
        if key not in {"software_git_commit", "software_base_git_commit"}
    }
    return {
        "sample_count": config.get("sample_count"),
        "design_method": config.get("design_method"),
        "forward_model_id": config.get("forward_model_id"),
        "parameters": config.get("parameters"),
        "input_identity": stable_identity,
        "qc_policy": config.get("qc_policy"),
    }


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        default="configs/identifiability/ar_i_m1_count_local_fisher_v0.1.0.yaml",
        help="Diagnostic configuration path, relative to the repository root unless absolute.",
    )
    parser.add_argument(
        "--output-directory",
        default="reports/m7_ar_i_m1_local_fisher_v0.1.0",
        help="Report directory, relative to the repository root unless absolute.",
    )
    return parser.parse_args()


def _repo_path(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def main() -> None:
    arguments = _arguments()
    root = Path(__file__).resolve().parents[1]
    config_path = _repo_path(root, str(arguments.config))
    config = _mapping(config_path)
    recovery_path = root / str(config["source_recovery_report"])
    arrays_path = root / str(config["source_dataset_arrays"])
    dataset_manifest_path = arrays_path.with_name(f"{arrays_path.stem}.manifest.json")
    atomic_path = root / str(config["atomic_snapshot"])
    selection_path = root / str(config["line_selection"])
    instrument_path = root / str(config["instrument"])
    output_directory = _repo_path(root, str(arguments.output_directory))
    output_directory.mkdir(parents=True, exist_ok=True)

    recovery = _mapping(recovery_path)
    recovery_content_hash = _validated_content_hash(recovery)
    atomic = load_atomic_snapshot(atomic_path)
    selection = load_line_selection(selection_path)
    transitions = match_line_selection(atomic.snapshot, selection)
    loaded_instrument = load_general_spectrometer_config(instrument_path)
    instrument = loaded_instrument.model
    expected_identity = {
        "atomic_snapshot_id": atomic.snapshot.snapshot_id,
        "atomic_snapshot_file_sha256": atomic.file_hash,
        "line_selection_id": selection.selection_id,
        "line_selection_file_sha256": file_sha256(selection_path),
        "instrument_model_id": instrument.model_id,
        "instrument_config_sha256": loaded_instrument.file_hash,
    }
    recovery_identity = recovery["input_identity"]
    for key, expected in expected_identity.items():
        if recovery_identity.get(key) != expected:
            raise ValueError(f"recovery identity mismatch for {key}")
    if file_sha256(arrays_path) != recovery_identity["source_dataset_arrays_file_sha256"]:
        raise ValueError("source count-array file hash mismatch")

    batch_arrays = load_batch_artifact_arrays(dataset_manifest_path, arrays_path)
    outputs = batch_arrays.outputs
    recovery_records = recovery["records"]
    if not isinstance(recovery_records, list) or outputs.shape[0] != len(recovery_records):
        raise ValueError("recovery records and count rows do not align")
    centers_m = np.array(
        [transition.wavelength_nm * 1e-9 for transition in transitions],
        dtype=np.float64,
    )
    operator = GaussianLineInstrumentOperator.from_model(instrument, centers_m)
    observation_contract = recovery["observation_contract"]
    window_half_width_m = float(observation_contract["line_window_half_width_m"])
    saturation_margin = float(observation_contract["saturation_margin_counts"])
    line_window_mask = np.any(
        np.abs(instrument.pixel_centers_m[:, np.newaxis] - centers_m[np.newaxis, :])
        <= window_half_width_m,
        axis=1,
    )
    finite_difference_config = config["finite_difference"]
    decision_rule = config["decision_rule"]
    evaluation = config["retrospective_evaluation"]
    if not all(
        isinstance(section, dict)
        for section in (finite_difference_config, decision_rule, evaluation)
    ):
        raise ValueError("invalid Fisher configuration section")
    holdout_result: dict[str, object] | None = None
    holdout = config.get("fixed_rule_holdout")
    if holdout is not None:
        if not isinstance(holdout, dict):
            raise ValueError("fixed_rule_holdout must be a mapping")
        development_config_path = _repo_path(root, str(holdout["development_config"]))
        development_manifest_path = _repo_path(
            root, str(holdout["development_dataset_manifest"])
        )
        validation_manifest_path = _repo_path(
            root, str(holdout["validation_dataset_manifest"])
        )
        development_batch_config_path = _repo_path(
            root, str(holdout["development_dataset_config"])
        )
        validation_batch_config_path = _repo_path(
            root, str(holdout["validation_dataset_config"])
        )
        expected_config_hash = str(holdout["development_config_file_sha256"])
        if file_sha256(development_config_path) != expected_config_hash:
            raise ValueError("development Fisher configuration hash mismatch")
        development_config = _mapping(development_config_path)
        development_manifest = _mapping(development_manifest_path)
        validation_manifest = _mapping(validation_manifest_path)
        development_batch_config = _mapping(development_batch_config_path)
        validation_batch_config = _mapping(validation_batch_config_path)
        checked = validate_fixed_rule_holdout(
            development_manifest=development_manifest,
            validation_manifest=validation_manifest,
            development_decision_rule=development_config["decision_rule"],
            validation_decision_rule=decision_rule,
            development_generation_contract=_generation_contract(
                development_batch_config
            ),
            validation_generation_contract=_generation_contract(validation_batch_config),
        )
        if evaluation != development_config["retrospective_evaluation"]:
            raise ValueError("validation truth-evaluation rule must remain frozen")
        holdout_result = {
            "development_dataset_id": checked.development_dataset_id,
            "validation_dataset_id": checked.validation_dataset_id,
            "design_seed_changed": checked.design_seed_changed,
            "random_seed_changed": checked.random_seed_changed,
            "decision_rule_unchanged": checked.decision_rule_unchanged,
            "truth_evaluation_rule_unchanged": True,
            "development_config_file_sha256": expected_config_hash,
            "development_dataset_manifest_file_sha256": file_sha256(
                development_manifest_path
            ),
            "validation_dataset_manifest_file_sha256": file_sha256(
                validation_manifest_path
            ),
            "development_dataset_config_file_sha256": file_sha256(
                development_batch_config_path
            ),
            "validation_dataset_config_file_sha256": file_sha256(
                validation_batch_config_path
            ),
        }
    relative_step = float(finite_difference_config["relative_step_in_log_parameter_space"])
    rank_threshold = float(finite_difference_config["svd_relative_rank_threshold"])
    required_rank = int(decision_rule["required_numerical_rank"])
    maximum_sigma_ln_temperature = float(
        decision_rule["maximum_predicted_standard_deviation_ln_excitation_temperature"]
    )
    maximum_actual_temperature_error = float(
        evaluation["maximum_acceptable_relative_excitation_temperature_error"]
    )

    records: list[dict[str, Any]] = []
    predicted_sigmas: list[float] = []
    actual_errors: list[float] = []
    classifications: list[tuple[bool, bool]] = []
    for sample_index, recovery_record in enumerate(recovery_records):
        diagnostic_record: dict[str, Any] = {
            "sample_index": sample_index,
            "sample_id": str(recovery_record["sample_id"]),
            "source_recovery_status": str(recovery_record["recovery_status"]),
        }
        recovered = recovery_record["recovered_physical_parameters"]
        errors = recovery_record["relative_absolute_errors"]
        if recovered is None or errors is None:
            diagnostic_record.update(
                {
                    "diagnostic_status": "source_recovery_unavailable",
                    "predicted_reliable_excitation_temperature": False,
                }
            )
            records.append(diagnostic_record)
            continue
        try:
            counts = outputs[sample_index]
            sample_masks = batch_sample_detector_masks(batch_arrays, sample_index)
            fit_mask = detector_count_fit_mask(
                counts,
                instrument,
                saturated_mask=sample_masks.saturated_mask,
                bad_pixel_mask=sample_masks.bad_pixel_mask,
                cosmic_ray_mask=sample_masks.cosmic_ray_mask,
                saturation_margin_counts=saturation_margin,
            ) & line_window_mask
            standard_deviation = detector_count_standard_deviation_counts(counts, instrument)
            forward = make_m1_log_expected_count_forward(
                atomic.snapshot,
                transitions,
                operator,
                fit_mask=fit_mask,
            )
            log_parameters = np.log(np.asarray(recovered, dtype=np.float64))
            jacobian = finite_difference_jacobian(
                forward,
                log_parameters,
                relative_steps=relative_step,
            )
            weighted_jacobian = jacobian / standard_deviation[fit_mask, np.newaxis]
            fisher = fisher_diagnostics(
                weighted_jacobian,
                relative_threshold=rank_threshold,
            )
            parameter_sigma = fisher.parameter_standard_deviations
            full_rank = fisher.numerical_rank == required_rank and parameter_sigma is not None
            sigma_ln_temperature = (
                None if parameter_sigma is None else float(parameter_sigma[0])
            )
            best_on_boundary = bool(
                recovery_record["diagnostics"]["best_solution_on_boundary"]
            )
            predicted_reliable = bool(
                full_rank
                and sigma_ln_temperature is not None
                and sigma_ln_temperature <= maximum_sigma_ln_temperature
                and not (
                    bool(decision_rule["reject_best_solution_on_boundary"])
                    and best_on_boundary
                )
            )
            actual_temperature_error = float(errors[0])
            actual_acceptable = actual_temperature_error <= maximum_actual_temperature_error
            if sigma_ln_temperature is not None:
                predicted_sigmas.append(sigma_ln_temperature)
                actual_errors.append(actual_temperature_error)
                classifications.append((predicted_reliable, actual_acceptable))
            diagnostic_record.update(
                {
                    "diagnostic_status": "success",
                    "detector_mask_source": sample_masks.source,
                    "fit_pixel_count": int(np.count_nonzero(fit_mask)),
                    "peak_line_window_counts": float(
                        recovery_record["maximum_line_window_counts"]
                    ),
                    "numerical_rank": fisher.numerical_rank,
                    "condition_number": fisher.condition_number,
                    "singular_values": fisher.singular_values.tolist(),
                    "predicted_log_parameter_standard_deviations": None
                    if parameter_sigma is None
                    else parameter_sigma.tolist(),
                    "log_parameter_correlation_matrix": None
                    if fisher.correlation_matrix is None
                    else fisher.correlation_matrix.tolist(),
                    "best_solution_on_boundary": best_on_boundary,
                    "predicted_reliable_excitation_temperature": predicted_reliable,
                    "actual_relative_excitation_temperature_error": (
                        actual_temperature_error
                    ),
                    "actual_acceptable_excitation_temperature": actual_acceptable,
                }
            )
        except Exception as error:  # noqa: BLE001 - diagnostic failure is retained.
            diagnostic_record.update(
                {
                    "diagnostic_status": "model_failed",
                    "predicted_reliable_excitation_temperature": False,
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                }
            )
        records.append(diagnostic_record)

    true_positive = sum(predicted and actual for predicted, actual in classifications)
    false_positive = sum(predicted and not actual for predicted, actual in classifications)
    true_negative = sum(not predicted and not actual for predicted, actual in classifications)
    false_negative = sum(not predicted and actual for predicted, actual in classifications)
    correlation = spearmanr(predicted_sigmas, actual_errors)
    status_counts = {
        status: sum(record["diagnostic_status"] == status for record in records)
        for status in ("success", "source_recovery_unavailable", "model_failed")
    }
    payload: dict[str, Any] = {
        "schema_version": str(config["schema_version"]),
        "diagnostic_id": str(config["diagnostic_id"]),
        "purpose": str(config["purpose"]),
        "validation_status": str(config["validation_status"]),
        "scope_statement": str(
            config.get(
                "scope_statement",
                "Retrospective evaluation on the same synthetic dataset used for recovery. "
                "Threshold performance is not out-of-sample validation.",
            )
        ),
        "temperature_semantics": (
            "excitation_temperature_eV is an effective excitation temperature, not "
            "electron temperature"
        ),
        "input_identity": {
            "config_file_sha256": file_sha256(config_path),
            "source_recovery_content_sha256": recovery_content_hash,
            "source_recovery_file_sha256": file_sha256(recovery_path),
            "source_dataset_arrays_file_sha256": file_sha256(arrays_path),
            "source_dataset_manifest_file_sha256": file_sha256(dataset_manifest_path),
            "source_batch_schema_version": batch_arrays.schema_version,
            **expected_identity,
        },
        "detector_mask_policy": (
            "stored per-pixel masks required for batch schema 1.1.0; explicit legacy "
            "reconstruction allowed only for schema 1.0.0"
        ),
        "finite_difference": finite_difference_config,
        "decision_rule": decision_rule,
        "retrospective_evaluation": evaluation,
        "fixed_rule_holdout_validation": holdout_result,
        "process_switches": config["process_switches"],
        "ablation_path": str(config["ablation_path"]),
        "sample_count": len(records),
        "diagnostic_status_counts": status_counts,
        "decision_confusion_counts": {
            "predicted_reliable_and_actual_acceptable": true_positive,
            "predicted_reliable_but_actual_unacceptable": false_positive,
            "predicted_unreliable_and_actual_unacceptable": true_negative,
            "predicted_unreliable_but_actual_acceptable": false_negative,
        },
        "decision_metrics": {
            "precision_for_actual_acceptable": _safe_rate(
                true_positive, true_positive + false_positive
            ),
            "recall_for_actual_acceptable": _safe_rate(
                true_positive, true_positive + false_negative
            ),
            "specificity_for_actual_unacceptable": _safe_rate(
                true_negative, true_negative + false_positive
            ),
            "negative_predictive_value_for_actual_unacceptable": _safe_rate(
                true_negative, true_negative + false_negative
            ),
        },
        "spearman_predicted_sigma_vs_actual_error": {
            "correlation": float(correlation.statistic),
            "p_value_descriptive_only": float(correlation.pvalue),
        },
        "predicted_sigma_ln_excitation_temperature_summary": {
            "median": float(np.median(predicted_sigmas)),
            "p90": float(np.quantile(predicted_sigmas, 0.9)),
            "maximum": float(np.max(predicted_sigmas)),
        },
        "records": records,
    }
    content_hash = hashlib.sha256(_canonical_json(payload)).hexdigest()
    payload["content_sha256"] = content_hash
    report_path = output_directory / f"{config['diagnostic_id']}.json"
    report_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    data_card_path = output_directory / "DATA_CARD.md"
    data_card_path.write_text(
        "# M7 local Fisher reliability diagnostic\n\n"
        f"{payload['scope_statement']} It is not experimental validation. Excitation "
        "temperature is not electron temperature.\n\n"
        f"- Fixed-rule holdout validation: `{holdout_result}`\n"
        f"- Diagnostic statuses: `{status_counts}`\n"
        f"- Confusion counts: `{payload['decision_confusion_counts']}`\n"
        f"- Decision metrics: `{payload['decision_metrics']}`\n"
        f"- Spearman association: "
        f"`{payload['spearman_predicted_sigma_vs_actual_error']}`\n"
        f"- Predicted sigma summary: "
        f"`{payload['predicted_sigma_ln_excitation_temperature_summary']}`\n"
        f"- Canonical content SHA-256: `{content_hash}`\n",
        encoding="utf-8",
    )
    print(report_path)
    print(data_card_path)
    print(f"content sha256: {content_hash}")
    print(f"diagnostic status counts: {status_counts}")
    print(f"confusion counts: {payload['decision_confusion_counts']}")
    print(f"decision metrics: {payload['decision_metrics']}")
    print(f"Spearman: {payload['spearman_predicted_sigma_vs_actual_error']}")


if __name__ == "__main__":
    main()
