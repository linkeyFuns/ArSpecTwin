from __future__ import annotations

import numpy as np
import pytest

from arspectwin.identifiability import (
    finite_difference_jacobian,
    fisher_diagnostics,
    standardized_sensitivity,
    svd_diagnostics,
)
from arspectwin.infer import fit_wls


def test_wls_recovers_exact_linear_parameters() -> None:
    design = np.array([[1.0, 0.0], [1.0, 1.0], [1.0, 2.0], [1.0, 3.0]])
    truth = np.array([2.0, 0.5])
    observation = design @ truth

    result = fit_wls(observation, np.ones(4), lambda parameters: design @ parameters, [0.0, 0.0])

    assert result.success
    np.testing.assert_allclose(result.parameters, truth, atol=1e-10)
    assert result.chi_square == pytest.approx(0.0, abs=1e-20)
    assert result.covariance is not None


def test_finite_difference_jacobian_matches_analytic_result() -> None:
    def model(parameters: np.ndarray) -> np.ndarray:
        return np.array([parameters[0] ** 2, parameters[0] * parameters[1]])

    point = np.array([2.0, 3.0])
    result = finite_difference_jacobian(model, point, relative_steps=1e-6)
    np.testing.assert_allclose(result, [[4.0, 0.0], [3.0, 2.0]], rtol=1e-9, atol=1e-9)


def test_svd_reports_structural_parameter_degeneracy() -> None:
    jacobian = np.array([[1.0, 1.0], [2.0, 2.0], [3.0, 3.0]])
    scaled = standardized_sensitivity(jacobian, [1.0, 1.0], [1.0, 1.0, 1.0])
    report = svd_diagnostics(scaled)
    assert report.numerical_rank == 1
    assert np.isinf(report.condition_number)


def test_fisher_diagnostics_matches_closed_form_full_rank_covariance() -> None:
    weighted_jacobian = np.array([[2.0, 0.0], [0.0, 1.0], [0.0, 0.0]])
    report = fisher_diagnostics(weighted_jacobian)
    assert report.numerical_rank == 2
    assert report.condition_number == pytest.approx(2.0)
    np.testing.assert_allclose(report.information_matrix, [[4.0, 0.0], [0.0, 1.0]])
    assert report.covariance is not None
    assert report.parameter_standard_deviations is not None
    assert report.correlation_matrix is not None
    np.testing.assert_allclose(report.covariance, [[0.25, 0.0], [0.0, 1.0]])
    np.testing.assert_allclose(report.parameter_standard_deviations, [0.5, 1.0])
    np.testing.assert_allclose(report.correlation_matrix, np.eye(2))


def test_fisher_diagnostics_marks_rank_deficient_uncertainty_unavailable() -> None:
    report = fisher_diagnostics(np.array([[1.0, 1.0], [2.0, 2.0]]))
    assert report.numerical_rank == 1
    assert np.isinf(report.condition_number)
    assert report.covariance is None
    assert report.parameter_standard_deviations is None
    assert report.correlation_matrix is None
