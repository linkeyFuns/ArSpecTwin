"""Audited multi-start wrappers for WLS and Gaussian-prior MAP fits."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.infer.map import GaussianPrior, MapResult, fit_map
from arspectwin.infer.wls import FitResult, ForwardModel, fit_wls

FloatArray = NDArray[np.float64]
FitRunner = Callable[[FloatArray], FitResult | MapResult]
Objective = Callable[[FitResult | MapResult], float]


class OptimizationAttemptStatus(StrEnum):
    SUCCESS = "success"
    OPTIMIZER_FAILED = "optimizer_failed"
    EXCEPTION = "exception"


@dataclass(frozen=True)
class OptimizationAttempt:
    attempt_index: int
    initial_parameters: FloatArray
    status: OptimizationAttemptStatus
    parameters: FloatArray | None
    objective: float | None
    message: str
    evaluations: int | None
    active_bounds: NDArray[np.int8] | None
    error_type: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class MultiStartResult:
    objective_name: str
    attempts: tuple[OptimizationAttempt, ...]
    successful_attempts: int
    best_attempt_index: int | None
    best_parameters: FloatArray | None
    best_objective: float | None
    best_solution_on_boundary: bool
    maximum_scaled_solution_separation: float | None
    inconsistent_solutions: bool
    relative_solution_tolerance: float


def _validated_starts_and_scales(
    initial_points: ArrayLike,
    parameter_scales: ArrayLike,
    relative_solution_tolerance: float,
) -> tuple[FloatArray, FloatArray]:
    starts = np.asarray(initial_points, dtype=np.float64)
    scales = np.asarray(parameter_scales, dtype=np.float64)
    if starts.ndim != 2 or starts.shape[0] == 0 or starts.shape[1] == 0:
        raise ValueError("initial_points must be a non-empty two-dimensional array")
    if not np.all(np.isfinite(starts)):
        raise ValueError("initial_points must be finite")
    if scales.shape != (starts.shape[1],) or not np.all(np.isfinite(scales)):
        raise ValueError("parameter_scales must match the finite parameter dimension")
    if np.any(scales <= 0.0):
        raise ValueError("parameter_scales must be positive")
    if (
        not np.isfinite(relative_solution_tolerance)
        or relative_solution_tolerance <= 0.0
    ):
        raise ValueError("relative solution tolerance must be positive and finite")
    return starts, scales


def _run_multistart(
    starts: FloatArray,
    scales: FloatArray,
    *,
    runner: FitRunner,
    objective: Objective,
    objective_name: str,
    relative_solution_tolerance: float,
) -> MultiStartResult:
    attempts: list[OptimizationAttempt] = []
    for attempt_index, initial in enumerate(starts):
        try:
            result = runner(initial.copy())
            value = float(objective(result))
            attempt_succeeded = bool(result.success and np.isfinite(value))
            attempts.append(
                OptimizationAttempt(
                    attempt_index=attempt_index,
                    initial_parameters=initial.copy(),
                    status=(
                        OptimizationAttemptStatus.SUCCESS
                        if attempt_succeeded
                        else OptimizationAttemptStatus.OPTIMIZER_FAILED
                    ),
                    parameters=result.parameters.copy(),
                    objective=value if np.isfinite(value) else None,
                    message=result.message,
                    evaluations=result.evaluations,
                    active_bounds=result.active_bounds.copy(),
                )
            )
        except Exception as error:  # noqa: BLE001 - failed attempts are preserved by contract.
            attempts.append(
                OptimizationAttempt(
                    attempt_index=attempt_index,
                    initial_parameters=initial.copy(),
                    status=OptimizationAttemptStatus.EXCEPTION,
                    parameters=None,
                    objective=None,
                    message="fit attempt raised an exception",
                    evaluations=None,
                    active_bounds=None,
                    error_type=type(error).__name__,
                    error_message=str(error),
                )
            )

    successful_attempts = [
        attempt for attempt in attempts if attempt.status is OptimizationAttemptStatus.SUCCESS
    ]
    if not successful_attempts:
        return MultiStartResult(
            objective_name=objective_name,
            attempts=tuple(attempts),
            successful_attempts=0,
            best_attempt_index=None,
            best_parameters=None,
            best_objective=None,
            best_solution_on_boundary=False,
            maximum_scaled_solution_separation=None,
            inconsistent_solutions=False,
            relative_solution_tolerance=relative_solution_tolerance,
        )
    best = min(
        successful_attempts,
        key=lambda attempt: float("inf") if attempt.objective is None else attempt.objective,
    )
    solutions = [
        attempt.parameters
        for attempt in successful_attempts
        if attempt.parameters is not None
    ]
    maximum_separation = 0.0
    for left_index, left in enumerate(solutions):
        for right in solutions[left_index + 1 :]:
            maximum_separation = max(
                maximum_separation,
                float(np.max(np.abs(left - right) / scales)),
            )
    assert best.parameters is not None
    assert best.objective is not None
    assert best.active_bounds is not None
    return MultiStartResult(
        objective_name=objective_name,
        attempts=tuple(attempts),
        successful_attempts=len(successful_attempts),
        best_attempt_index=best.attempt_index,
        best_parameters=best.parameters.copy(),
        best_objective=best.objective,
        best_solution_on_boundary=bool(np.any(best.active_bounds != 0)),
        maximum_scaled_solution_separation=maximum_separation,
        inconsistent_solutions=maximum_separation > relative_solution_tolerance,
        relative_solution_tolerance=relative_solution_tolerance,
    )


def fit_wls_multistart(
    observation: ArrayLike,
    standard_deviation: ArrayLike,
    model: ForwardModel,
    *,
    initial_points: ArrayLike,
    parameter_scales: ArrayLike,
    bounds: tuple[ArrayLike, ArrayLike] = (-np.inf, np.inf),
    relative_solution_tolerance: float = 1e-4,
) -> MultiStartResult:
    """Run WLS from every supplied initial point and preserve all outcomes."""

    starts, scales = _validated_starts_and_scales(
        initial_points, parameter_scales, relative_solution_tolerance
    )
    return _run_multistart(
        starts,
        scales,
        runner=lambda initial: fit_wls(
            observation,
            standard_deviation,
            model,
            initial,
            bounds,
        ),
        objective=lambda result: result.chi_square
        if isinstance(result, FitResult)
        else float("nan"),
        objective_name="chi_square",
        relative_solution_tolerance=relative_solution_tolerance,
    )


def fit_map_multistart(
    observation: ArrayLike,
    standard_deviation: ArrayLike,
    model: ForwardModel,
    prior: GaussianPrior,
    *,
    initial_points: ArrayLike,
    parameter_scales: ArrayLike,
    bounds: tuple[ArrayLike, ArrayLike] = (-np.inf, np.inf),
    relative_solution_tolerance: float = 1e-4,
) -> MultiStartResult:
    """Run Gaussian-prior MAP from every supplied initial point and preserve all outcomes."""

    starts, scales = _validated_starts_and_scales(
        initial_points, parameter_scales, relative_solution_tolerance
    )
    return _run_multistart(
        starts,
        scales,
        runner=lambda initial: fit_map(
            observation,
            standard_deviation,
            model,
            prior,
            initial,
            bounds,
        ),
        objective=lambda result: result.negative_log_posterior_up_to_constant
        if isinstance(result, MapResult)
        else float("nan"),
        objective_name="negative_log_posterior_up_to_constant",
        relative_solution_tolerance=relative_solution_tolerance,
    )
