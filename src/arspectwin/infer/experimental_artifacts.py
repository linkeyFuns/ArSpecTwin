"""Non-overwriting, integrity-checked artifacts for experimental forward trial ledgers."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from arspectwin import __version__
from arspectwin.atomic import file_sha256
from arspectwin.infer.experimental_m2 import ExperimentalM2ForwardEvaluation
from arspectwin.infer.experimental_trials import (
    ExperimentalForwardTrialRecord,
    ExperimentalForwardTrialSummary,
)
from arspectwin.schemas import SourceRecord

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class WrittenExperimentalForwardTrialArtifact:
    output_directory: Path
    trials_path: Path
    manifest_path: Path
    trials_file_hash: str


@dataclass(frozen=True)
class ValidatedExperimentalForwardTrialArtifact:
    model_kind: str
    measurement_id: str
    total_trials: int
    raw_compared_trials: int
    blocked_trials: int
    evaluator_exception_trials: int
    weighted_likelihood_trials: int
    trials_file_hash: str
    manifest_file_hash: str


def _encode_log_parameters(values: FloatArray | None) -> dict[str, object] | None:
    """Preserve NaN/inf and arbitrary failed shapes without nonstandard JSON numbers."""

    if values is None:
        return None
    tokens: list[str] = []
    for value in values.flat:
        number = float(value)
        if math.isnan(number):
            tokens.append("nan")
        elif math.isinf(number):
            tokens.append("inf" if number > 0.0 else "-inf")
        else:
            tokens.append(repr(number))
    return {"shape": list(values.shape), "values": tokens}


def _serialize_trial(trial: ExperimentalForwardTrialRecord) -> dict[str, object]:
    evaluation = trial.evaluation
    comparison = None if evaluation is None else evaluation.comparison
    prediction = None if evaluation is None else evaluation.prediction
    physical = None if evaluation is None else evaluation.physical_parameters
    kinetics = (
        evaluation.kinetics
        if isinstance(evaluation, ExperimentalM2ForwardEvaluation) else None
    )
    intrinsic = None if evaluation is None else getattr(evaluation, "intrinsic_spectrum", None)
    comparison_payload: dict[str, object] | None = None
    if comparison is not None:
        comparison_payload = {
            "status": comparison.status,
            "reason_code": comparison.reason_code,
            "error_message": comparison.error_message,
            "prediction_shape": list(comparison.prediction_shape),
            "predicted_counts": (
                None if comparison.predicted_counts is None
                else comparison.predicted_counts.tolist()
            ),
            "residual_counts": (
                None if comparison.residual_counts is None
                else comparison.residual_counts.tolist()
            ),
            "selected_residual_counts": (
                None if comparison.selected_residual_counts is None
                else comparison.selected_residual_counts.tolist()
            ),
            "weighted_likelihood_status": comparison.weighted_likelihood_status,
            "weighted_block_reasons": list(comparison.weighted_block_reasons),
            "weighted_reason_code": comparison.weighted_reason_code,
            "weighted_error_message": comparison.weighted_error_message,
            "gaussian_negative_log_likelihood": (
                comparison.gaussian_negative_log_likelihood
            ),
        }
    kinetics_payload: dict[str, object] | None = None
    if kinetics is not None:
        kinetics_payload = {
            "topology_id": kinetics.topology_id,
            "rate_snapshot_id": kinetics.rate_snapshot_id,
            "effective_relaxation_snapshot_id": kinetics.effective_relaxation_snapshot_id,
            "population_by_state_m3": kinetics.population_by_state,
            "active_process_ids": list(kinetics.active_process_ids),
            "disabled_process_ids": list(kinetics.disabled_process_ids),
            "relative_residual": kinetics.solution.relative_residual,
        }
    intrinsic_payload: dict[str, object] | None = None
    if intrinsic is not None:
        intrinsic_payload = {
            "transition_ids": list(intrinsic.transition_ids),
            "integrated_line_radiance_W_m2_sr": (
                intrinsic.integrated_line_radiance_W_m2_sr.tolist()
            ),
        }
    return {
        "trial_index": trial.trial_index,
        "status": trial.status,
        "reason_code": trial.reason_code,
        "error_message": trial.error_message,
        "input_log_parameters": _encode_log_parameters(trial.log_parameters),
        "physical_parameters": None if physical is None else dict(physical),
        "prediction": (
            None if prediction is None else {
                "prediction_id": prediction.prediction_id,
                "source_model_kind": prediction.source_model_kind,
                "source_wavelength_grid_sha256": prediction.source_wavelength_grid_sha256,
                "source_spectral_density_sha256": prediction.source_spectral_density_sha256,
                "sample_saturated_pixel_count": int(
                    np.count_nonzero(prediction.sample_saturated_mask)
                ),
                "dark_saturated_pixel_count": int(
                    np.count_nonzero(prediction.dark_saturated_mask)
                ),
            }
        ),
        "comparison": comparison_payload,
        "weighted_likelihood_status": trial.weighted_likelihood_status,
        "kinetics": kinetics_payload,
        "intrinsic_lines": intrinsic_payload,
    }


def write_experimental_forward_trial_artifact(
    summary: ExperimentalForwardTrialSummary,
    output_directory: str | Path,
) -> WrittenExperimentalForwardTrialArtifact:
    """Persist all trials, including malformed parameters and failed evaluations."""

    records = [_serialize_trial(trial) for trial in summary.trials]
    payload = {
        "schema_version": "1.0.0",
        "status": "forward_trials_only",
        "software_version": __version__,
        "context_id": summary.context_id,
        "measurement_id": summary.measurement_id,
        "model_kind": summary.model_kind,
        "log_parameter_names": list(summary.log_parameter_names),
        "physical_input_review_status": summary.physical_input_review_status,
        "model_input_identity": dict(summary.model_input_identity),
        "atomic_source_records": [
            record.model_dump(mode="json") for record in summary.atomic_source_records
        ],
        "likelihood_input_identity": dict(summary.likelihood_input_identity),
        "rate_source_provenance": (
            None if summary.rate_source_provenance is None
            else dict(summary.rate_source_provenance)
        ),
        "effective_relaxation_source_provenance": (
            None if summary.effective_relaxation_source_provenance is None
            else dict(summary.effective_relaxation_source_provenance)
        ),
        "total_trials": summary.total_trials,
        "raw_compared_trials": summary.raw_compared_trials,
        "blocked_trials": summary.blocked_trials,
        "evaluator_exception_trials": summary.evaluator_exception_trials,
        "weighted_likelihood_trials": summary.weighted_likelihood_trials,
        "weighted_likelihood_blocked_trials": summary.weighted_likelihood_blocked_trials,
        "reason_counts": dict(summary.reason_counts),
        "trials": records,
    }
    content = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite existing trial artifact: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    trials_path = directory / "forward-trials.json"
    manifest_path = directory / "forward-trials.manifest.json"
    trials_path.write_text(content, encoding="utf-8", newline="\n")
    content_hash = file_sha256(trials_path)
    manifest = {
        "schema_version": "1.0.0",
        "status": "forward_trials_only",
        "context_id": summary.context_id,
        "measurement_id": summary.measurement_id,
        "model_kind": summary.model_kind,
        "total_trials": summary.total_trials,
        "trials_file_sha256": content_hash,
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenExperimentalForwardTrialArtifact(
        output_directory=directory,
        trials_path=trials_path,
        manifest_path=manifest_path,
        trials_file_hash=content_hash,
    )


def _require_numeric_list(value: Any, name: str) -> int:
    if not isinstance(value, list) or any(
        not isinstance(element, int | float) or isinstance(element, bool)
        or not math.isfinite(float(element)) for element in value
    ):
        raise ValueError(f"invalid experimental trial {name}")
    return len(value)


def _validate_log_parameters(value: Any) -> None:
    if value is None:
        return
    if not isinstance(value, dict):
        raise ValueError("invalid experimental trial log-parameter record")
    shape = value.get("shape")
    tokens = value.get("values")
    if not isinstance(shape, list) or any(
        not isinstance(size, int) or isinstance(size, bool) or size < 0 for size in shape
    ) or not isinstance(tokens, list) or any(not isinstance(token, str) for token in tokens):
        raise ValueError("invalid experimental trial log-parameter shape or tokens")
    if math.prod(shape) != len(tokens):
        raise ValueError("experimental trial log-parameter shape does not match values")
    try:
        for token in tokens:
            float(token)
    except ValueError as error:
        raise ValueError("invalid experimental trial log-parameter token") from error


def validate_experimental_forward_trial_artifact(
    output_directory: str | Path,
) -> ValidatedExperimentalForwardTrialArtifact:
    """Check content identity and complete trial/status alignment, not scientific validity."""

    directory = Path(output_directory).resolve()
    trials_path = directory / "forward-trials.json"
    manifest_path = directory / "forward-trials.manifest.json"
    with manifest_path.open("r", encoding="utf-8") as stream:
        manifest: Any = json.load(stream)
    if not isinstance(manifest, dict) or manifest.get("schema_version") != "1.0.0":
        raise ValueError("unsupported experimental trial manifest")
    if file_sha256(trials_path) != manifest.get("trials_file_sha256"):
        raise ValueError("experimental trial content hash does not match manifest")
    with trials_path.open("r", encoding="utf-8") as stream:
        payload: Any = json.load(stream)
    if not isinstance(payload, dict) or payload.get("schema_version") != "1.0.0":
        raise ValueError("unsupported experimental trial content")
    if payload.get("status") != manifest.get("status") or payload.get("status") != (
        "forward_trials_only"
    ):
        raise ValueError("experimental trial status cannot imply scientific approval")
    for field in ("context_id", "measurement_id", "model_kind", "total_trials"):
        if payload.get(field) != manifest.get(field):
            raise ValueError(f"experimental trial manifest identity mismatch: {field}")
    model_kind = payload.get("model_kind")
    if model_kind not in ("M1", "M2"):
        raise ValueError("experimental trial model kind must be M1 or M2")
    parameter_names = payload.get("log_parameter_names")
    if not isinstance(parameter_names, list) or len(parameter_names) != (
        3 if model_kind == "M1" else 5
    ) or any(not isinstance(name, str) or not name for name in parameter_names):
        raise ValueError("experimental trial artifact lacks ordered parameter names")
    model_identity = payload.get("model_input_identity")
    if not isinstance(model_identity, dict) or not model_identity or any(
        not isinstance(key, str) or not isinstance(value, str)
        for key, value in model_identity.items()
    ):
        raise ValueError("experimental trial artifact lacks model-input identities")
    atomic_sources = payload.get("atomic_source_records")
    if not isinstance(atomic_sources, list) or not atomic_sources:
        raise ValueError("experimental trial artifact lacks atomic source provenance")
    for source in atomic_sources:
        SourceRecord.model_validate(source)
    likelihood_identity = payload.get("likelihood_input_identity")
    if not isinstance(likelihood_identity, dict) or not likelihood_identity:
        raise ValueError("experimental trial artifact lacks observation/calibration identities")
    if model_kind == "M2" and not isinstance(payload.get("rate_source_provenance"), dict):
        raise ValueError("experimental M2 trial artifact lacks rate-source provenance")
    trial_rows = payload.get("trials")
    total = payload.get("total_trials")
    if not isinstance(trial_rows, list) or not isinstance(total, int) or total < 0:
        raise ValueError("experimental trial content needs a finite trial list")
    if len(trial_rows) != total:
        raise ValueError("experimental trial content silently omits attempts")
    counts = {"evaluated": 0, "blocked": 0, "evaluator_exception": 0}
    weighted_evaluated = 0
    weighted_blocked = 0
    reason_counts: dict[str, int] = {}
    pixel_count: int | None = None
    for index, row in enumerate(trial_rows):
        if not isinstance(row, dict) or row.get("trial_index") != index:
            raise ValueError("experimental trial indices must be contiguous")
        status = row.get("status")
        if status not in counts:
            raise ValueError("experimental trial has unknown failure status")
        counts[status] += 1
        reason = row.get("reason_code")
        error_message = row.get("error_message")
        if status == "evaluated":
            if reason is not None or error_message is not None:
                raise ValueError("evaluated experimental trial has a failure reason")
        elif not isinstance(reason, str) or not reason or not isinstance(
            error_message, str
        ) or not error_message:
            raise ValueError("failed experimental trial lacks an explicit reason")
        else:
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
        if status == "evaluator_exception" and (
            reason != "evaluator_exception" or row.get("comparison") is not None
            or row.get("prediction") is not None
        ):
            raise ValueError("experimental evaluator exception cannot contain a prediction")
        _validate_log_parameters(row.get("input_log_parameters"))
        comparison = row.get("comparison")
        weighted_status = row.get("weighted_likelihood_status")
        if weighted_status not in (None, "evaluated", "blocked"):
            raise ValueError("experimental trial has invalid weighted-likelihood status")
        if status == "evaluated" and weighted_status is None:
            raise ValueError("completed raw comparison must report weighted-likelihood status")
        if weighted_status == "evaluated":
            if status != "evaluated":
                raise ValueError("weighted likelihood cannot be evaluated on a failed trial")
            weighted_evaluated += 1
        if weighted_status == "blocked":
            weighted_blocked += 1
        if comparison is None:
            if status == "evaluated" or weighted_status is not None:
                raise ValueError("compared experimental trial lacks pixel comparison")
        elif not isinstance(comparison, dict) or comparison.get(
            "weighted_likelihood_status"
        ) != weighted_status:
            raise ValueError("experimental trial comparison likelihood status differs")
        elif comparison.get("status") == "compared":
            if status != "evaluated":
                raise ValueError("blocked trial cannot claim a completed raw comparison")
            n = _require_numeric_list(comparison.get("predicted_counts"), "predicted counts")
            if n == 0 or comparison.get("prediction_shape") != [n]:
                raise ValueError("experimental trial pixel prediction shape is invalid")
            if _require_numeric_list(comparison.get("residual_counts"), "residual counts") != n:
                raise ValueError("experimental trial residual pixel count differs")
            _require_numeric_list(
                comparison.get("selected_residual_counts"), "selected residual counts"
            )
            if pixel_count is None:
                pixel_count = n
            elif pixel_count != n:
                raise ValueError("experimental trial pixel alignment changed between attempts")
        elif comparison.get("status") != "blocked" or status == "evaluated":
            raise ValueError("experimental trial has invalid raw comparison status")
    expected_fields = (
        ("raw_compared_trials", counts["evaluated"]),
        ("blocked_trials", counts["blocked"]),
        ("evaluator_exception_trials", counts["evaluator_exception"]),
        ("weighted_likelihood_trials", weighted_evaluated),
        ("weighted_likelihood_blocked_trials", weighted_blocked),
        ("reason_counts", reason_counts),
    )
    if any(payload.get(field) != expected for field, expected in expected_fields):
        raise ValueError("experimental trial summary counts do not match preserved rows")
    measurement_id = payload.get("measurement_id")
    if not isinstance(measurement_id, str) or not measurement_id:
        raise ValueError("experimental trial artifact lacks measurement identity")
    return ValidatedExperimentalForwardTrialArtifact(
        model_kind=model_kind,
        measurement_id=measurement_id,
        total_trials=total,
        raw_compared_trials=counts["evaluated"],
        blocked_trials=counts["blocked"],
        evaluator_exception_trials=counts["evaluator_exception"],
        weighted_likelihood_trials=weighted_evaluated,
        trials_file_hash=file_sha256(trials_path),
        manifest_file_hash=file_sha256(manifest_path),
    )
