from __future__ import annotations

import numpy as np
import pytest

from arspectwin.infer import (
    GaussianPrior,
    OptimizationAttemptStatus,
    fit_map_multistart,
    fit_wls_multistart,
)


def test_wls_multistart_recovers_one_solution_and_records_every_attempt() -> None:
    design = np.array([[1.0, 0.0], [1.0, 1.0], [1.0, 2.0], [1.0, 3.0]])
    truth = np.array([2.0, 0.5])
    result = fit_wls_multistart(
        design @ truth,
        np.ones(4),
        lambda parameters: design @ parameters,
        initial_points=np.array([[-2.0, -1.0], [0.0, 0.0], [3.0, 2.0]]),
        parameter_scales=np.array([1.0, 1.0]),
    )

    assert len(result.attempts) == 3
    assert result.successful_attempts == 3
    assert result.best_parameters is not None
    np.testing.assert_allclose(result.best_parameters, truth, atol=1e-9)
    assert not result.inconsistent_solutions
    assert not result.best_solution_on_boundary


def test_multistart_reports_equal_objective_distinct_solutions() -> None:
    result = fit_wls_multistart(
        observation=np.array([1.0]),
        standard_deviation=np.array([1.0]),
        model=lambda parameter: parameter**2,
        initial_points=np.array([[-2.0], [2.0]]),
        parameter_scales=np.array([1.0]),
        bounds=(np.array([-3.0]), np.array([3.0])),
        relative_solution_tolerance=1e-4,
    )

    assert result.successful_attempts == 2
    assert result.inconsistent_solutions
    assert result.maximum_scaled_solution_separation > 1.9


def test_multistart_preserves_attempt_exception_and_uses_other_start() -> None:
    def model(parameter: np.ndarray) -> np.ndarray:
        if parameter[0] < 0.0:
            raise ValueError("synthetic negative domain")
        return parameter

    result = fit_wls_multistart(
        observation=np.array([1.0]),
        standard_deviation=np.array([1.0]),
        model=model,
        initial_points=np.array([[-1.0], [0.5]]),
        parameter_scales=np.array([1.0]),
    )

    assert result.attempts[0].status is OptimizationAttemptStatus.EXCEPTION
    assert result.attempts[0].error_type == "ValueError"
    assert result.attempts[1].status is OptimizationAttemptStatus.SUCCESS
    assert result.best_parameters is not None
    assert result.best_parameters[0] == pytest.approx(1.0)


def test_multistart_reports_best_solution_on_bound() -> None:
    result = fit_wls_multistart(
        observation=np.array([2.0]),
        standard_deviation=np.array([1.0]),
        model=lambda parameter: parameter,
        initial_points=np.array([[0.5], [0.8]]),
        parameter_scales=np.array([1.0]),
        bounds=(np.array([0.0]), np.array([1.0])),
    )
    assert result.best_solution_on_boundary
    assert result.best_parameters is not None
    assert result.best_parameters[0] == pytest.approx(1.0)


def test_map_multistart_preserves_prior_and_selects_lowest_posterior() -> None:
    prior = GaussianPrior(mean=np.array([0.0]), standard_deviation=np.array([1.0]))
    result = fit_map_multistart(
        observation=np.array([2.0]),
        standard_deviation=np.array([1.0]),
        model=lambda parameter: parameter,
        prior=prior,
        initial_points=np.array([[-2.0], [0.0], [2.0]]),
        parameter_scales=np.array([1.0]),
    )
    assert result.best_parameters is not None
    assert result.best_parameters[0] == pytest.approx(1.0)
    assert result.successful_attempts == 3
