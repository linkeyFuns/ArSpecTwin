"""Synthetic coupled-CR parameter inversion on the existing unified inference stack.

Reuses ``infer.unified_problem``, bounded multi-start optimization,
``identifiability.scene_identifiability``, ``mismatch_diagnostics`` and
``infer.uncertainty``. All observations must be synthetic; reports explicitly
mark same-model synthetic cycles (inverse-crime caution) versus independent
condition tests, and never claim experimental diagnostic validation.
"""

from __future__ import annotations

import contextlib
import json
from dataclasses import asdict, dataclass, is_dataclass
from math import isfinite
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic.io import file_sha256
from arspectwin.identifiability.scene_identifiability import (
    LocalIdentifiabilityReport,
    analyze_local_identifiability,
)
from arspectwin.infer.mismatch_diagnostics import (
    DiagnosticReliabilityAssessment,
    assess_diagnostic_reliability,
)
from arspectwin.infer.uncertainty import UncertaintyBudgetReport, build_uncertainty_budget
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    InferenceProblem,
    InferenceResult,
    ParameterSpec,
    solve_inference_problem,
)
from arspectwin.simulate.coupled_cr_experiment import (
    CoupledCRExperimentSpec,
    bind_coupled_cr_inference_problem,
)
from arspectwin.simulate.coupled_cr_forward import _array_sha256

FloatArray = NDArray[np.float64]

_SCHEMA_VERSION = "1.1.0"
_LEGACY_SCHEMAS = frozenset({"1.0.0"})
_ARRAYS_NAME = "coupled-cr-inversion.npz"
_MANIFEST_NAME = "coupled-cr-inversion.manifest.json"
_VALIDATION_SCOPE = Literal["same_model_synthetic_cycle", "independent_condition_test"]
_INVERSE_CRIME_NOTICE = {
    "same_model_synthetic_cycle": (
        "The same forward model generated and fitted this synthetic observation; successful "
        "recovery is a synthetic software closed-loop test only (possible inverse crime), "
        "not independent validation or real-plasma diagnostic evidence."
    ),
    "independent_condition_test": (
        "The observation provenance records a separately configured synthetic condition, "
        "but all evidence remains synthetic E3 and is not E4-E6 experimental validation."
    ),
}


@dataclass(frozen=True)
class CoupledCRInversionReport:
    problem: InferenceProblem
    observation: DiagnosticObservation
    result: InferenceResult
    identifiability: LocalIdentifiabilityReport
    reliability: DiagnosticReliabilityAssessment
    uncertainty_budget: UncertaintyBudgetReport
    confidence_intervals_1sigma_physical: dict[str, tuple[float, float]] | None
    validation_scope: _VALIDATION_SCOPE
    accepted: bool
    inverse_crime_notice: str
    synthetic_test_only: Literal[True] = True
    evidence_level: Literal["E3"] = "E3"
    scientific_validation: Literal["not_validated"] = "not_validated"


@dataclass(frozen=True)
class WrittenCoupledCRInversionArtifact:
    output_directory: Path
    arrays_path: Path
    manifest_path: Path
    arrays_file_sha256: str
    manifest_file_sha256: str


@dataclass(frozen=True)
class ValidatedCoupledCRInversionArtifact:
    path: Path
    manifest_file_sha256: str
    arrays_file_sha256: str
    problem_id: str
    accepted: bool
    validation_scope: str
    evidence_level: Literal["E3"]
    synthetic_test_only: Literal[True]
    rejection_reasons: tuple[str, ...] = ()
    is_data_locally_full_rank: bool | None = None
    data_effective_rank: int | None = None
    condition_number_finite: bool | None = None


def _json_float(value: float) -> float | str:
    if isfinite(value):
        return float(value)
    if value > 0.0:
        return "inf"
    if value < 0.0:
        return "-inf"
    return "nan"


def _reject_json_constant(token: str) -> Any:
    raise ValueError(f"non-standard JSON constant is not allowed: {token}")


def _strict_json_loads(text: str) -> Any:
    return json.loads(text, parse_constant=_reject_json_constant)


def _json_value(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        if value.ndim == 0:
            return _json_value(value.item())
        return [_json_value(item) for item in value.tolist()]
    if isinstance(value, np.generic):
        return _json_value(value.item())
    if isinstance(value, bool) or value is None or isinstance(value, (int, str)):
        return value
    if isinstance(value, float):
        return _json_float(value)
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if hasattr(value, "model_dump"):
        return _json_value(value.model_dump(mode="json"))
    if is_dataclass(value) and not isinstance(value, type):
        return _json_value(asdict(value))
    return value


def solve_coupled_cr_inversion(
    spec: CoupledCRExperimentSpec,
    *,
    problem_id: str,
    parameter_specs: tuple[ParameterSpec, ...],
    observation: DiagnosticObservation,
    additional_starts_physical: tuple[tuple[float, ...], ...] = (),
    max_evaluations: int = 400,
    relative_solution_tolerance: float = 1e-4,
    random_seed: int | None = None,
    validation_scope: _VALIDATION_SCOPE = "same_model_synthetic_cycle",
    relative_steps: float = 1e-4,
    relative_threshold: float = 1e-8,
) -> CoupledCRInversionReport:
    """Solve a bounded synthetic coupled-CR inversion and retain all diagnostics."""

    if observation.data_origin != "synthetic_simulation":
        raise ValueError("coupled-CR inversion entry is restricted to synthetic observations")
    if observation.evidence_level in ("E4", "E5", "E6"):
        raise ValueError("synthetic inversion cannot claim experimental evidence E4-E6")
    if validation_scope not in _INVERSE_CRIME_NOTICE:
        raise ValueError("validation_scope must be same_model_synthetic_cycle or independent")
    free = tuple(item for item in parameter_specs if item.role == "free")
    if not free:
        raise ValueError("at least one free parameter is required")
    bound: BoundInferenceProblem = bind_coupled_cr_inference_problem(
        spec,
        observation,
        problem_id=problem_id,
        parameter_specs=parameter_specs,
        additional_starts_physical=additional_starts_physical,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=relative_solution_tolerance,
        random_seed=random_seed,
    )
    result = solve_inference_problem(bound)
    if result.status == "converged" and result.estimated_physical is not None:
        evaluation = {
            item.name: float(result.estimated_physical[item.name]) for item in free
        }
    else:
        evaluation = {item.name: float(item.value) for item in free}
    identifiability = analyze_local_identifiability(
        bound,
        evaluation_physical=evaluation,
        relative_steps=relative_steps,
        relative_threshold=relative_threshold,
    )
    reliability = assess_diagnostic_reliability(
        result, is_locally_full_rank=identifiability.is_locally_full_rank
    )
    uncertainty_budget = build_uncertainty_budget(
        bound, evaluation_physical=evaluation, identifiability=identifiability
    )
    intervals: dict[str, tuple[float, float]] | None = None
    accepted = (
        result.status == "converged"
        and reliability.verdict == "reliable_under_model_assumptions"
        and identifiability.is_locally_full_rank
        and result.estimated_physical is not None
    )
    standard = identifiability.data_local_std_physical_delta
    if accepted and standard is not None and result.estimated_physical is not None:
        intervals = {
            name: (
                float(result.estimated_physical[name] - standard[name]),
                float(result.estimated_physical[name] + standard[name]),
            )
            for name in standard
        }
    return CoupledCRInversionReport(
        problem=bound.problem,
        observation=observation,
        result=result,
        identifiability=identifiability,
        reliability=reliability,
        uncertainty_budget=uncertainty_budget,
        confidence_intervals_1sigma_physical=intervals,
        validation_scope=validation_scope,
        accepted=bool(accepted),
        inverse_crime_notice=_INVERSE_CRIME_NOTICE[validation_scope],
    )


def write_coupled_cr_inversion_artifact(
    report: CoupledCRInversionReport, output_directory: str | Path,
) -> WrittenCoupledCRInversionArtifact:
    """Write observation/problem/result/evidence archive with checksummed arrays."""

    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite existing inversion artifact: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    arrays_path = directory / _ARRAYS_NAME
    manifest_path = directory / _MANIFEST_NAME
    result = report.result
    obs = report.observation
    arrays: dict[str, Any] = {
        "coordinate_m": np.asarray(obs.coordinate_m, dtype=np.float64),
        "values": np.asarray(obs.values, dtype=np.float64),
        "valid_mask": np.asarray(obs.valid_mask, dtype=np.bool_),
        "variance": (
            np.asarray(obs.variance, dtype=np.float64)
            if obs.variance is not None else np.zeros(0, dtype=np.float64)
        ),
        "residuals_valid": (
            np.asarray(result.residuals_valid, dtype=np.float64)
            if result.residuals_valid is not None else np.zeros(0, dtype=np.float64)
        ),
        "whitened_residuals": (
            np.asarray(result.whitened_residuals, dtype=np.float64)
            if result.whitened_residuals is not None else np.zeros(0, dtype=np.float64)
        ),
        "predicted_valid": (
            np.asarray(result.predicted_valid, dtype=np.float64)
            if result.predicted_valid is not None else np.zeros(0, dtype=np.float64)
        ),
    }
    try:
        np.savez_compressed(arrays_path, **arrays)
        arrays_hash = file_sha256(arrays_path)
        payload = {
            "schema_version": _SCHEMA_VERSION,
            "status": "synthetic_recovery_only",
            "synthetic_test_only": True,
            "scientific_validation": "not_validated",
            "production_model_release": "not_released",
            "evidence_level": "E3",
            "claim_scope": "synthetic_recovery_only",
            "validation_scope": report.validation_scope,
            "inverse_crime_notice": report.inverse_crime_notice,
            "accepted": report.accepted,
            "problem": report.problem.model_dump(mode="json"),
            "experiment_identity_sha256": report.problem.forward_model.source_hashes.get(
                "experiment_identity"
            ),
            "observation": {
                "observation_id": obs.observation_id,
                "observation_kind": obs.observation_kind,
                "wavelength_medium": obs.wavelength_medium.value,
                "data_semantics": obs.data_semantics,
                "data_origin": obs.data_origin,
                "evidence_level": obs.evidence_level,
                "instrument_config_sha256": obs.instrument_config_sha256,
                "source_provenance": dict(sorted(obs.source_provenance.items())),
                "digest": obs.digest(),
                "coordinate_edges_m": (
                    np.asarray(obs.coordinate_edges_m, dtype=np.float64).tolist()
                    if obs.coordinate_edges_m is not None else None
                ),
            },
            "result": _json_value(result),
            "identifiability": {
                "parameter_names": list(report.identifiability.parameter_names),
                "parameter_units": list(report.identifiability.parameter_units),
                "data_effective_rank": report.identifiability.data_effective_rank,
                "effective_rank": report.identifiability.effective_rank,
                "is_data_locally_full_rank": report.identifiability.is_data_locally_full_rank,
                "is_locally_full_rank": report.identifiability.is_locally_full_rank,
                "condition_number": _json_value(report.identifiability.condition_number),
                "condition_number_finite": isfinite(
                    float(report.identifiability.condition_number)
                ),
                "weakest_direction": report.identifiability.weakest_direction,
                "strong_correlations": [
                    list(item) for item in report.identifiability.strong_correlations
                ],
                "data_svd": _json_value(report.identifiability.data_svd),
                "data_fisher": _json_value(report.identifiability.data_fisher),
                "locality_caveat": report.identifiability.locality_caveat,
            },
            "reliability": _json_value(report.reliability),
            "uncertainty_budget": _json_value(report.uncertainty_budget),
            "confidence_intervals_1sigma_physical": (
                {name: list(bounds) for name, bounds in (
                    report.confidence_intervals_1sigma_physical or {}
                ).items()}
            ),
            "array_sha256": {name: _array_sha256(value) for name, value in arrays.items()},
            "arrays_file_sha256": arrays_hash,
        }
        manifest_path.write_text(
            json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
            encoding="utf-8", newline="\n",
        )
    except Exception:
        for item in (arrays_path, manifest_path):
            with contextlib.suppress(OSError):
                item.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            directory.rmdir()
        raise
    return WrittenCoupledCRInversionArtifact(
        output_directory=directory,
        arrays_path=arrays_path,
        manifest_path=manifest_path,
        arrays_file_sha256=arrays_hash,
        manifest_file_sha256=file_sha256(manifest_path),
    )


def validate_coupled_cr_inversion_artifact(
    output_directory: str | Path,
) -> ValidatedCoupledCRInversionArtifact:
    """Verify inversion archive integrity, synthetic evidence contract and arrays."""

    directory = Path(output_directory).resolve()
    manifest_path = directory / _MANIFEST_NAME
    arrays_path = directory / _ARRAYS_NAME
    try:
        payload = _strict_json_loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError, ValueError) as error:
        raise ValueError(f"invalid inversion manifest: {error}") from error
    if not isinstance(payload, dict) or payload.get("schema_version") not in {
        _SCHEMA_VERSION, *_LEGACY_SCHEMAS,
    }:
        raise ValueError("unsupported inversion manifest schema")
    if payload.get("status") != "synthetic_recovery_only":
        raise ValueError("inversion artifact status must be synthetic_recovery_only")
    if payload.get("synthetic_test_only") is not True or payload.get("evidence_level") != "E3":
        raise ValueError("inversion artifact must remain synthetic E3")
    if payload.get("claim_scope") != "synthetic_recovery_only":
        raise ValueError("inversion artifact must not claim experimental validation")
    if payload.get("scientific_validation") != "not_validated":
        raise ValueError("inversion artifact must not claim scientific validation")
    if payload.get("production_model_release") != "not_released":
        raise ValueError("inversion artifact must not claim production release")
    scope = payload.get("validation_scope")
    if scope not in _INVERSE_CRIME_NOTICE:
        raise ValueError("inversion validation_scope is invalid")
    notice = payload.get("inverse_crime_notice")
    if not isinstance(notice, str) or not notice.strip():
        raise ValueError("inversion artifact lacks inverse-crime caution")
    if scope == "same_model_synthetic_cycle" and "inverse crime" not in notice.casefold():
        raise ValueError("same-model cycle must retain the inverse-crime warning")
    problem = payload.get("problem")
    observation = payload.get("observation")
    result = payload.get("result")
    if not isinstance(problem, dict) or not isinstance(observation, dict) or not isinstance(
        result, dict
    ):
        raise ValueError("inversion artifact lacks problem/observation/result sections")
    try:
        model = InferenceProblem.model_validate(problem)
    except Exception as error:
        raise ValueError(f"inversion problem is invalid: {error}") from error
    if problem.get("problem_id") != result.get("problem_id") or model.problem_id != result.get(
        "problem_id"
    ):
        raise ValueError("inversion problem and result IDs differ")
    if result.get("forward_model_id") != model.forward_model.model_id:
        raise ValueError("inversion result forward model ID disagrees with problem")
    if observation.get("observation_id") != result.get("observation_id"):
        raise ValueError("inversion result observation ID disagrees with archive")
    if observation.get("data_origin") != "synthetic_simulation" or observation.get(
        "evidence_level"
    ) != "E3":
        raise ValueError("inversion observation must remain synthetic E3")
    identifiability = payload.get("identifiability")
    reliability = payload.get("reliability")
    if not isinstance(identifiability, dict) or not isinstance(
        reliability, dict
    ) or not isinstance(payload.get("uncertainty_budget"), dict):
        raise ValueError("inversion artifact lacks diagnostic/uncertainty evidence")
    accepted = payload.get("accepted")
    if not isinstance(accepted, bool):
        raise ValueError("inversion accepted flag is missing or invalid")
    verdict = reliability.get("verdict")
    rejection_reasons = reliability.get("rejection_reasons")
    if (
        not isinstance(verdict, str) or not verdict
        or not isinstance(rejection_reasons, list)
        or any(not isinstance(reason, str) or not reason for reason in rejection_reasons)
    ):
        raise ValueError("inversion reliability/rejection evidence is missing or invalid")
    if accepted and rejection_reasons:
        raise ValueError("accepted inversion artifact must not carry rejection reasons")
    full_rank = identifiability.get("is_data_locally_full_rank")
    effective_rank = identifiability.get("data_effective_rank")
    condition_finite = identifiability.get("condition_number_finite")
    condition_number = identifiability.get("condition_number")
    if (
        not isinstance(full_rank, bool)
        or isinstance(effective_rank, bool)
        or not isinstance(effective_rank, int)
        or effective_rank < 0
        or (condition_finite is not None and not isinstance(condition_finite, bool))
    ):
        raise ValueError("inversion identifiability/rank evidence is missing or invalid")
    if condition_finite is None:
        if payload.get("schema_version") != "1.0.0":
            raise ValueError("inversion identifiability finiteness evidence is missing")
        if isinstance(condition_number, bool) or not isinstance(
            condition_number, (int, float)
        ):
            raise ValueError("legacy inversion condition number is invalid")
        condition_finite = isfinite(float(condition_number))
    if full_rank != condition_finite:
        raise ValueError("inversion rank/finiteness evidence is inconsistent")
    if condition_finite:
        if isinstance(condition_number, bool) or not isinstance(
            condition_number, (int, float)
        ) or not isfinite(float(condition_number)):
            raise ValueError("finite condition number evidence is invalid")
    elif condition_number != "inf":
        raise ValueError("rank-deficient condition number must be recorded as 'inf'")
    if accepted and not full_rank:
        raise ValueError("accepted inversion artifact must be locally full rank")
    if accepted and (
        verdict != "reliable_under_model_assumptions"
        or result.get("status") != "converged"
        or not isinstance(result.get("estimated_physical"), dict)
    ):
        raise ValueError("accepted inversion evidence conflicts with result/reliability")
    try:
        actual_arrays_hash = file_sha256(arrays_path)
    except OSError as error:
        raise ValueError(f"inversion arrays file is missing: {error}") from error
    if payload.get("arrays_file_sha256") != actual_arrays_hash:
        raise ValueError("inversion arrays hash does not match manifest")
    array_hashes = payload.get("array_sha256")
    required = {
        "coordinate_m", "values", "valid_mask", "variance",
        "residuals_valid", "whitened_residuals", "predicted_valid",
    }
    if not isinstance(array_hashes, dict) or set(array_hashes) != required:
        raise ValueError("inversion array_sha256 contract is incomplete")
    try:
        with np.load(arrays_path, allow_pickle=False) as loaded:
            if set(loaded.files) != required:
                raise ValueError("inversion arrays have missing or extra fields")
            arrays = {name: np.array(loaded[name], copy=True) for name in loaded.files}
    except (OSError, ValueError) as error:
        if isinstance(error, ValueError) and "inversion arrays" in str(error):
            raise
        raise ValueError(f"inversion arrays file is invalid: {error}") from error
    for name, array in arrays.items():
        if array_hashes.get(name) != _array_sha256(array):
            raise ValueError(f"inversion array digest mismatch: {name}")
    valid_mask = arrays["valid_mask"]
    if valid_mask.dtype != np.bool_:
        raise ValueError("inversion valid_mask must be boolean")
    if arrays["coordinate_m"].shape != arrays["values"].shape or valid_mask.shape != arrays[
        "coordinate_m"
    ].shape:
        raise ValueError("inversion coordinate/value/mask shapes disagree")
    if not np.all(np.isfinite(arrays["coordinate_m"])):
        raise ValueError("inversion coordinate array is not finite")
    if not np.all(np.isfinite(arrays["values"][valid_mask])):
        raise ValueError("inversion values are not finite on valid channels")
    for name in ("residuals_valid", "whitened_residuals", "predicted_valid"):
        if not np.all(np.isfinite(arrays[name])):
            raise ValueError(f"inversion array is not finite: {name}")
    if arrays["variance"].size not in (0, int(arrays["coordinate_m"].size)):
        raise ValueError("inversion variance shape disagrees with coordinate")
    if arrays["variance"].size and not np.all(np.isfinite(arrays["variance"][valid_mask])):
        raise ValueError("inversion variance is not finite on valid channels")
    return ValidatedCoupledCRInversionArtifact(
        path=directory,
        manifest_file_sha256=file_sha256(manifest_path),
        arrays_file_sha256=actual_arrays_hash,
        problem_id=model.problem_id,
        accepted=accepted,
        validation_scope=str(scope),
        evidence_level="E3",
        synthetic_test_only=True,
        rejection_reasons=tuple(rejection_reasons),
        is_data_locally_full_rank=full_rank,
        data_effective_rank=effective_rank,
        condition_number_finite=condition_finite,
    )
