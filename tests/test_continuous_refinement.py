"""Profiled optimization recovery,budgets and explicit failure semantics."""

import numpy as np
import pytest

from arspectwin.infer.m2_continuous_refinement import FixedTeCRResponse, refine_profiled_counts


def template(p):
    return np.r_[np.ones(2), np.exp(p)]


def test_recovers_shape_and_profiled_brightness():
    truth = np.array([0.2, -0.3, 0.5])
    result = refine_profiled_counts(
        template,
        3 * template(truth),
        np.ones(5),
        np.full(5, 100.0),
        np.zeros(3),
        np.full(3, -2.0),
        np.full(3, 2.0),
    )
    assert result.optimizer_success
    assert result.weighted_sse < result.initial_sse * 1e-12
    np.testing.assert_allclose(result.log_parameters, truth, atol=1e-6)
    assert result.brightness_scale == pytest.approx(3.0, rel=1e-6)


def test_budget_exhaustion_is_not_success_and_seed_is_retained():
    result = refine_profiled_counts(
        template,
        3 * template(np.ones(3)),
        np.ones(5),
        np.full(5, 100.0),
        np.zeros(3),
        np.full(3, -2.0),
        np.full(3, 2.0),
        max_nfev=1,
    )
    assert not result.optimizer_success and result.optimizer_status == 0
    assert result.weighted_sse <= result.initial_sse


def test_forward_exception_recorded_after_initial_but_invalid_initial_raises():
    calls = 0

    def broken(p):
        nonlocal calls
        calls += 1
        if calls > 1:
            raise ValueError("deliberate failure")
        return template(p)

    result = refine_profiled_counts(
        broken,
        np.arange(5.0),
        np.ones(5),
        np.full(5, 100.0),
        np.zeros(3),
        np.full(3, -2.0),
        np.full(3, 2.0),
    )
    assert not result.optimizer_success and "deliberate failure" in result.optimizer_message
    assert result.weighted_sse == result.initial_sse
    with pytest.raises(ValueError):
        refine_profiled_counts(
            template,
            np.ones(5),
            np.zeros(5),
            np.ones(5),
            np.zeros(3),
            np.full(3, -2.0),
            np.full(3, 2.0),
        )


def test_compiled_CR_solves_population_before_response():
    matrices = np.zeros((4, 2, 2))
    matrices[0] = [[-2, 0], [2, 0]]
    matrices[1] = [[0, 4], [0, -4]]
    response = FixedTeCRResponse(("g", "e"), matrices, np.eye(2))
    np.testing.assert_allclose(
        response.signal(np.array([16.0, -2.0, -2.0])), [2 / 3, 1 / 3], rtol=1e-12
    )
