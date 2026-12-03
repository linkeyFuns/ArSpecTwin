"""Ordered, failure-retaining trial ledger for experimental M1/M2 forward evaluators.

The ledger records raw comparisons separately from weighted-likelihood readiness. It is not an
objective function, optimizer, scientific approval gate or experimental recovery report.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from threading import Lock
from types import MappingProxyType
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.infer.experimental_m1 import (
    ExperimentalM1ForwardContext,
    ExperimentalM1ForwardEvaluation,
    make_experimental_m1_log_evaluator,
)
from arspectwin.infer.experimental_m2 import (
    ExperimentalM2ForwardContext,
    ExperimentalM2ForwardEvaluation,
    make_experimental_m2_log_evaluator,
)
from arspectwin.schemas import SourceRecord

FloatArray = NDArray[np.float64]
ForwardContext = ExperimentalM1ForwardContext | ExperimentalM2ForwardContext
ForwardEvaluation = ExperimentalM1ForwardEvaluation | ExperimentalM2ForwardEvaluation
TrialStatus = Literal["evaluated", "blocked", "evaluator_exception"]
ModelKind = Literal["M1", "M2"]


@dataclass(frozen=True)
class ExperimentalForwardTrialRecord:
    trial_index: int
    context_id: str
    measurement_id: str
    model_kind: ModelKind
    log_parameters: FloatArray | None
    status: TrialStatus
    reason_code: str | None
    error_message: str | None
    evaluation: ForwardEvaluation | None
    weighted_likelihood_status: Literal["evaluated", "blocked"] | None

    def __post_init__(self) -> None:
        if self.trial_index < 0:
            raise ValueError("trial index must be non-negative")
        if self.status == "evaluated":
            if (
                self.evaluation is None
                or self.evaluation.status != "evaluated"
                or self.reason_code is not None
                or self.error_message is not None
                or self.weighted_likelihood_status is None
            ):
                raise ValueError("evaluated trials require a completed forward comparison")
        elif self.status == "blocked":
            if (
                self.evaluation is None
                or self.evaluation.status != "blocked"
                or self.reason_code is None
                or self.error_message is None
            ):
                raise ValueError("blocked trials require an evaluated failure record")
        elif (
            self.evaluation is not None
            or self.reason_code != "evaluator_exception"
            or self.error_message is None
            or self.weighted_likelihood_status is not None
        ):
            raise ValueError("evaluator exceptions require an explicit failure without results")


@dataclass(frozen=True)
class ExperimentalForwardTrialSummary:
    context_id: str
    measurement_id: str
    model_kind: ModelKind
    log_parameter_names: tuple[str, ...]
    physical_input_review_status: str
    model_input_identity: Mapping[str, str]
    atomic_source_records: tuple[SourceRecord, ...]
    likelihood_input_identity: Mapping[str, str]
    rate_source_provenance: Mapping[str, str] | None
    effective_relaxation_source_provenance: Mapping[str, str] | None
    trials: tuple[ExperimentalForwardTrialRecord, ...]
    total_trials: int
    raw_compared_trials: int
    blocked_trials: int
    evaluator_exception_trials: int
    weighted_likelihood_trials: int
    weighted_likelihood_blocked_trials: int
    reason_counts: Mapping[str, int]

    def __post_init__(self) -> None:
        if self.total_trials != len(self.trials):
            raise ValueError("trial summary total must include every trial")
        if not self.atomic_source_records or not self.likelihood_input_identity:
            raise ValueError("trial summary requires atomic and observation provenance")
        if self.total_trials != (
            self.raw_compared_trials + self.blocked_trials + self.evaluator_exception_trials
        ):
            raise ValueError("trial summary statuses must partition all trials")
        if any(trial.trial_index != index for index, trial in enumerate(self.trials)):
            raise ValueError("trial summary must retain contiguous input order")
        if any(
            trial.context_id != self.context_id
            or trial.measurement_id != self.measurement_id
            or trial.model_kind != self.model_kind
            for trial in self.trials
        ):
            raise ValueError("trial summary cannot mix model or measurement identities")
        if self.weighted_likelihood_trials > self.raw_compared_trials:
            raise ValueError("weighted likelihood cannot exceed raw comparisons")
        if sum(self.reason_counts.values()) != (
            self.blocked_trials + self.evaluator_exception_trials
        ):
            raise ValueError("trial summary must count every failed reason")


def _snapshot_log_parameters(values: ArrayLike) -> FloatArray | None:
    try:
        snapshot = np.asarray(values, dtype=np.float64).copy()
    except Exception:  # noqa: BLE001 - failed input capture must not omit a trial.
        return None
    snapshot.flags.writeable = False
    return snapshot


class ExperimentalForwardTrialRecorder:
    """Sequentially index every forward call, including blocked and unexpected failures.

    A future optimizer can call ``recorder.evaluate`` through a separate scalar-objective adapter.
    Calls and snapshots are serialized so concurrent callers cannot duplicate indices or omit an
    in-flight trial.
    """

    def __init__(self, context: ForwardContext) -> None:
        self.context = context
        self.model_kind: ModelKind
        self._evaluation_type: type[ForwardEvaluation]
        self._evaluator: Callable[[ArrayLike], ForwardEvaluation]
        if isinstance(context, ExperimentalM1ForwardContext):
            self.model_kind = "M1"
            self._evaluation_type = ExperimentalM1ForwardEvaluation
            self._evaluator = make_experimental_m1_log_evaluator(context)
        else:
            self.model_kind = "M2"
            self._evaluation_type = ExperimentalM2ForwardEvaluation
            self._evaluator = make_experimental_m2_log_evaluator(context)
        self._records: list[ExperimentalForwardTrialRecord] = []
        self._lock = Lock()

    @property
    def records(self) -> tuple[ExperimentalForwardTrialRecord, ...]:
        with self._lock:
            return tuple(self._records)

    def evaluate(self, log_parameters: ArrayLike) -> ExperimentalForwardTrialRecord:
        """Record exactly one attempt and return its reason-coded forward result."""

        with self._lock:
            index = len(self._records)
            snapshot = _snapshot_log_parameters(log_parameters)
            try:
                evaluation = self._evaluator(log_parameters)
                if not isinstance(evaluation, self._evaluation_type):
                    raise TypeError("experimental evaluator returned a different model record")
                if (
                    evaluation.context_id != self.context.context_id
                    or evaluation.measurement_id != self.context.likelihood.measurement_id
                ):
                    raise ValueError("experimental evaluator returned a different context identity")
            except Exception as error:  # noqa: BLE001 - every unexpected trial is retained.
                record = ExperimentalForwardTrialRecord(
                    trial_index=index,
                    context_id=self.context.context_id,
                    measurement_id=self.context.likelihood.measurement_id,
                    model_kind=self.model_kind,
                    log_parameters=snapshot,
                    status="evaluator_exception",
                    reason_code="evaluator_exception",
                    error_message=f"{type(error).__name__}: {error}",
                    evaluation=None,
                    weighted_likelihood_status=None,
                )
            else:
                comparison = evaluation.comparison
                if snapshot is None:
                    snapshot = _snapshot_log_parameters(evaluation.log_parameters)
                record = ExperimentalForwardTrialRecord(
                    trial_index=index,
                    context_id=self.context.context_id,
                    measurement_id=self.context.likelihood.measurement_id,
                    model_kind=self.model_kind,
                    log_parameters=snapshot,
                    status=evaluation.status,
                    reason_code=evaluation.reason_code,
                    error_message=evaluation.error_message,
                    evaluation=evaluation,
                    weighted_likelihood_status=(
                        None if comparison is None else comparison.weighted_likelihood_status
                    ),
                )
            self._records.append(record)
            return record

    def summary(self) -> ExperimentalForwardTrialSummary:
        """Return a complete immutable snapshot, never only successful trials."""

        trials = self.records
        reasons = Counter(
            trial.reason_code for trial in trials if trial.reason_code is not None
        )
        compared = sum(trial.status == "evaluated" for trial in trials)
        blocked = sum(trial.status == "blocked" for trial in trials)
        exceptions = sum(trial.status == "evaluator_exception" for trial in trials)
        weighted = sum(trial.weighted_likelihood_status == "evaluated" for trial in trials)
        weighted_blocked = sum(
            trial.weighted_likelihood_status == "blocked" for trial in trials
        )
        instrument = self.context.likelihood.instrument_context
        likelihood_identity = {
            "likelihood_context_id": self.context.likelihood.context_id,
            "intake_manifest_file_sha256": instrument.input_manifest_file_sha256,
            "intake_report_file_sha256": instrument.input_intake_report_file_sha256,
            "preprocessing_config_file_sha256": (
                self.context.likelihood.preprocessing_config_file_sha256
            ),
            "instrument_compilation_config_file_sha256": (
                self.context.likelihood.instrument_compilation_config_file_sha256
            ),
            "detector_electronics_snapshot_file_sha256": (
                instrument.detector_electronics_snapshot_file_sha256
            ),
            "detector_electronics_source_sha256": (
                instrument.detector_electronics_source_sha256
            ),
            "condition_id": self.context.likelihood.condition_id,
            "replicate_id": self.context.likelihood.replicate_id,
            "calibration_id": instrument.input_calibration_id,
        }
        likelihood_identity.update({
            f"calibration_{role}_file_sha256": digest
            for role, digest in instrument.calibration_file_sha256_by_role.items()
        })
        likelihood = self.context.likelihood
        provider = likelihood.calibration_covariance_provider
        source = getattr(provider, "source", None)
        provider_identity = {
            "count_variance_provider_id": likelihood.count_variance_provider_id,
            "calibration_covariance_provider_id": (
                likelihood.calibration_covariance_provider_id
            ),
            "calibration_covariance_provider_version": (
                likelihood.calibration_covariance_provider_version
            ),
            "calibration_covariance_implementation_sha256": (
                likelihood.calibration_covariance_implementation_sha256
            ),
            "calibration_covariance_approved_for_scientific_use": (
                None
                if provider is None
                else str(provider.approved_for_scientific_use).lower()
            ),
            "calibration_coverage_declaration": likelihood.calibration_coverage_declaration,
            "calibration_covariance_reviewer": likelihood.calibration_covariance_reviewer,
            "calibration_covariance_reviewed_at": (
                None
                if likelihood.calibration_covariance_reviewed_at is None
                else likelihood.calibration_covariance_reviewed_at.isoformat()
            ),
            "calibration_covariance_snapshot_id": getattr(provider, "snapshot_id", None),
            "calibration_covariance_source_id": getattr(source, "source_id", None),
            "calibration_covariance_source_version": getattr(source, "source_version", None),
            "calibration_covariance_source_hash": getattr(source, "source_hash", None),
            "calibration_covariance_metadata_file_sha256": getattr(
                provider, "metadata_file_sha256", None
            ),
            "calibration_covariance_npz_file_sha256": getattr(
                provider, "npz_file_sha256", None
            ),
            "calibration_covariance_method_document_sha256": getattr(
                provider, "method_document_sha256", None
            ),
            "calibration_covariance_enabled": str(
                likelihood.calibration_covariance_enabled
            ).lower(),
        }
        likelihood_identity.update({
            key: value for key, value in provider_identity.items() if value is not None
        })
        rate_provenance: Mapping[str, str] | None = None
        relaxation_provenance: Mapping[str, str] | None = None
        if isinstance(self.context, ExperimentalM2ForwardContext):
            rates = self.context.rate_snapshot
            rate_provenance = MappingProxyType({
                "source_database": rates.source_database,
                "contributor_database": rates.contributor_database,
                "retrieval_date": rates.retrieval_date.isoformat(),
                "cross_section_sha256": f"sha256:{rates.cross_section_sha256}",
                "boltzmann_solver": rates.boltzmann_solver,
                "boltzmann_solver_version": rates.boltzmann_solver_version,
                "solver_input_sha256": f"sha256:{rates.solver_input_sha256}",
                "solver_output_sha256": f"sha256:{rates.solver_output_sha256}",
                "redistribution_allowed": str(rates.redistribution_allowed).lower(),
                "eedf_model": rates.eedf_model,
                "gas_temperature_K": f"{rates.gas_temperature_K:.17g}",
            })
            relaxation = self.context.effective_relaxation
            if relaxation is not None:
                snapshot = relaxation.snapshot
                relaxation_provenance = MappingProxyType({
                    "source_name": snapshot.source_name,
                    "source_version": snapshot.source_version,
                    "access_date": snapshot.access_date.isoformat(),
                    "source_sha256": f"sha256:{snapshot.source_sha256}",
                    "review_status": snapshot.review_status,
                    "redistribution_allowed": str(snapshot.redistribution_allowed).lower(),
                })
        return ExperimentalForwardTrialSummary(
            context_id=self.context.context_id,
            measurement_id=self.context.likelihood.measurement_id,
            model_kind=self.model_kind,
            log_parameter_names=tuple(self.context.log_parameter_names),
            physical_input_review_status=self.context.physical_input_review_status,
            model_input_identity=MappingProxyType(dict(self.context.model_input_identity)),
            atomic_source_records=tuple(self.context.atomic.snapshot.sources),
            likelihood_input_identity=MappingProxyType(likelihood_identity),
            rate_source_provenance=rate_provenance,
            effective_relaxation_source_provenance=relaxation_provenance,
            trials=trials,
            total_trials=len(trials),
            raw_compared_trials=compared,
            blocked_trials=blocked,
            evaluator_exception_trials=exceptions,
            weighted_likelihood_trials=weighted,
            weighted_likelihood_blocked_trials=weighted_blocked,
            reason_counts=MappingProxyType(dict(reasons)),
        )


def run_experimental_forward_trials(
    context: ForwardContext,
    log_parameter_candidates: Sequence[ArrayLike],
) -> ExperimentalForwardTrialSummary:
    """Evaluate a finite candidate sequence without dropping blocked attempts."""

    recorder = ExperimentalForwardTrialRecorder(context)
    for candidate in log_parameter_candidates:
        recorder.evaluate(candidate)
    return recorder.summary()
