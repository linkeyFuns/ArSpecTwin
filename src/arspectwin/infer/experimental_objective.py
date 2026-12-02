"""Guarded scalar adapter for recorded experimental forward trials.

This is a software-debug bridge, not an authorization to optimize experimental data.
Every call passes through the failure-retaining forward trial recorder. A numeric
objective is exposed only with an explicit debug flag and a completed weighted
likelihood; it must not be interpreted as a scientifically approved inverse result.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike

from arspectwin.infer.experimental_m1 import ExperimentalM1ForwardContext
from arspectwin.infer.experimental_m2 import ExperimentalM2ForwardContext
from arspectwin.infer.experimental_trials import (
    ExperimentalForwardTrialRecord,
    ExperimentalForwardTrialRecorder,
)

ObjectiveStatus = Literal["evaluated", "blocked"]
ObjectiveBlockReason = Literal[
    "forward_blocked",
    "weighted_likelihood_blocked",
    "scientific_authorization_unavailable",
]


class ObjectiveTrialBlockedError(RuntimeError):
    """A scalar was requested for a reason-coded, already-recorded blocked trial."""

    def __init__(self, reason_code: ObjectiveBlockReason, trial_index: int) -> None:
        self.reason_code = reason_code
        self.trial_index = trial_index
        super().__init__(f"objective trial {trial_index} blocked: {reason_code}")


@dataclass(frozen=True)
class ExperimentalObjectiveTrial:
    forward_trial: ExperimentalForwardTrialRecord
    status: ObjectiveStatus
    reason_code: ObjectiveBlockReason | None
    negative_log_likelihood: float | None
    software_debug_only: bool
    scientific_use_status: Literal["not_authorized"] = "not_authorized"

    def __post_init__(self) -> None:
        if self.status == "evaluated":
            if (
                not self.software_debug_only
                or self.forward_trial.status != "evaluated"
                or self.forward_trial.weighted_likelihood_status != "evaluated"
                or self.reason_code is not None
                or self.negative_log_likelihood is None
                or not np.isfinite(self.negative_log_likelihood)
            ):
                raise ValueError("debug objective requires a finite weighted likelihood")
        elif self.reason_code is None or self.negative_log_likelihood is not None:
            raise ValueError("blocked objective must retain a reason and no scalar")


class ExperimentalWeightedObjectiveAdapter:
    """Retain all attempts and expose only explicitly debug-authorized scalars.

    The present code has no verified scientific authorization gate for an
    experimental inverse objective. The default therefore blocks scalar access
    even when the numerical likelihood is available. ``software_debug_only``
    allows synthetic software checks, not physical inference or reporting.
    """

    def __init__(
        self,
        context: ExperimentalM1ForwardContext | ExperimentalM2ForwardContext,
        *,
        software_debug_only: bool = False,
    ) -> None:
        self.recorder = ExperimentalForwardTrialRecorder(context)
        self.software_debug_only = software_debug_only

    def evaluate(self, log_parameters: ArrayLike) -> ExperimentalObjectiveTrial:
        """Record exactly one forward attempt, then report scalar readiness."""

        trial = self.recorder.evaluate(log_parameters)
        if trial.status != "evaluated" or trial.evaluation is None:
            reason: ObjectiveBlockReason = "forward_blocked"
        elif trial.weighted_likelihood_status != "evaluated":
            reason = "weighted_likelihood_blocked"
        elif not self.software_debug_only:
            reason = "scientific_authorization_unavailable"
        else:
            comparison = trial.evaluation.comparison
            if comparison is None or comparison.gaussian_negative_log_likelihood is None:
                raise ValueError("weighted trial has no likelihood scalar")
            return ExperimentalObjectiveTrial(
                forward_trial=trial,
                status="evaluated",
                reason_code=None,
                negative_log_likelihood=comparison.gaussian_negative_log_likelihood,
                software_debug_only=True,
            )
        return ExperimentalObjectiveTrial(
            forward_trial=trial,
            status="blocked",
            reason_code=reason,
            negative_log_likelihood=None,
            software_debug_only=self.software_debug_only,
        )

    def objective(self, log_parameters: ArrayLike) -> float:
        """Callable scalar debug hook; never substitutes a value for a failed trial."""

        result = self.evaluate(log_parameters)
        if result.status != "evaluated":
            assert result.reason_code is not None
            raise ObjectiveTrialBlockedError(
                result.reason_code, result.forward_trial.trial_index
            )
        assert result.negative_log_likelihood is not None
        return result.negative_log_likelihood
