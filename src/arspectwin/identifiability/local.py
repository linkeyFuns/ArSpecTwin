"""Local numerical identifiability diagnostics for deterministic forward models."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

FloatArray = NDArray[np.float64]
ForwardModel = Callable[[FloatArray], ArrayLike]


@dataclass(frozen=True)
class SvdDiagnostics:
    singular_values: FloatArray
    right_singular_vectors: FloatArray
    numerical_rank: int
    condition_number: float
    relative_threshold: float


@dataclass(frozen=True)
class FisherDiagnostics:
    information_matrix: FloatArray
    covariance: FloatArray | None
    parameter_standard_deviations: FloatArray | None
    correlation_matrix: FloatArray | None
    singular_values: FloatArray
    numerical_rank: int
    condition_number: float
    relative_threshold: float


def finite_difference_jacobian(
    model: ForwardModel,
    parameters: ArrayLike,
    relative_steps: ArrayLike | float = 1e-5,
) -> FloatArray:
    """Compute a central-difference Jacobian with explicit parameter-relative steps."""

    point = np.asarray(parameters, dtype=np.float64)
    steps = np.asarray(relative_steps, dtype=np.float64)
    if point.ndim != 1 or point.size == 0 or not np.all(np.isfinite(point)):
        raise ValueError("parameters must be a non-empty finite 1-D array")
    try:
        relative = np.broadcast_to(steps, point.shape)
    except ValueError as error:
        raise ValueError("relative steps do not match the parameters") from error
    if not np.all(np.isfinite(relative)) or np.any(relative <= 0.0):
        raise ValueError("relative steps must be positive and finite")
    base = np.asarray(model(point), dtype=np.float64)
    if base.ndim != 1 or not np.all(np.isfinite(base)):
        raise ValueError("forward model must return a finite 1-D array")

    jacobian = np.empty((base.size, point.size), dtype=np.float64)
    for index in range(point.size):
        step = relative[index] * max(abs(point[index]), 1.0)
        plus = point.copy()
        minus = point.copy()
        plus[index] += step
        minus[index] -= step
        forward = np.asarray(model(plus), dtype=np.float64)
        backward = np.asarray(model(minus), dtype=np.float64)
        if forward.shape != base.shape or backward.shape != base.shape:
            raise ValueError("forward model output shape changed during differentiation")
        jacobian[:, index] = (forward - backward) / (2.0 * step)
    return jacobian


def standardized_sensitivity(
    jacobian: ArrayLike,
    parameter_scales: ArrayLike,
    observation_scales: ArrayLike,
) -> FloatArray:
    """Scale Jacobian columns by parameters and rows by observation uncertainty/scale."""

    matrix = np.asarray(jacobian, dtype=np.float64)
    parameter = np.asarray(parameter_scales, dtype=np.float64)
    observation = np.asarray(observation_scales, dtype=np.float64)
    if matrix.ndim != 2:
        raise ValueError("jacobian must be two-dimensional")
    if parameter.shape != (matrix.shape[1],) or observation.shape != (matrix.shape[0],):
        raise ValueError("scale arrays do not match the Jacobian")
    if np.any(parameter <= 0.0) or np.any(observation <= 0.0):
        raise ValueError("all scales must be positive")
    return np.asarray(matrix * parameter[np.newaxis, :] / observation[:, np.newaxis])


def svd_diagnostics(
    weighted_jacobian: ArrayLike,
    *,
    relative_threshold: float = 1e-10,
) -> SvdDiagnostics:
    """Return singular directions and a thresholded local numerical rank."""

    matrix = np.asarray(weighted_jacobian, dtype=np.float64)
    if matrix.ndim != 2 or matrix.size == 0 or not np.all(np.isfinite(matrix)):
        raise ValueError("weighted Jacobian must be a finite non-empty matrix")
    if relative_threshold <= 0.0 or relative_threshold >= 1.0:
        raise ValueError("relative threshold must lie between zero and one")
    _, singular_values, right = np.linalg.svd(matrix, full_matrices=False)
    threshold = relative_threshold * singular_values[0]
    rank = int(np.count_nonzero(singular_values > threshold))
    condition = (
        float(singular_values[0] / singular_values[-1])
        if singular_values[-1] > threshold
        else float("inf")
    )
    return SvdDiagnostics(
        singular_values=np.asarray(singular_values, dtype=np.float64),
        right_singular_vectors=np.asarray(right, dtype=np.float64),
        numerical_rank=rank,
        condition_number=condition,
        relative_threshold=relative_threshold,
    )


def fisher_diagnostics(
    weighted_jacobian: ArrayLike,
    *,
    relative_threshold: float = 1e-10,
) -> FisherDiagnostics:
    """Return local Fisher information and full-rank Gaussian covariance diagnostics.

    The input Jacobian must already be divided row-wise by observation standard deviations.
    Rank-deficient inputs return ``None`` uncertainty fields rather than a finite pseudoinverse.
    """

    matrix = np.asarray(weighted_jacobian, dtype=np.float64)
    svd = svd_diagnostics(matrix, relative_threshold=relative_threshold)
    information = np.asarray(matrix.T @ matrix, dtype=np.float64)
    parameter_count = matrix.shape[1]
    if svd.numerical_rank < parameter_count:
        return FisherDiagnostics(
            information_matrix=information,
            covariance=None,
            parameter_standard_deviations=None,
            correlation_matrix=None,
            singular_values=svd.singular_values,
            numerical_rank=svd.numerical_rank,
            condition_number=svd.condition_number,
            relative_threshold=relative_threshold,
        )
    inverse_singular_square = np.diag(1.0 / (svd.singular_values**2))
    covariance = np.asarray(
        svd.right_singular_vectors.T
        @ inverse_singular_square
        @ svd.right_singular_vectors,
        dtype=np.float64,
    )
    standard_deviations = np.asarray(
        np.sqrt(np.maximum(np.diag(covariance), 0.0)),
        dtype=np.float64,
    )
    normalization = np.outer(standard_deviations, standard_deviations)
    correlation = np.asarray(covariance / normalization, dtype=np.float64)
    return FisherDiagnostics(
        information_matrix=information,
        covariance=covariance,
        parameter_standard_deviations=standard_deviations,
        correlation_matrix=correlation,
        singular_values=svd.singular_values,
        numerical_rank=svd.numerical_rank,
        condition_number=svd.condition_number,
        relative_threshold=relative_threshold,
    )
