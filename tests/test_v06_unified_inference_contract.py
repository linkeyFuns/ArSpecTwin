"""V06-02 tests: unified inference problem, observation, and solver contracts."""

from __future__ import annotations

import math

import numpy as np
import pytest

from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    ParameterSpec,
    ScientificValidationClaim,
    solve_inference_problem,
    transform_from_optimizer,
    transform_physical_derivative,
    transform_to_optimizer,
)
from arspectwin.schemas import WavelengthMedium


def _identity() -> ForwardModelIdentity:
    return ForwardModelIdentity(
        model_id="v06-test-linear-exp",
        model_family="custom",
        population_model="analytic_test",
        transfer_mode="optically_thin",
        source_hashes={"test_model": "sha256:" + "1" * 64},
        review_status="simulation_assumption_only",
    )


def _array_obs(
    values: np.ndarray,
    *,
    variance: np.ndarray | None = None,
    covariance: np.ndarray | None = None,
    data_semantics: str = "raw_counts",
    raw_counts: np.ndarray | None = None,
    valid_mask: np.ndarray | None = None,
    saturated_mask: np.ndarray | None = None,
    data_origin: str = "synthetic_simulation",
    evidence_level: str = "E3",
) -> DiagnosticObservation:
    n = values.size
    edges = np.linspace(750e-9, 755e-9, n + 1)
    centers = 0.5 * (edges[:-1] + edges[1:])
    mask = np.ones(n, dtype=np.bool_) if valid_mask is None else valid_mask
    return DiagnosticObservation(
        observation_id="obs-array-01",
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.VACUUM,
        coordinate_m=centers,
        coordinate_edges_m=edges,
        values=values,
        raw_counts=(
            values if (raw_counts is None and data_semantics == "raw_counts") else raw_counts
        ),
        valid_mask=mask,
        saturated_mask=saturated_mask,
        variance=variance,
        covariance=covariance,
        data_semantics=data_semantics,  # type: ignore[arg-type]
        data_origin=data_origin,  # type: ignore[arg-type]
        evidence_level=evidence_level,  # type: ignore[arg-type]
        instrument_config_sha256="sha256:" + "2" * 64,
        source_provenance={"fixture": "sha256:" + "3" * 64},
    )


def test_parameter_transforms_and_validation() -> None:
    for transform in ("identity", "log", "log10"):
        x = 2.5
        z = transform_to_optimizer(x, transform)
        assert transform_from_optimizer(z, transform) == pytest.approx(x, rel=1e-14)
        # Finite-difference check on derivative d(physical)/d(transformed).
        eps = 1e-7
        fd = (
            transform_from_optimizer(z + eps, transform)
            - transform_from_optimizer(z - eps, transform)
        ) / (2.0 * eps)
        assert transform_physical_derivative(z, transform) == pytest.approx(fd, rel=1e-7)

    with pytest.raises(ValueError, match="positive"):
        ParameterSpec(
            name="te", unit="eV", role="free", value=1.0, lower=0.0, upper=5.0, transform="log"
        )


def test_observation_rejects_coercion_forgery_and_unmasked_saturation() -> None:
    x = np.linspace(10.0, 50.0, 8)
    # 1. Synthetic data cannot masquerade as experimental evidence E4-E6.
    with pytest.raises(ValueError, match="synthetic_simulation cannot claim"):
        _array_obs(x, variance=np.ones_like(x), evidence_level="E5")

    # 2. Approved experimental observation requires approval_record_id.
    with pytest.raises(ValueError, match="approval_record_id"):
        _array_obs(
            x, variance=np.ones_like(x), data_origin="experimental_approved", evidence_level="E5"
        )

    # 3. Valid mask must exclude saturated pixels.
    sat = np.zeros(8, dtype=np.bool_)
    sat[2] = True
    with pytest.raises(ValueError, match="exclude saturated"):
        _array_obs(x, variance=np.ones_like(x), saturated_mask=sat)

    # 4. SR430 scan observation cannot drop timing/window semantics.
    with pytest.raises(ValueError, match="time_bin_edges_s"):
        DiagnosticObservation(
            observation_id="obs-sr430-bad",
            observation_kind="sr430_scan_bins",
            wavelength_medium=WavelengthMedium.VACUUM,
            coordinate_m=np.array([750e-9, 751e-9]),
            values=np.array([10.0, 20.0]),
            raw_counts=np.array([10.0, 20.0]),
            valid_mask=np.array([True, True]),
            variance=np.array([10.0, 20.0]),
            data_semantics="raw_counts",
            data_origin="synthetic_simulation",
            evidence_level="E3",
            instrument_config_sha256="sha256:" + "4" * 64,
            source_provenance={"fixture": "sha256:" + "5" * 64},
        )

    # 5. ScientificValidationClaim rejects experimental_validation=True for synthetic scope.
    with pytest.raises(ValueError, match="experimental_validated scope"):
        ScientificValidationClaim(
            claim_scope="synthetic_recovery_only",
            experimental_validation=True,
            evidence_level="E3",
        )


def test_likelihood_semantics_guards() -> None:
    x = np.linspace(10.0, 50.0, 10)
    params = (
        ParameterSpec(
            name="amp",
            unit="counts",
            role="free",
            value=12.0,
            lower=1.0,
            upper=100.0,
            transform="log",
        ),
        ParameterSpec(name="offset", unit="counts", role="fixed", value=5.0),
    )

    # Poisson MLE rejects dark-subtracted data semantics!
    obs_dark = _array_obs(x, variance=np.ones_like(x), data_semantics="dark_subtracted_counts")
    prob_pois = InferenceProblem(
        problem_id="pois-bad",
        forward_model=_identity(),
        parameters=params,
        likelihood="poisson_mle",
        optimizer="lbfgsb_multistart",
    )
    with pytest.raises(ValueError, match="raw_counts"):
        BoundInferenceProblem(prob_pois, obs_dark, lambda p: np.full_like(x, p["amp"]))

    # Gaussian WLS rejects missing variance and covariance!
    obs_novar = _array_obs(x, variance=None, covariance=None)
    prob_wls = InferenceProblem(
        problem_id="wls-bad",
        forward_model=_identity(),
        parameters=params,
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
    )
    with pytest.raises(ValueError, match="variance or covariance"):
        BoundInferenceProblem(prob_wls, obs_novar, lambda p: np.full_like(x, p["amp"]))


def test_solve_wls_map_and_poisson_with_correlated_cov_and_replay_digest() -> None:
    grid = np.linspace(0.0, 2.0, 25)
    true_a, true_b = 40.0, 1.35

    def predictor(phys: dict[str, float]) -> np.ndarray:
        return phys["amp"] * np.exp(-phys["rate"] * grid) + phys["bg"]

    y_clean = predictor({"amp": true_a, "rate": true_b, "bg": 5.0})

    # Correlated covariance matrix (banded tridiagonal) for WLS test.
    cov = np.diag(np.maximum(y_clean, 1.0)) + 0.15 * np.diag(
        np.ones(grid.size - 1), k=1
    ) + 0.15 * np.diag(np.ones(grid.size - 1), k=-1)
    obs_corr = _array_obs(y_clean, covariance=cov)

    params_wls = (
        ParameterSpec(
            name="amp", unit="counts", role="free", value=25.0, lower=5.0, upper=200.0,
            transform="log", scale=0.5,
        ),
        ParameterSpec(
            name="rate", unit="1", role="free", value=0.8, lower=0.1, upper=5.0,
            transform="identity", scale=0.5,
        ),
        ParameterSpec(name="bg", unit="counts", role="fixed", value=5.0),
    )
    prob_wls = InferenceProblem(
        problem_id="v06-wls-corr",
        forward_model=_identity(),
        parameters=params_wls,
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
        additional_starts_physical=((60.0, 2.0),),
    )
    res_wls = solve_inference_problem(BoundInferenceProblem(prob_wls, obs_corr, predictor))
    assert res_wls.status == "converged"
    assert res_wls.estimated_physical is not None
    assert res_wls.estimated_physical["amp"] == pytest.approx(true_a, rel=1e-6)
    assert res_wls.estimated_physical["rate"] == pytest.approx(true_b, rel=1e-6)
    assert res_wls.validation_claim.experimental_validation is False
    assert res_wls.validation_claim.claim_scope == "synthetic_recovery_only"
    assert not res_wls.inconsistent_multistart

    # Exact replay digest determinism.
    res_wls_2 = solve_inference_problem(BoundInferenceProblem(prob_wls, obs_corr, predictor))
    assert res_wls_2.replay_digest == res_wls.replay_digest

    # Poisson MLE on raw counts (low-count regime!).
    rng = np.random.default_rng(20261213)
    y_pois = rng.poisson(y_clean).astype(np.float64)
    obs_pois = _array_obs(y_pois, variance=np.maximum(y_pois, 1.0))
    prob_pois = InferenceProblem(
        problem_id="v06-pois-mle",
        forward_model=_identity(),
        parameters=params_wls,
        likelihood="poisson_mle",
        optimizer="lbfgsb_multistart",
        additional_starts_physical=((65.0, 2.1),),
    )
    res_pois = solve_inference_problem(BoundInferenceProblem(prob_pois, obs_pois, predictor))
    assert res_pois.status == "converged"
    assert res_pois.estimated_physical is not None
    assert abs(res_pois.estimated_physical["amp"] - true_a) / true_a < 0.25
    assert abs(res_pois.estimated_physical["rate"] - true_b) / true_b < 0.25

    # Gaussian MAP reusing fit_map_multistart.
    params_map = (
        ParameterSpec(
            name="amp", unit="counts", role="free", value=25.0, lower=5.0, upper=200.0,
            transform="log", prior_mean_transformed=math.log(true_a), prior_std_transformed=0.5,
        ),
        ParameterSpec(
            name="rate", unit="1", role="free", value=0.8, lower=0.1, upper=5.0,
            transform="identity", prior_mean_transformed=true_b, prior_std_transformed=0.5,
        ),
        ParameterSpec(name="bg", unit="counts", role="fixed", value=5.0),
    )
    prob_map = InferenceProblem(
        problem_id="v06-map",
        forward_model=_identity(),
        parameters=params_map,
        likelihood="gaussian_map",
        optimizer="trf_map_multistart",
        additional_starts_physical=((60.0, 2.0),),
    )
    res_map = solve_inference_problem(BoundInferenceProblem(prob_map, obs_corr, predictor))
    assert res_map.status == "converged"
    assert res_map.estimated_physical is not None
    assert res_map.estimated_physical["amp"] == pytest.approx(true_a, rel=1e-5)

    # C2: Approved experimental observation paired with simulation-only forward model -> False!
    obs_exp = DiagnosticObservation(
        observation_id="obs-exp-c2",
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.VACUUM,
        coordinate_m=obs_corr.coordinate_m,
        coordinate_edges_m=obs_corr.coordinate_edges_m,
        values=y_clean,
        raw_counts=y_clean,
        valid_mask=obs_corr.valid_mask,
        variance=np.maximum(y_clean, 1.0),
        data_semantics="raw_counts",
        data_origin="experimental_approved",
        evidence_level="E5",
        approval_record_id="APPROVAL-001",
        instrument_config_sha256="sha256:" + "2" * 64,
        source_provenance={"fixture": "sha256:" + "3" * 64},
    )
    res_unrev = solve_inference_problem(BoundInferenceProblem(prob_wls, obs_exp, predictor))
    assert res_unrev.validation_claim.experimental_validation is False
    assert res_unrev.validation_claim.claim_scope == "experimental_unapproved_diagnostic"

    # R2: Mismatched (likelihood, optimizer) pair must be rejected.
    with pytest.raises(ValueError, match="requires optimizer"):
        InferenceProblem(
            problem_id="bad-opt",
            forward_model=_identity(),
            parameters=params_wls,
            likelihood="gaussian_wls",
            optimizer="lbfgsb_multistart",
        )

    # R3: Tight budget exhaustion blocks consistently across MAP and Poisson.
    prob_map_budget = prob_map.model_copy(update={"max_evaluations": 1})
    res_map_budget = solve_inference_problem(
        BoundInferenceProblem(prob_map_budget, obs_corr, predictor)
    )
    assert res_map_budget.status == "blocked"
    assert res_map_budget.reason_code == "fit_budget_exhausted"

    prob_pois_map = InferenceProblem(
        problem_id="v06-pois-map",
        forward_model=_identity(),
        parameters=params_map,
        likelihood="poisson_map",
        optimizer="lbfgsb_multistart",
    )
    res_pmap = solve_inference_problem(BoundInferenceProblem(prob_pois_map, obs_pois, predictor))
    assert res_pmap.status == "converged"
    assert res_pmap.reduced_statistic is not None and res_pmap.reduced_statistic >= 0.0

    # R5: Observation digest includes variance (two variances -> two digests).
    obs_v1 = _array_obs(y_clean, variance=np.ones_like(y_clean))
    obs_v2 = _array_obs(y_clean, variance=2.0 * np.ones_like(y_clean))
    assert obs_v1.digest() != obs_v2.digest()
