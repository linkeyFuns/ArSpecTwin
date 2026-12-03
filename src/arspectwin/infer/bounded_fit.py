"""Configuration-driven bounded fitting with explicit budgets and failure retention."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

import numpy as np
from numpy.typing import ArrayLike, NDArray
from pydantic import Field, model_validator
from scipy.optimize import OptimizeResult, minimize

from arspectwin.infer.calibration_covariance_snapshot import (
    StaticFullCalibrationCovarianceProvider,
)
from arspectwin.infer.experimental import ExperimentalLikelihoodContext
from arspectwin.infer.multistart import (
    MultiStartResult,
    OptimizationAttemptStatus,
    fit_wls_multistart,
)
from arspectwin.infer.wls import FitResult, ForwardModel, fit_wls
from arspectwin.schemas import StrictModel

FloatArray = NDArray[np.float64]


class BoundedParameter(StrictModel):
    name: str = Field(min_length=1)
    lower: float = Field(allow_inf_nan=False)
    upper: float = Field(allow_inf_nan=False)
    initial: float = Field(allow_inf_nan=False)
    scale: float = Field(default=1.0, allow_inf_nan=False, gt=0.0)

    @model_validator(mode="after")
    def valid_interval(self) -> BoundedParameter:
        if self.lower >= self.upper:
            raise ValueError("parameter lower bound must be below upper bound")
        if not self.lower <= self.initial <= self.upper:
            raise ValueError("parameter initial value must lie inside its bounds")
        return self


class BoundedFitSpec(StrictModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    parameters: tuple[BoundedParameter, ...] = Field(min_length=1)
    additional_initial_points: tuple[tuple[float, ...], ...] = ()
    max_evaluations: int = Field(gt=0)
    failure_policy: Literal["retain_all"] = "retain_all"
    relative_solution_tolerance: float = Field(default=1e-4, allow_inf_nan=False, gt=0.0)

    @model_validator(mode="after")
    def valid_starts(self) -> BoundedFitSpec:
        size = len(self.parameters)
        for point in self.additional_initial_points:
            if len(point) != size:
                raise ValueError("every additional start must match the parameter count")
            for value, parameter in zip(point, self.parameters, strict=True):
                if not np.isfinite(value) or not parameter.lower <= value <= parameter.upper:
                    raise ValueError("additional starts must be finite and inside bounds")
        return self

    @property
    def initial_points(self) -> tuple[tuple[float, ...], ...]:
        primary = tuple(parameter.initial for parameter in self.parameters)
        return (primary, *self.additional_initial_points)

    @property
    def bounds(self) -> tuple[FloatArray, FloatArray]:
        return (
            np.array([parameter.lower for parameter in self.parameters], dtype=np.float64),
            np.array([parameter.upper for parameter in self.parameters], dtype=np.float64),
        )

    @property
    def parameter_scales(self) -> FloatArray:
        return np.array([parameter.scale for parameter in self.parameters], dtype=np.float64)


@dataclass(frozen=True)
class BoundedFitAttempt:
    start_index: int
    initial_parameters: FloatArray
    status: Literal["success", "optimizer_failed", "exception"]
    objective: float | None
    evaluations: int | None
    message: str
    error_type: str | None = None


@dataclass(frozen=True)
class BoundedFitResult:
    status: Literal["fitted", "blocked"]
    reason_code: str | None
    parameters: FloatArray | None
    objective: float | None
    evaluations: int
    attempts: tuple[BoundedFitAttempt, ...]
    raw_result: FitResult | MultiStartResult | OptimizeResult | None
    message: str

    def __post_init__(self) -> None:
        if self.status == "fitted":
            if (
                self.reason_code is not None
                or self.parameters is None
                or self.objective is None
                or not np.isfinite(self.objective)
            ):
                raise ValueError("fitted bounded results require parameters and a finite objective")
        elif self.reason_code is None or self.parameters is not None or self.objective is not None:
            raise ValueError("blocked bounded results require a reason and no solution")


class _BudgetExceeded(RuntimeError):
    pass


class _BudgetedModel:
    def __init__(self, model: ForwardModel, maximum: int) -> None:
        self.model = model
        self.maximum = maximum
        self.evaluations = 0
        self.exceeded = False

    def __call__(self, parameters: FloatArray) -> ArrayLike:
        if self.evaluations >= self.maximum:
            self.exceeded = True
            raise _BudgetExceeded("maximum model evaluations exceeded")
        self.evaluations += 1
        return self.model(parameters)


def _blocked(
    reason_code: str,
    message: str,
    *,
    evaluations: int = 0,
    attempts: tuple[BoundedFitAttempt, ...] = (),
    raw_result: FitResult | MultiStartResult | OptimizeResult | None = None,
) -> BoundedFitResult:
    return BoundedFitResult(
        status="blocked",
        reason_code=reason_code,
        parameters=None,
        objective=None,
        evaluations=evaluations,
        attempts=attempts,
        raw_result=raw_result,
        message=message,
    )


def _multistart_attempts(result: MultiStartResult) -> tuple[BoundedFitAttempt, ...]:
    return tuple(
        BoundedFitAttempt(
            start_index=attempt.attempt_index,
            initial_parameters=attempt.initial_parameters,
            status=(
                "success"
                if attempt.status is OptimizationAttemptStatus.SUCCESS
                else "optimizer_failed"
                if attempt.status is OptimizationAttemptStatus.OPTIMIZER_FAILED
                else "exception"
            ),
            objective=attempt.objective,
            evaluations=attempt.evaluations,
            message=attempt.message,
            error_type=attempt.error_type,
        )
        for attempt in result.attempts
    )


def fit_bounded_wls(
    observation: ArrayLike,
    standard_deviation: ArrayLike,
    model: ForwardModel,
    spec: BoundedFitSpec,
) -> BoundedFitResult:
    """Fit from the configured primary start with a hard evaluation budget."""

    budgeted = _BudgetedModel(model, spec.max_evaluations)
    try:
        raw = fit_wls(
            observation,
            standard_deviation,
            budgeted,
            spec.initial_points[0],
            spec.bounds,
        )
    except _BudgetExceeded as error:
        return _blocked(
            "fit_budget_exhausted",
            str(error),
            evaluations=budgeted.evaluations,
            attempts=(
                BoundedFitAttempt(
                    start_index=0,
                    initial_parameters=np.array(spec.initial_points[0], dtype=np.float64),
                    status="exception",
                    objective=None,
                    evaluations=budgeted.evaluations,
                    message=str(error),
                    error_type=type(error).__name__,
                ),
            ),
        )
    except Exception as error:  # noqa: BLE001 - failed attempts are retained by contract.
        return _blocked(
            "optimizer_failed",
            str(error),
            evaluations=budgeted.evaluations,
            attempts=(
                BoundedFitAttempt(
                    start_index=0,
                    initial_parameters=np.array(spec.initial_points[0], dtype=np.float64),
                    status="exception",
                    objective=None,
                    evaluations=budgeted.evaluations,
                    message=str(error),
                    error_type=type(error).__name__,
                ),
            ),
        )
    attempt = BoundedFitAttempt(
        start_index=0,
        initial_parameters=np.array(spec.initial_points[0], dtype=np.float64),
        status="success" if raw.success else "optimizer_failed",
        objective=raw.chi_square if raw.success else None,
        evaluations=raw.evaluations,
        message=raw.message,
    )
    if not raw.success:
        return _blocked(
            "optimizer_failed",
            raw.message,
            evaluations=budgeted.evaluations,
            attempts=(attempt,),
            raw_result=raw,
        )
    return BoundedFitResult(
        status="fitted",
        reason_code=None,
        parameters=raw.parameters,
        objective=raw.chi_square,
        evaluations=budgeted.evaluations,
        attempts=(attempt,),
        raw_result=raw,
        message=raw.message,
    )


def fit_bounded_wls_multistart(
    observation: ArrayLike,
    standard_deviation: ArrayLike,
    model: ForwardModel,
    spec: BoundedFitSpec,
) -> BoundedFitResult:
    """Adapt the audited multistart wrapper without discarding failed attempts."""

    budgeted = _BudgetedModel(model, spec.max_evaluations)
    raw = fit_wls_multistart(
        observation,
        standard_deviation,
        budgeted,
        initial_points=np.array(spec.initial_points, dtype=np.float64),
        parameter_scales=spec.parameter_scales,
        bounds=spec.bounds,
        relative_solution_tolerance=spec.relative_solution_tolerance,
    )
    attempts = _multistart_attempts(raw)
    if budgeted.exceeded:
        return _blocked(
            "fit_budget_exhausted",
            "maximum model evaluations exceeded",
            evaluations=budgeted.evaluations,
            attempts=attempts,
            raw_result=raw,
        )
    if raw.successful_attempts == 0 or raw.best_parameters is None or raw.best_objective is None:
        return _blocked(
            "optimizer_failed",
            "all bounded fit attempts failed",
            evaluations=budgeted.evaluations,
            attempts=attempts,
            raw_result=raw,
        )
    return BoundedFitResult(
        status="fitted",
        reason_code=None,
        parameters=raw.best_parameters,
        objective=raw.best_objective,
        evaluations=budgeted.evaluations,
        attempts=attempts,
        raw_result=raw,
        message=f"{raw.successful_attempts} successful attempts",
    )


class _RecorderContext(Protocol):
    likelihood: ExperimentalLikelihoodContext


class _Recorder(Protocol):
    context: _RecorderContext


class _ExperimentalAdapter(Protocol):
    software_debug_only: bool
    recorder: _Recorder

    def objective(self, log_parameters: FloatArray) -> float: ...


def _experimental_gate(adapter: _ExperimentalAdapter) -> str | None:
    if not adapter.software_debug_only:
        return "scientific_authorization_unavailable"
    likelihood = adapter.recorder.context.likelihood
    if not likelihood.data_and_instrument_approved_for_scientific_use:
        return "data_or_instrument_not_approved"
    if likelihood.count_variance_counts2 is None or not likelihood.count_variance_provider_id:
        return "count_variance_provider_missing"
    provider = likelihood.calibration_covariance_provider
    if provider is None:
        return "calibration_covariance_provider_missing"
    if isinstance(provider, StaticFullCalibrationCovarianceProvider):
        return "static_covariance_for_continuous_fit"
    if not provider.approved_for_scientific_use:
        return "calibration_covariance_not_approved"
    return None


def fit_bounded_experimental(
    adapter: _ExperimentalAdapter,
    spec: BoundedFitSpec,
) -> BoundedFitResult:
    """Run a debug-only bounded objective built on the experimental trial recorder."""

    reason = _experimental_gate(adapter)
    if reason is not None:
        return _blocked(reason, "experimental bounded fit gate rejected the request")
    budgeted = _BudgetedModel(adapter.objective, spec.max_evaluations)
    attempts: list[BoundedFitAttempt] = []
    best: OptimizeResult | None = None
    for start_index, initial in enumerate(spec.initial_points):
        start = np.array(initial, dtype=np.float64)
        evaluations_before = budgeted.evaluations
        try:
            raw = minimize(
                budgeted,
                start,
                method="L-BFGS-B",
                bounds=tuple(zip(spec.bounds[0], spec.bounds[1], strict=True)),
                options={"maxiter": spec.max_evaluations},
            )
            success = bool(raw.success and np.isfinite(raw.fun))
            attempts.append(
                BoundedFitAttempt(
                    start_index=start_index,
                    initial_parameters=start,
                    status="success" if success else "optimizer_failed",
                    objective=float(raw.fun) if success else None,
                    evaluations=budgeted.evaluations - evaluations_before,
                    message=str(raw.message),
                )
            )
            if success and (best is None or float(raw.fun) < float(best.fun)):
                best = raw
        except _BudgetExceeded:
            attempts.append(
                BoundedFitAttempt(
                    start_index=start_index,
                    initial_parameters=start,
                    status="exception",
                    objective=None,
                    evaluations=budgeted.evaluations - evaluations_before,
                    message="maximum model evaluations exceeded",
                    error_type=_BudgetExceeded.__name__,
                )
            )
            break
        except Exception as error:  # noqa: BLE001 - preserve every failed start.
            attempts.append(
                BoundedFitAttempt(
                    start_index=start_index,
                    initial_parameters=start,
                    status="exception",
                    objective=None,
                    evaluations=budgeted.evaluations - evaluations_before,
                    message=str(error),
                    error_type=type(error).__name__,
                )
            )
    retained = tuple(attempts)
    if budgeted.exceeded:
        return _blocked(
            "fit_budget_exhausted",
            "maximum objective evaluations exceeded",
            evaluations=budgeted.evaluations,
            attempts=retained,
            raw_result=best,
        )
    if best is None:
        return _blocked(
            "optimizer_failed",
            "all experimental bounded fit attempts failed",
            evaluations=budgeted.evaluations,
            attempts=retained,
        )
    return BoundedFitResult(
        status="fitted",
        reason_code=None,
        parameters=np.asarray(best.x, dtype=np.float64),
        objective=float(best.fun),
        evaluations=budgeted.evaluations,
        attempts=retained,
        raw_result=best,
        message=str(best.message),
    )
