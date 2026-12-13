"""Scene-level local sensitivity, SVD, and Fisher identifiability diagnostics (V06-05).

Reuses ``arspectwin.identifiability.local`` (finite-difference Jacobian, standardized
sensitivity, SVD, and Fisher diagnostics) directly on ``BoundInferenceProblem``.
Explicitly separates data-only Fisher/SVD rank from prior-regularized MAP precision,
handles parameter boundaries without stepping out of bounds, handles underdetermined
``m < p`` systems accurately, and stores the exact whitening operator for downstream
linear error propagation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from arspectwin.identifiability.local import (
    FisherDiagnostics,
    SvdDiagnostics,
    fisher_diagnostics,
    standardized_sensitivity,
    svd_diagnostics,
)
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    ParameterTransform,
    transform_physical_derivative,
)

FloatArray = NDArray[np.float64]

LOCALITY_CAVEAT = (
    "Fisher information and SVD describe ONLY local sensitivity around the evaluation point "
    "under the stated forward model and statistical noise assumptions. Local full rank does "
    "NOT establish global parameter uniqueness or model correctness."
)


@dataclass(frozen=True)
class LocalIdentifiabilityReport:
    """Local Jacobian, SVD, data-only vs posterior Fisher, correlation, and coupling diagnostics."""

    problem_id: str
    forward_model_id: str
    observation_id: str
    observation_kind: str
    likelihood: str
    parameter_names: tuple[str, ...]
    parameter_units: tuple[str, ...]
    parameter_transforms: tuple[ParameterTransform, ...]
    evaluation_point_physical: dict[str, float]
    evaluation_point_transformed: FloatArray
    jacobian_raw: FloatArray
    weighted_jacobian: FloatArray
    standardized_jacobian: FloatArray
    whitening_cholesky: FloatArray | None
    whitening_sigma_diag: FloatArray | None
    includes_prior: bool
    data_svd: SvdDiagnostics
    data_fisher: FisherDiagnostics
    data_effective_rank: int
    is_data_locally_full_rank: bool
    data_local_std_physical_delta: dict[str, float] | None
    svd: SvdDiagnostics
    fisher: FisherDiagnostics
    effective_rank: int
    is_locally_full_rank: bool
    condition_number: float
    weakest_direction: dict[str, float]
    strong_correlations: tuple[tuple[str, str, float], ...]
    local_std_transformed: FloatArray | None
    local_std_physical_delta: dict[str, float] | None
    locality_caveat: str = LOCALITY_CAVEAT


def _bounded_finite_difference_jacobian(
    bound: BoundInferenceProblem,
    theta: FloatArray,
    *,
    lower: FloatArray,
    upper: FloatArray,
    relative_steps: float,
) -> tuple[FloatArray, FloatArray]:
    """Compute Jacobian inside [lower, upper], falling back to one-sided differences at bounds."""
    if not math.isfinite(relative_steps) or relative_steps <= 0.0:
        raise ValueError("relative_steps must be positive and finite")
    base = bound.predict_valid_from_transformed(theta)
    jacobian = np.empty((base.size, theta.size), dtype=np.float64)
    for index in range(theta.size):
        lo_j = float(lower[index])
        hi_j = float(upper[index])
        span = hi_j - lo_j
        if span <= 0.0:
            raise ValueError("parameter bounds must have strictly positive width")
        step = min(relative_steps * max(abs(float(theta[index])), 1.0), 0.25 * span)
        room_up = hi_j - float(theta[index])
        room_down = float(theta[index]) - lo_j
        if room_up >= step and room_down >= step:
            plus = theta.copy()
            minus = theta.copy()
            plus[index] += step
            minus[index] -= step
            jacobian[:, index] = (
                bound.predict_valid_from_transformed(plus)
                - bound.predict_valid_from_transformed(minus)
            ) / (2.0 * step)
        elif room_up >= room_down and room_up > 0.0:
            h = min(step, room_up)
            plus = theta.copy()
            plus[index] += h
            jacobian[:, index] = (bound.predict_valid_from_transformed(plus) - base) / h
        elif room_down > 0.0:
            h = min(step, room_down)
            minus = theta.copy()
            minus[index] -= h
            jacobian[:, index] = (base - bound.predict_valid_from_transformed(minus)) / h
        else:
            raise ValueError("parameter evaluation point cannot be perturbed inside bounds")
    return base, jacobian


def _weighted_jacobian(
    bound: BoundInferenceProblem,
    jacobian_raw: FloatArray,
    predicted_valid: FloatArray,
) -> tuple[FloatArray, FloatArray, FloatArray | None, FloatArray | None]:
    """Apply statistical noise whitening and return (J_w, obs_sigma, chol_L, sigma_diag)."""
    obs = bound.observation
    mask = obs.valid_mask
    like = bound.problem.likelihood
    if like in ("poisson_mle", "poisson_map"):
        if np.any(predicted_valid <= 0.0) or not np.all(np.isfinite(predicted_valid)):
            raise ValueError("Poisson Fisher information requires strictly positive predictions")
        sigma = np.sqrt(predicted_valid)
        j_w = np.asarray(jacobian_raw / sigma[:, np.newaxis], dtype=np.float64)
        return j_w, sigma, None, sigma

    cov = obs.valid_covariance()
    if cov is not None:
        chol = np.linalg.cholesky(cov)
        whitened = np.linalg.solve(chol, jacobian_raw)
        sigma_diag = np.sqrt(np.diag(cov))
        return (
            np.asarray(whitened, dtype=np.float64),
            np.asarray(sigma_diag, dtype=np.float64),
            np.asarray(chol, dtype=np.float64),
            None,
        )

    assert obs.variance is not None
    sigma = np.sqrt(np.asarray(obs.variance[mask], dtype=np.float64))
    j_w = np.asarray(jacobian_raw / sigma[:, np.newaxis], dtype=np.float64)
    return j_w, sigma, None, sigma


def _delta_std_physical(
    bound: BoundInferenceProblem,
    theta: FloatArray,
    std_transformed: FloatArray | None,
) -> dict[str, float] | None:
    if std_transformed is None:
        return None
    out: dict[str, float] = {}
    for p, z_val, std_z in zip(bound.problem.free_parameters, theta, std_transformed, strict=True):
        deriv = abs(transform_physical_derivative(float(z_val), p.transform))
        out[p.name] = float(deriv * float(std_z))
    return out


def analyze_local_identifiability(
    bound: BoundInferenceProblem,
    *,
    evaluation_physical: dict[str, float] | None = None,
    relative_steps: float = 1e-4,
    relative_threshold: float = 1e-8,
    strong_correlation_threshold: float = 0.90,
) -> LocalIdentifiabilityReport:
    """Evaluate local Jacobian, SVD, data-only & posterior Fisher, correlations, and coupling."""
    if not math.isfinite(strong_correlation_threshold) or not (
        0.0 < strong_correlation_threshold < 1.0
    ):
        raise ValueError("strong_correlation_threshold must lie in (0, 1)")

    problem = bound.problem
    free = problem.free_parameters
    n_params = len(free)
    names = tuple(p.name for p in free)
    units = tuple(p.unit for p in free)
    transforms = tuple(p.transform for p in free)
    scales = np.array([p.scale for p in free], dtype=np.float64)
    lower, upper = problem.to_bounded_fit_spec().bounds

    if evaluation_physical is None:
        phys_vec = np.array([p.value for p in free], dtype=np.float64)
    else:
        missing = [p.name for p in free if p.name not in evaluation_physical]
        if missing:
            raise ValueError(f"evaluation_physical missing free parameter(s): {missing}")
        phys_vec = np.array([float(evaluation_physical[p.name]) for p in free], dtype=np.float64)

    theta = problem.encode_physical(phys_vec)
    if np.any(theta < lower) or np.any(theta > upper):
        raise ValueError("evaluation_physical lies outside parameter bounds")

    predicted_base, jac_raw = _bounded_finite_difference_jacobian(
        bound, theta, lower=lower, upper=upper, relative_steps=relative_steps
    )
    weighted_jac, obs_sigma, chol_l, sigma_diag = _weighted_jacobian(
        bound, jac_raw, predicted_base
    )
    std_jac = standardized_sensitivity(jac_raw, scales, obs_sigma)

    # Always compute data-only Fisher/SVD so MAP priors never mask data non-identifiability.
    data_svd = svd_diagnostics(weighted_jac, relative_threshold=relative_threshold)
    data_fisher = fisher_diagnostics(weighted_jac, relative_threshold=relative_threshold)
    data_full_rank = data_fisher.numerical_rank == n_params
    data_std_phys = _delta_std_physical(
        bound, theta, data_fisher.parameter_standard_deviations if data_full_rank else None
    )

    includes_prior = False
    fisher_matrix_input = weighted_jac
    if problem.likelihood in ("gaussian_map", "poisson_map"):
        prior = problem.gaussian_prior()
        if prior is not None:
            includes_prior = True
            prior_jac = np.diag(1.0 / prior.standard_deviation)
            fisher_matrix_input = np.vstack((weighted_jac, prior_jac))

    svd = svd_diagnostics(fisher_matrix_input, relative_threshold=relative_threshold)
    fisher = fisher_diagnostics(fisher_matrix_input, relative_threshold=relative_threshold)
    is_full_rank = fisher.numerical_rank == n_params
    condition = float(fisher.condition_number) if is_full_rank else float("inf")

    # For underdetermined systems (rows < n_params), full_matrices=True yields a true null vector.
    if fisher_matrix_input.shape[0] < n_params:
        _, _, vt_full = np.linalg.svd(fisher_matrix_input, full_matrices=True)
        weakest_vec = np.asarray(vt_full[-1], dtype=np.float64)
    else:
        weakest_vec = svd.right_singular_vectors[-1]
    weakest_dir = {name: float(val) for name, val in zip(names, weakest_vec, strict=True)}

    strong_pairs: list[tuple[str, str, float]] = []
    if fisher.correlation_matrix is not None:
        for i in range(n_params):
            for j in range(i + 1, n_params):
                corr = float(fisher.correlation_matrix[i, j])
                if abs(corr) >= strong_correlation_threshold:
                    strong_pairs.append((names[i], names[j], corr))

    local_std_phys = _delta_std_physical(
        bound, theta, fisher.parameter_standard_deviations if is_full_rank else None
    )
    eval_phys_map = {p.name: float(v) for p, v in zip(free, phys_vec, strict=True)}
    return LocalIdentifiabilityReport(
        problem_id=problem.problem_id,
        forward_model_id=problem.forward_model.model_id,
        observation_id=bound.observation.observation_id,
        observation_kind=bound.observation.observation_kind,
        likelihood=problem.likelihood,
        parameter_names=names,
        parameter_units=units,
        parameter_transforms=transforms,
        evaluation_point_physical=eval_phys_map,
        evaluation_point_transformed=theta,
        jacobian_raw=jac_raw,
        weighted_jacobian=weighted_jac,
        standardized_jacobian=std_jac,
        whitening_cholesky=chol_l,
        whitening_sigma_diag=sigma_diag,
        includes_prior=includes_prior,
        data_svd=data_svd,
        data_fisher=data_fisher,
        data_effective_rank=data_fisher.numerical_rank,
        is_data_locally_full_rank=data_full_rank,
        data_local_std_physical_delta=data_std_phys,
        svd=svd,
        fisher=fisher,
        effective_rank=fisher.numerical_rank,
        is_locally_full_rank=is_full_rank,
        condition_number=condition,
        weakest_direction=weakest_dir,
        strong_correlations=tuple(strong_pairs),
        local_std_transformed=fisher.parameter_standard_deviations if is_full_rank else None,
        local_std_physical_delta=local_std_phys,
    )
