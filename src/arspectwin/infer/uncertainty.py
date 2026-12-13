"""Separable scientific uncertainty accounting and propagation (V06-06).

Maintains six explicit, non-conflated uncertainty source categories:
1. ``observation_statistical_noise``
2. ``instrument_calibration_error``
3. ``atomic_data_uncertainty``
4. ``numerical_discretization_error``
5. ``model_approximation_error``
6. ``parameter_correlation``

Rules enforced by contract:
- Numerical convergence reports are NEVER promoted to full scientific uncertainty.
- Missing atomic data uncertainties or uncalibrated instrument errors MUST be marked
  ``status="unknown"`` with ``parameter_std_physical=None``; never fabricate percentages.
- MAP priors are never misattributed to ``observation_statistical_noise`` when data-only
  Fisher information is rank-deficient.
- Supports local Fisher covariance, exact GLS linear error propagation (including correlated
  observation covariances), and seeded Monte Carlo uncertainty propagation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from pydantic import Field, model_validator

from arspectwin.identifiability.scene_identifiability import (
    LocalIdentifiabilityReport,
    analyze_local_identifiability,
)
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    InferenceProblem,
    ParameterSpec,
    solve_inference_problem,
    transform_physical_derivative,
)
from arspectwin.schemas import StrictModel

FloatArray = NDArray[np.float64]

UncertaintyCategory = Literal[
    "observation_statistical_noise",
    "instrument_calibration_error",
    "atomic_data_uncertainty",
    "numerical_discretization_error",
    "model_approximation_error",
    "parameter_correlation",
]

ALL_UNCERTAINTY_CATEGORIES: tuple[UncertaintyCategory, ...] = (
    "observation_statistical_noise",
    "instrument_calibration_error",
    "atomic_data_uncertainty",
    "numerical_discretization_error",
    "model_approximation_error",
    "parameter_correlation",
)


class UncertaintySourceRecord(StrictModel):
    """One separable uncertainty source entry; unknown sources carry no fabricated numbers."""

    category: UncertaintyCategory
    status: Literal["quantified", "unknown", "not_applicable"]
    method: str | None = None
    parameter_std_physical: dict[str, float] | None = None
    summary_note: str = Field(min_length=1)
    evidence_reference: str | None = None

    @model_validator(mode="after")
    def _validate_status_fields(self) -> UncertaintySourceRecord:
        if self.status == "unknown" and self.parameter_std_physical is not None:
            raise ValueError(
                f"{self.category}: unknown uncertainty source must not carry fabricated std values"
            )
        if self.parameter_std_physical is not None:
            for name, val in self.parameter_std_physical.items():
                if not math.isfinite(val) or val < 0.0:
                    raise ValueError(f"{self.category}.{name}: std must be finite and nonnegative")
        return self


@dataclass(frozen=True)
class LinearPropagationResult:
    """First-order Gauss-Newton / GLS propagation of a supplied channel covariance matrix."""

    parameter_names: tuple[str, ...]
    covariance_transformed: FloatArray
    std_transformed: FloatArray
    std_physical_delta: dict[str, float]
    correlation_matrix: FloatArray


@dataclass(frozen=True)
class MonteCarloPropagationResult:
    """Seeded Monte Carlo uncertainty propagation under the declared observation noise model."""

    parameter_names: tuple[str, ...]
    random_seed: int
    requested_draws: int
    converged_draws: int
    samples_physical: FloatArray
    mean_physical: dict[str, float]
    std_physical: dict[str, float]
    percentile_16_physical: dict[str, float]
    percentile_84_physical: dict[str, float]
    correlation_matrix: FloatArray


@dataclass(frozen=True)
class UncertaintyBudgetReport:
    """Complete six-category separable uncertainty budget."""

    problem_id: str
    parameter_names: tuple[str, ...]
    parameter_units: tuple[str, ...]
    sources: dict[UncertaintyCategory, UncertaintySourceRecord]
    complete_scientific_uncertainty_quantified: bool
    caveats: tuple[str, ...]

    def __post_init__(self) -> None:
        if set(self.sources.keys()) != set(ALL_UNCERTAINTY_CATEGORIES):
            raise ValueError("UncertaintyBudgetReport must explicitly record all 6 categories")


def _safe_correlation(covariance: FloatArray) -> FloatArray:
    std = np.sqrt(np.maximum(np.diag(covariance), 0.0))
    denom = np.outer(std, std)
    corr = np.zeros_like(covariance, dtype=np.float64)
    np.divide(covariance, denom, out=corr, where=denom > 0.0)
    for i in range(corr.shape[0]):
        if std[i] > 0.0:
            corr[i, i] = 1.0
    return corr


def linear_error_propagation(
    identifiability: LocalIdentifiabilityReport,
    channel_covariance: ArrayLike,
) -> LinearPropagationResult:
    """Propagate an explicit PSD channel covariance through the exact local GLS/WLS operator.

    For diagonal whitening ``W^{1/2} = diag(1 / sigma)``:
        ``S = F^{-1} J_w^T diag(1 / sigma)``, ``Cov(theta_hat) = S Sigma_y S^T``.
    For correlated Cholesky whitening ``Sigma_obs = L L^T`` (``J_w = L^{-1} J``):
        ``S = F^{-1} J_w^T L^{-1}``, ``Cov(theta_hat) = S Sigma_y S^T``;
        setting ``Sigma_y = Sigma_obs`` recovers ``F^{-1}`` identically.
    """
    if not identifiability.is_locally_full_rank or identifiability.fisher.covariance is None:
        raise ValueError("linear error propagation requires a locally full-rank Fisher matrix")
    cov_y = np.asarray(channel_covariance, dtype=np.float64)
    n_obs = identifiability.jacobian_raw.shape[0]
    if cov_y.shape != (n_obs, n_obs) or not np.all(np.isfinite(cov_y)):
        raise ValueError(f"channel_covariance must be finite with shape ({n_obs}, {n_obs})")
    if not np.allclose(cov_y, cov_y.T, rtol=1e-10, atol=1e-12):
        raise ValueError("channel_covariance must be symmetric")
    eigvals = np.linalg.eigvalsh(0.5 * (cov_y + cov_y.T))
    max_scale = max(1.0, float(np.max(np.abs(eigvals))))
    if float(eigvals[0]) < -1e-10 * max_scale:
        raise ValueError(
            f"channel_covariance must be positive semidefinite (min_eig={float(eigvals[0]):.3e})"
        )

    f_inv = identifiability.fisher.covariance
    j_w = identifiability.weighted_jacobian
    s_whitened = f_inv @ j_w.T  # shape (p, n_obs)

    if identifiability.whitening_cholesky is not None:
        chol = identifiability.whitening_cholesky
        # Compute L^{-1} Sigma_y L^{-T} without forming an explicit inverse.
        left = np.linalg.solve(chol, cov_y)
        whitened_cov = np.linalg.solve(chol, left.T).T
        cov_theta = np.asarray(s_whitened @ whitened_cov @ s_whitened.T, dtype=np.float64)
    elif identifiability.whitening_sigma_diag is not None:
        sigma = identifiability.whitening_sigma_diag
        sensitivity = s_whitened / sigma[np.newaxis, :]
        cov_theta = np.asarray(sensitivity @ cov_y @ sensitivity.T, dtype=np.float64)
    else:
        raise ValueError("LocalIdentifiabilityReport lacks a whitening operator")

    cov_theta = 0.5 * (cov_theta + cov_theta.T)
    std_theta = np.asarray(np.sqrt(np.maximum(np.diag(cov_theta), 0.0)), dtype=np.float64)
    corr = _safe_correlation(cov_theta)

    std_phys: dict[str, float] = {}
    for name, transform, z_val, s_z in zip(
        identifiability.parameter_names,
        identifiability.parameter_transforms,
        identifiability.evaluation_point_transformed,
        std_theta,
        strict=True,
    ):
        deriv = abs(transform_physical_derivative(float(z_val), transform))
        std_phys[name] = float(deriv * float(s_z))

    return LinearPropagationResult(
        parameter_names=identifiability.parameter_names,
        covariance_transformed=cov_theta,
        std_transformed=std_theta,
        std_physical_delta=std_phys,
        correlation_matrix=corr,
    )


def monte_carlo_uncertainty_propagation(
    bound: BoundInferenceProblem,
    *,
    nominal_physical: dict[str, float],
    n_draws: int,
    random_seed: int,
    noise_model: Literal["gaussian_variance", "poisson_raw_counts"] = "gaussian_variance",
    max_evaluations_per_draw: int = 120,
) -> MonteCarloPropagationResult:
    """Propagate observation noise by re-solving the inference problem over seeded MC draws."""
    if type(n_draws) is not int or n_draws < 3:
        raise ValueError("n_draws must be an integer >= 3")
    if type(max_evaluations_per_draw) is not int or max_evaluations_per_draw <= 0:
        raise ValueError("max_evaluations_per_draw must be a positive integer")
    obs = bound.observation
    mask = obs.valid_mask
    problem = bound.problem
    free = problem.free_parameters
    names = tuple(p.name for p in free)

    missing_keys = [name for name in names if name not in nominal_physical]
    if missing_keys:
        raise ValueError(f"nominal_physical missing free parameter(s): {missing_keys}")
    if noise_model == "poisson_raw_counts" and obs.data_semantics != "raw_counts":
        raise ValueError("poisson_raw_counts MC requires observation data_semantics='raw_counts'")
    if noise_model == "gaussian_variance" and problem.likelihood in ("poisson_mle", "poisson_map"):
        raise ValueError("gaussian_variance MC cannot be paired with a Poisson likelihood")

    # Re-validate ParameterSpec and InferenceProblem strictly at nominal_physical.
    mc_params: list[ParameterSpec] = []
    for p in problem.parameters:
        if p.role == "free":
            data = p.model_dump()
            data["value"] = float(nominal_physical[p.name])
            mc_params.append(ParameterSpec.model_validate(data))
        else:
            mc_params.append(p)
    prob_data = problem.model_dump()
    prob_data["parameters"] = tuple(mc_params)
    prob_data["additional_starts_physical"] = ()
    prob_data["max_evaluations"] = max_evaluations_per_draw
    mc_problem = InferenceProblem.model_validate(prob_data)

    full_nominal = dict(problem.fixed_parameters)
    for name in names:
        full_nominal[name] = float(nominal_physical[name])
    mean_full = np.asarray(bound.forward_predictor(full_nominal), dtype=np.float64)
    if mean_full.shape != obs.coordinate_m.shape or not np.all(np.isfinite(mean_full[mask])):
        raise ValueError("forward_predictor returned invalid/nonfinite values at nominal_physical")

    valid_cov = obs.valid_covariance()
    chol_valid = np.linalg.cholesky(valid_cov) if valid_cov is not None else None
    sigma_valid: FloatArray | None = None
    if noise_model == "gaussian_variance" and chol_valid is None:
        if obs.variance is None:
            raise ValueError("gaussian_variance MC requires observation.variance or covariance")
        sigma_valid = np.sqrt(np.asarray(obs.variance[mask], dtype=np.float64))

    rng = np.random.default_rng(random_seed)
    samples: list[list[float]] = []
    for draw_idx in range(n_draws):
        if noise_model == "poisson_raw_counts":
            if np.any(mean_full[mask] < 0.0):
                raise ValueError("Poisson MC propagation requires nonnegative expected counts")
            drawn = mean_full.copy()
            drawn[mask] = rng.poisson(mean_full[mask]).astype(np.float64)
            var_draw = np.maximum(drawn, 1.0)
            draw_obs = replace(
                obs,
                observation_id=f"{obs.observation_id}-mc-{draw_idx}",
                values=drawn,
                raw_counts=drawn,
                variance=var_draw,
                covariance=None,
            )
        else:
            drawn = mean_full.copy()
            if chol_valid is not None:
                noise = chol_valid @ rng.standard_normal(chol_valid.shape[0])
                drawn[mask] = mean_full[mask] + noise
            else:
                assert sigma_valid is not None
                drawn[mask] = mean_full[mask] + rng.normal(0.0, sigma_valid)
            draw_raw: FloatArray | None = None
            draw_semantics = obs.data_semantics
            if obs.data_semantics == "raw_counts":
                # Additive Gaussian noise can produce negative values; treat draw semantics cleanly.
                if np.any(drawn[mask] < 0.0):
                    draw_semantics = "dark_subtracted_counts"
                else:
                    draw_raw = drawn
            draw_obs = replace(
                obs,
                observation_id=f"{obs.observation_id}-mc-{draw_idx}",
                values=drawn,
                raw_counts=draw_raw,
                data_semantics=draw_semantics,
            )
        res = solve_inference_problem(
            BoundInferenceProblem(mc_problem, draw_obs, bound.forward_predictor)
        )
        if res.status == "converged" and res.estimated_physical is not None:
            samples.append([float(res.estimated_physical[name]) for name in names])

    if len(samples) < 2:
        raise ValueError(f"insufficient converged MC draws ({len(samples)}/{n_draws})")

    arr = np.asarray(samples, dtype=np.float64)
    means = {name: float(np.mean(arr[:, i])) for i, name in enumerate(names)}
    stds = {name: float(np.std(arr[:, i], ddof=1)) for i, name in enumerate(names)}
    p16 = {name: float(np.percentile(arr[:, i], 16.0)) for i, name in enumerate(names)}
    p84 = {name: float(np.percentile(arr[:, i], 84.0)) for i, name in enumerate(names)}
    emp_cov = np.atleast_2d(np.cov(arr, rowvar=False, ddof=1))
    corr = _safe_correlation(np.asarray(emp_cov, dtype=np.float64))
    return MonteCarloPropagationResult(
        parameter_names=names,
        random_seed=random_seed,
        requested_draws=n_draws,
        converged_draws=len(samples),
        samples_physical=arr,
        mean_physical=means,
        std_physical=stds,
        percentile_16_physical=p16,
        percentile_84_physical=p84,
        correlation_matrix=corr,
    )


def _validate_override_record(
    record: UncertaintySourceRecord | None,
    expected_category: UncertaintyCategory,
) -> UncertaintySourceRecord | None:
    if record is not None and record.category != expected_category:
        raise ValueError(
            f"expected UncertaintySourceRecord category={expected_category!r}, "
            f"got {record.category!r}"
        )
    return record


def build_uncertainty_budget(
    bound: BoundInferenceProblem,
    *,
    evaluation_physical: dict[str, float] | None = None,
    identifiability: LocalIdentifiabilityReport | None = None,
    calibration_record: UncertaintySourceRecord | None = None,
    atomic_data_record: UncertaintySourceRecord | None = None,
    numerical_record: UncertaintySourceRecord | None = None,
    model_approx_record: UncertaintySourceRecord | None = None,
) -> UncertaintyBudgetReport:
    """Assemble a six-category separable uncertainty budget without fabricating missing errors."""
    if identifiability is not None:
        free_names = tuple(p.name for p in bound.problem.free_parameters)
        if (
            identifiability.problem_id != bound.problem.problem_id
            or identifiability.parameter_names != free_names
        ):
            raise ValueError("supplied identifiability report does not match BoundInferenceProblem")
        ident = identifiability
    else:
        ident = analyze_local_identifiability(bound, evaluation_physical=evaluation_physical)

    cal_rec = _validate_override_record(calibration_record, "instrument_calibration_error")
    atom_rec = _validate_override_record(atomic_data_record, "atomic_data_uncertainty")
    num_rec = _validate_override_record(numerical_record, "numerical_discretization_error")
    mod_rec = _validate_override_record(model_approx_record, "model_approximation_error")

    # Always judge observation_statistical_noise by DATA-ONLY Fisher rank so MAP priors
    # cannot mask structural data non-identifiability as measurement precision.
    if ident.is_data_locally_full_rank and ident.data_local_std_physical_delta is not None:
        stat_note = (
            f"Data-only local Fisher delta-method 1-sigma from {bound.problem.likelihood} "
            f"(data_rank={ident.data_effective_rank}/{len(ident.parameter_names)})."
        )
        if ident.includes_prior:
            stat_note += " Prior precision excluded from observation_statistical_noise."
        stat_record = UncertaintySourceRecord(
            category="observation_statistical_noise",
            status="quantified",
            method="local_data_fisher_covariance",
            parameter_std_physical=ident.data_local_std_physical_delta,
            summary_note=stat_note,
        )
    else:
        prior_suffix = (
            " (Posterior appears full-rank only because of Gaussian prior regularization.)"
            if ident.includes_prior and ident.is_locally_full_rank
            else ""
        )
        stat_record = UncertaintySourceRecord(
            category="observation_statistical_noise",
            status="unknown",
            method="local_data_fisher_rank_deficient",
            parameter_std_physical=None,
            summary_note=(
                f"Data-only Fisher matrix is rank-deficient (data_rank={ident.data_effective_rank}/"
                f"{len(ident.parameter_names)}); statistical uncertainty unbounded from data alone."
                f"{prior_suffix}"
            ),
        )

    corr_record = (
        UncertaintySourceRecord(
            category="parameter_correlation",
            status="quantified",
            method=(
                "local_laplace_posterior_correlation"
                if ident.includes_prior
                else "local_fisher_correlation_matrix"
            ),
            parameter_std_physical=None,
            summary_note=(
                f"Condition number {ident.condition_number:.3g}; data_rank="
                f"{ident.data_effective_rank}/{len(ident.parameter_names)}; strong correlations "
                f"(|r|>=0.9): {len(ident.strong_correlations)} pair(s)."
            ),
        )
        if ident.is_locally_full_rank
        else UncertaintySourceRecord(
            category="parameter_correlation",
            status="quantified",
            method="svd_weakest_direction",
            parameter_std_physical=None,
            summary_note=(
                f"Rank-deficient coupling along weakest singular direction: "
                f"{ident.weakest_direction}."
            ),
        )
    )

    sources: dict[UncertaintyCategory, UncertaintySourceRecord] = {
        "observation_statistical_noise": stat_record,
        "instrument_calibration_error": cal_rec
        or UncertaintySourceRecord(
            category="instrument_calibration_error",
            status="unknown",
            method=None,
            parameter_std_physical=None,
            summary_note=(
                "No approved instrument calibration covariance supplied; marked unknown "
                "rather than assuming a fixed percentage."
            ),
        ),
        "atomic_data_uncertainty": atom_rec
        or UncertaintySourceRecord(
            category="atomic_data_uncertainty",
            status="unknown",
            method=None,
            parameter_std_physical=None,
            summary_note=(
                "Atomic transition probability / cross-section uncertainty model not supplied; "
                "marked unknown (never fabricated)."
            ),
        ),
        "numerical_discretization_error": num_rec
        or UncertaintySourceRecord(
            category="numerical_discretization_error",
            status="unknown",
            method=None,
            parameter_std_physical=None,
            summary_note=(
                "Grid convergence benchmark provides numerical quadrature evidence only, "
                "not a propagated parameter uncertainty unless explicitly supplied."
            ),
        ),
        "model_approximation_error": mod_rec
        or UncertaintySourceRecord(
            category="model_approximation_error",
            status="unknown",
            method=None,
            parameter_std_physical=None,
            summary_note=(
                "Model discrepancy (e.g., Boltzmann vs CR, steady-state vs transient, missing "
                "processes) is unquantified and marked unknown."
            ),
        ),
        "parameter_correlation": corr_record,
    }
    all_quantified = all(rec.status != "unknown" for rec in sources.values())
    caveats = (
        "Separable budget: numerical convergence evidence is distinct from full scientific "
        "uncertainty.",
        "Categories marked status='unknown' are omitted from total error claims.",
    )
    return UncertaintyBudgetReport(
        problem_id=bound.problem.problem_id,
        parameter_names=ident.parameter_names,
        parameter_units=tuple(p.unit for p in bound.problem.free_parameters),
        sources=sources,
        complete_scientific_uncertainty_quantified=all_quantified,
        caveats=caveats,
    )
