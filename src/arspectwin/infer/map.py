"""Gaussian-prior maximum-a-posteriori reference inference."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import least_squares

FloatArray = NDArray[np.float64]
ForwardModel = Callable[[FloatArray], ArrayLike]


@dataclass(frozen=True)
class GaussianPrior:
    mean: FloatArray
    standard_deviation: FloatArray

    def __post_init__(self) -> None:
        mean = np.asarray(self.mean, dtype=np.float64)
        sigma = np.asarray(self.standard_deviation, dtype=np.float64)
        if mean.ndim != 1 or sigma.shape != mean.shape or mean.size == 0:
            raise ValueError("prior arrays must be matching, non-empty, and one-dimensional")
        if not np.all(np.isfinite(mean)) or not np.all(np.isfinite(sigma)) or np.any(sigma <= 0.0):
            raise ValueError("prior values must be finite and standard deviations positive")
        object.__setattr__(self, "mean", mean)
        object.__setattr__(self, "standard_deviation", sigma)


@dataclass(frozen=True)
class MapResult:
    parameters: FloatArray
    covariance: FloatArray | None
    data_chi_square: float
    prior_chi_square: float
    negative_log_posterior_up_to_constant: float
    success: bool
    message: str
    evaluations: int
    active_bounds: NDArray[np.int8]


def fit_map(
    observation: ArrayLike,
    standard_deviation: ArrayLike,
    model: ForwardModel,
    prior: GaussianPrior,
    initial: ArrayLike,
    bounds: tuple[ArrayLike, ArrayLike] = (-np.inf, np.inf),
) -> MapResult:
    """Fit independent Gaussian data and parameter priors with a least-squares MAP solve."""

    observed = np.asarray(observation, dtype=np.float64)
    sigma = np.asarray(standard_deviation, dtype=np.float64)
    initial_value = np.asarray(initial, dtype=np.float64)
    if observed.ndim != 1 or sigma.shape != observed.shape:
        raise ValueError("observation and standard deviation must be matching 1-D arrays")
    if initial_value.shape != prior.mean.shape:
        raise ValueError("initial parameters must match the prior")
    if not np.all(np.isfinite(observed)) or not np.all(np.isfinite(sigma)) or np.any(sigma <= 0.0):
        raise ValueError("observations must be finite and standard deviations positive")

    def residual(parameters: FloatArray) -> FloatArray:
        prediction = np.asarray(model(parameters), dtype=np.float64)
        if prediction.shape != observed.shape or not np.all(np.isfinite(prediction)):
            raise ValueError("forward model returned an invalid prediction")
        data_residual = (prediction - observed) / sigma
        prior_residual = (parameters - prior.mean) / prior.standard_deviation
        return np.asarray(np.concatenate((data_residual, prior_residual)), dtype=np.float64)

    optimized = least_squares(residual, initial_value, bounds=bounds)
    data_residual = (np.asarray(model(optimized.x), dtype=np.float64) - observed) / sigma
    prior_residual = (optimized.x - prior.mean) / prior.standard_deviation
    data_chi_square = float(data_residual @ data_residual)
    prior_chi_square = float(prior_residual @ prior_residual)
    information = optimized.jac.T @ optimized.jac
    covariance = (
        np.asarray(np.linalg.inv(information), dtype=np.float64)
        if np.linalg.matrix_rank(information) == information.shape[0]
        else None
    )
    return MapResult(
        parameters=np.asarray(optimized.x, dtype=np.float64),
        covariance=covariance,
        data_chi_square=data_chi_square,
        prior_chi_square=prior_chi_square,
        negative_log_posterior_up_to_constant=0.5 * (data_chi_square + prior_chi_square),
        success=bool(optimized.success),
        message=str(optimized.message),
        evaluations=int(optimized.nfev),
        active_bounds=np.asarray(optimized.active_mask, dtype=np.int8),
    )

