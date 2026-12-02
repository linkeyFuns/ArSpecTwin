from __future__ import annotations

import numpy as np
import pytest

from arspectwin.identifiability import profile_wls
from arspectwin.infer import GaussianPrior, fit_map


def test_gaussian_prior_map_matches_closed_form_scalar_solution() -> None:
    observation = np.array([2.0])
    sigma = np.array([1.0])
    prior = GaussianPrior(mean=np.array([0.0]), standard_deviation=np.array([1.0]))
    result = fit_map(
        observation,
        sigma,
        lambda parameter: parameter,
        prior,
        initial=[0.0],
    )
    assert result.success
    assert result.parameters[0] == pytest.approx(1.0)
    assert result.data_chi_square == pytest.approx(1.0)
    assert result.prior_chi_square == pytest.approx(1.0)
    assert result.covariance is not None
    assert result.covariance[0, 0] == pytest.approx(0.5)


def test_profile_wls_has_minimum_at_true_parameter() -> None:
    design = np.array([[1.0, 0.0], [1.0, 1.0], [1.0, 2.0], [1.0, 3.0]])
    truth = np.array([2.0, 0.5])
    observation = design @ truth
    grid = np.array([0.0, 0.5, 1.0])
    result = profile_wls(
        observation,
        np.ones(4),
        lambda parameter: design @ parameter,
        truth,
        parameter_index=1,
        grid=grid,
    )
    assert np.argmin(result.chi_square) == 1
    assert result.chi_square[1] == pytest.approx(0.0, abs=1e-20)
    assert np.all(result.success)

