"""Per-measurement M1 forward rehearsal from prepared experimental observations.

This joins existing adapters without fitting, approving inputs, or replacing their failure gates.
The caller supplies source grids and parameter trials; no physical or experimental values are
inferred from a missing input. Every preprocessing record remains in the result.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from numpy.typing import ArrayLike

from arspectwin.atomic.io import LoadedAtomicSnapshot
from arspectwin.experiment.preprocess import ExperimentalPreprocessingAssembly
from arspectwin.infer.experimental import (
    FullCalibrationCovarianceProvider,
    build_experimental_likelihood_context,
)
from arspectwin.infer.experimental_m1 import build_experimental_m1_forward_context
from arspectwin.infer.experimental_trials import (
    ExperimentalForwardTrialSummary,
    run_experimental_forward_trials,
)
from arspectwin.instrument.experimental import (
    CalibratedInstrumentCompileConfig,
    LoadedDetectorElectronicsSnapshot,
    compile_calibrated_instrument_context,
)

RehearsalReason = Literal[
    "upstream_preprocessing_blocked",
    "preprocessing_identity_mismatch",
    "missing_source_grid",
    "missing_trial_candidates",
    "no_trial_candidates",
    "source_grid_file_error",
    "trial_candidate_file_error",
    "instrument_context_error",
    "likelihood_context_error",
    "m1_context_error",
    "trial_runner_error",
]
RehearsalStage = Literal["preprocessing", "inputs", "instrument", "likelihood", "m1", "trials"]


@dataclass(frozen=True)
class ExperimentalM1RehearsalRecord:
    measurement_id: str
    condition_id: str
    replicate_id: str
    status: Literal["evaluated", "blocked"]
    stage: RehearsalStage
    reason_code: RehearsalReason | None
    error_message: str | None
    trials: ExperimentalForwardTrialSummary | None

    def __post_init__(self) -> None:
        if self.status == "evaluated":
            if (
                self.stage != "trials"
                or self.trials is None
                or self.reason_code
                or self.error_message
            ):
                raise ValueError("evaluated rehearsal requires a complete trial summary")
            if self.trials.measurement_id != self.measurement_id:
                raise ValueError("trial summary measurement identity differs from rehearsal record")
        elif self.trials is not None or self.reason_code is None or self.error_message is None:
            raise ValueError("blocked rehearsal requires a reason and no trial summary")


@dataclass(frozen=True)
class ExperimentalM1Rehearsal:
    preprocessing_id: str
    input_intake_id: str
    input_manifest_file_sha256: str
    input_intake_report_file_sha256: str
    records: tuple[ExperimentalM1RehearsalRecord, ...]
    total_measurements: int
    evaluated_measurements: int
    blocked_measurements: int
    reason_counts: Mapping[str, int]

    def __post_init__(self) -> None:
        if self.total_measurements != len(self.records):
            raise ValueError("rehearsal must retain every measurement")
        if self.total_measurements != self.evaluated_measurements + self.blocked_measurements:
            raise ValueError("rehearsal measurement statuses must partition all records")
        if sum(self.reason_counts.values()) != self.blocked_measurements:
            raise ValueError("rehearsal must count every blocked reason")


def _blocked(
    measurement_id: str,
    condition_id: str,
    replicate_id: str,
    stage: RehearsalStage,
    reason: RehearsalReason,
    message: str,
) -> ExperimentalM1RehearsalRecord:
    return ExperimentalM1RehearsalRecord(
        measurement_id=measurement_id,
        condition_id=condition_id,
        replicate_id=replicate_id,
        status="blocked",
        stage=stage,
        reason_code=reason,
        error_message=message,
        trials=None,
    )


def run_experimental_m1_rehearsal(
    preprocessing: ExperimentalPreprocessingAssembly,
    *,
    atomic: LoadedAtomicSnapshot,
    selection_path: str | Path,
    instrument_config: CalibratedInstrumentCompileConfig,
    instrument_config_file_sha256: str,
    electronics: LoadedDetectorElectronicsSnapshot,
    electronics_source_path: str | Path,
    source_wavelength_m_by_measurement: Mapping[str, ArrayLike],
    intrinsic_lorentz_hwhm_m: float,
    log_parameter_candidates_by_measurement: Mapping[str, Sequence[ArrayLike]],
    calibration_covariance_provider_by_measurement: (
        Mapping[str, FullCalibrationCovarianceProvider] | None
    ) = None,
    input_block_by_measurement: (
        Mapping[str, tuple[Literal["source_grid_file_error", "trial_candidate_file_error"], str]]
        | None
    ) = None,
) -> ExperimentalM1Rehearsal:
    """Run supplied M1 candidates for each prepared measurement, retaining every failure.

    Missing values block that measurement. Weighted likelihood retains the existing review and
    covariance gates; a successful raw comparison is not a scientific-use approval.
    """

    records: list[ExperimentalM1RehearsalRecord] = []
    providers = calibration_covariance_provider_by_measurement or {}
    input_blocks = input_block_by_measurement or {}
    for record in preprocessing.records:
        identity = (record.measurement_id, record.condition_id, record.replicate_id)
        if record.status == "blocked":
            records.append(_blocked(
                *identity,
                "preprocessing",
                "upstream_preprocessing_blocked",
                f"upstream reason={record.reason_code}: {record.error_message}",
            ))
            continue
        assert record.prepared is not None
        prepared = record.prepared
        observation = prepared.input_observation
        if (
            prepared.preprocessing_id != preprocessing.preprocessing_id
            or prepared.preprocessing_config_file_sha256
            != preprocessing.preprocessing_config_file_sha256
            or observation.intake_id != preprocessing.input_intake_id
            or observation.manifest_file_sha256 != preprocessing.input_manifest_file_sha256
            or observation.intake_report_file_sha256
            != preprocessing.input_intake_report_file_sha256
            or (observation.measurement_id, observation.condition_id, observation.replicate_id)
            != identity
        ):
            records.append(_blocked(
                *identity, "preprocessing", "preprocessing_identity_mismatch",
                "prepared observation does not match preprocessing assembly identity",
            ))
            continue
        if record.measurement_id in input_blocks:
            reason, message = input_blocks[record.measurement_id]
            records.append(_blocked(*identity, "inputs", reason, message))
            continue
        if record.measurement_id not in source_wavelength_m_by_measurement:
            records.append(_blocked(
                *identity, "inputs", "missing_source_grid",
                "caller did not supply this measurement's source wavelength grid in meters",
            ))
            continue
        if record.measurement_id not in log_parameter_candidates_by_measurement:
            records.append(_blocked(
                *identity, "inputs", "missing_trial_candidates",
                "caller did not supply this measurement's M1 log-parameter candidates",
            ))
            continue
        candidates = log_parameter_candidates_by_measurement[record.measurement_id]
        if len(candidates) == 0:
            records.append(_blocked(
                *identity, "inputs", "no_trial_candidates",
                "caller supplied no M1 log-parameter trial for this measurement",
            ))
            continue
        try:
            instrument = compile_calibrated_instrument_context(
                prepared,
                config=instrument_config,
                config_file_sha256=instrument_config_file_sha256,
                electronics=electronics,
                electronics_source_path=electronics_source_path,
            )
        except Exception as error:  # noqa: BLE001 - failed measurement must remain visible.
            records.append(_blocked(
                *identity, "instrument", "instrument_context_error",
                f"{type(error).__name__}: {error}",
            ))
            continue
        try:
            likelihood = build_experimental_likelihood_context(
                prepared, instrument,
                calibration_covariance_provider=providers.get(record.measurement_id),
            )
        except Exception as error:  # noqa: BLE001 - failed measurement must remain visible.
            records.append(_blocked(
                *identity, "likelihood", "likelihood_context_error",
                f"{type(error).__name__}: {error}",
            ))
            continue
        try:
            context = build_experimental_m1_forward_context(
                atomic,
                selection_path,
                likelihood,
                source_wavelength_m=source_wavelength_m_by_measurement[record.measurement_id],
                intrinsic_lorentz_hwhm_m=intrinsic_lorentz_hwhm_m,
            )
        except Exception as error:  # noqa: BLE001 - failed measurement must remain visible.
            records.append(_blocked(
                *identity, "m1", "m1_context_error",
                f"{type(error).__name__}: {error}",
            ))
            continue
        try:
            trials = run_experimental_forward_trials(
                context, candidates
            )
        except Exception as error:  # noqa: BLE001 - failed measurement must remain visible.
            records.append(_blocked(
                *identity, "trials", "trial_runner_error",
                f"{type(error).__name__}: {error}",
            ))
            continue
        records.append(ExperimentalM1RehearsalRecord(
            measurement_id=record.measurement_id,
            condition_id=record.condition_id,
            replicate_id=record.replicate_id,
            status="evaluated",
            stage="trials",
            reason_code=None,
            error_message=None,
            trials=trials,
        ))
    reasons: Counter[str] = Counter(
        record.reason_code for record in records if record.reason_code is not None
    )
    evaluated = sum(record.status == "evaluated" for record in records)
    return ExperimentalM1Rehearsal(
        preprocessing_id=preprocessing.preprocessing_id,
        input_intake_id=preprocessing.input_intake_id,
        input_manifest_file_sha256=preprocessing.input_manifest_file_sha256,
        input_intake_report_file_sha256=preprocessing.input_intake_report_file_sha256,
        records=tuple(records),
        total_measurements=len(records),
        evaluated_measurements=evaluated,
        blocked_measurements=len(records) - evaluated,
        reason_counts=MappingProxyType(dict(reasons)),
    )
