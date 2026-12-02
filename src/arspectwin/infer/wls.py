"""Weighted least-squares reference inference."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import least_squares

FloatArray = NDArray[np.float64]
ForwardModel = Callable[[FloatArray], ArrayLike]


@dataclass(frozen=True)
class FitResult:
    parameters: FloatArray
    covariance: FloatArray | None
    weighted_residuals: FloatArray
    chi_square: float
    reduced_chi_square: float | None
    success: bool
    message: str
    evaluations: int
    active_bounds: NDArray[np.int8]


def fit_wls(
    observation: ArrayLike,
    standard_deviation: ArrayLike,
    model: ForwardModel,
    initial: ArrayLike,
    bounds: tuple[ArrayLike, ArrayLike] = (-np.inf, np.inf),
) -> FitResult:
    """Fit a forward model using independent Gaussian measurement uncertainties."""

    observed = np.asarray(observation, dtype=np.float64)
    sigma = np.asarray(standard_deviation, dtype=np.float64)
    initial_value = np.asarray(initial, dtype=np.float64)
    if observed.ndim != 1 or sigma.shape != observed.shape:
        raise ValueError("observation and standard deviation must be matching 1-D arrays")
    if initial_value.ndim != 1 or initial_value.size == 0:
        raise ValueError("initial parameters must be a non-empty 1-D array")
    if not np.all(np.isfinite(observed)) or not np.all(np.isfinite(sigma)):
        raise ValueError("observation and standard deviation must be finite")
    if np.any(sigma <= 0.0):
        raise ValueError("standard deviations must be positive")

    def residual(parameters: FloatArray) -> FloatArray:
        predicted = np.asarray(model(parameters), dtype=np.float64)
        if predicted.shape != observed.shape or not np.all(np.isfinite(predicted)):
            raise ValueError("forward model returned an invalid prediction")
        return np.asarray((predicted - observed) / sigma, dtype=np.float64)

    optimized = least_squares(residual, initial_value, bounds=bounds)
    weighted_residuals = np.asarray(optimized.fun, dtype=np.float64)
    chi_square = float(weighted_residuals @ weighted_residuals)
    degrees_of_freedom = observed.size - initial_value.size
    reduced = chi_square / degrees_of_freedom if degrees_of_freedom > 0 else None

    covariance: FloatArray | None = None
    if optimized.jac.shape[0] >= optimized.jac.shape[1]:
        information = optimized.jac.T @ optimized.jac
        if np.linalg.matrix_rank(information) == information.shape[0]:
            covariance = np.asarray(np.linalg.inv(information), dtype=np.float64)
            if reduced is not None:
                covariance *= reduced

    return FitResult(
        parameters=np.asarray(optimized.x, dtype=np.float64),
        covariance=covariance,
        weighted_residuals=weighted_residuals,
        chi_square=chi_square,
        reduced_chi_square=reduced,
        success=bool(optimized.success),
        message=str(optimized.message),
        evaluations=int(optimized.nfev),
        active_bounds=np.asarray(optimized.active_mask, dtype=np.int8),
    )

