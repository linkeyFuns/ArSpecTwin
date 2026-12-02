"""Profile-likelihood calculations for weighted least squares."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import least_squares

FloatArray = NDArray[np.float64]
ForwardModel = Callable[[FloatArray], ArrayLike]


@dataclass(frozen=True)
class ProfileResult:
    parameter_index: int
    parameter_values: FloatArray
    chi_square: FloatArray
    fitted_parameters: FloatArray
    success: NDArray[np.bool_]


def profile_wls(
    observation: ArrayLike,
    standard_deviation: ArrayLike,
    model: ForwardModel,
    reference_parameters: ArrayLike,
    *,
    parameter_index: int,
    grid: ArrayLike,
    bounds: tuple[ArrayLike, ArrayLike] = (-np.inf, np.inf),
) -> ProfileResult:
    """Fix one parameter on a grid and re-optimize all remaining parameters."""

    observed = np.asarray(observation, dtype=np.float64)
    sigma = np.asarray(standard_deviation, dtype=np.float64)
    reference = np.asarray(reference_parameters, dtype=np.float64)
    fixed_values = np.asarray(grid, dtype=np.float64)
    if observed.ndim != 1 or sigma.shape != observed.shape or np.any(sigma <= 0.0):
        raise ValueError("observation and positive standard deviations must be matching 1-D arrays")
    if reference.ndim != 1 or reference.size == 0 or not np.all(np.isfinite(reference)):
        raise ValueError("reference parameters must be a non-empty finite 1-D array")
    if parameter_index < 0 or parameter_index >= reference.size:
        raise ValueError("parameter index is outside the parameter vector")
    if fixed_values.ndim != 1 or fixed_values.size == 0 or not np.all(np.isfinite(fixed_values)):
        raise ValueError("profile grid must be a non-empty finite 1-D array")
    lower = np.broadcast_to(np.asarray(bounds[0], dtype=np.float64), reference.shape)
    upper = np.broadcast_to(np.asarray(bounds[1], dtype=np.float64), reference.shape)
    if np.any(lower >= upper):
        raise ValueError("profile bounds must be strictly increasing")
    if np.any((fixed_values < lower[parameter_index]) | (fixed_values > upper[parameter_index])):
        raise ValueError("profile grid lies outside parameter bounds")

    free_mask = np.ones(reference.size, dtype=np.bool_)
    free_mask[parameter_index] = False
    fitted = np.empty((fixed_values.size, reference.size), dtype=np.float64)
    objective = np.empty(fixed_values.size, dtype=np.float64)
    success = np.empty(fixed_values.size, dtype=np.bool_)
    warm_start = reference[free_mask].copy()

    for grid_index, fixed in enumerate(fixed_values):
        def residual(
            free_parameters: FloatArray,
            fixed_value: float = float(fixed),
        ) -> FloatArray:
            parameters = reference.copy()
            parameters[parameter_index] = fixed_value
            parameters[free_mask] = free_parameters
            prediction = np.asarray(model(parameters), dtype=np.float64)
            if prediction.shape != observed.shape or not np.all(np.isfinite(prediction)):
                raise ValueError("forward model returned an invalid prediction")
            return np.asarray((prediction - observed) / sigma, dtype=np.float64)

        if warm_start.size:
            optimized = least_squares(
                residual,
                warm_start,
                bounds=(lower[free_mask], upper[free_mask]),
            )
            warm_start = np.asarray(optimized.x, dtype=np.float64)
            residual_value = np.asarray(optimized.fun, dtype=np.float64)
            success[grid_index] = bool(optimized.success)
        else:
            residual_value = residual(np.empty(0, dtype=np.float64))
            success[grid_index] = True
        parameters = reference.copy()
        parameters[parameter_index] = fixed
        parameters[free_mask] = warm_start
        fitted[grid_index] = parameters
        objective[grid_index] = residual_value @ residual_value

    return ProfileResult(
        parameter_index=parameter_index,
        parameter_values=fixed_values,
        chi_square=objective,
        fitted_parameters=fitted,
        success=success,
    )
