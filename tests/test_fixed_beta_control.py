"""Ideal fixed-beta control: only density varies; no truth-assisted retrieval claim."""

import numpy as np
import pytest

from arspectwin.infer.m2_continuous_refinement import FixedTeCRResponse
from workflows.build_m2_fixed_beta_control import compare_density_nodes, fixed_beta_signals


def test_fixed_beta_signals_change_only_density_and_preserve_query_betas():
    visited = []

    def forward(p):
        visited.append(p.copy())
        return np.array([10 ** (p[0] - 16), 10 ** p[1], 10 ** p[2]])

    actual = fixed_beta_signals(forward, np.array([15.0, 16.0, 17.0]), (1e-5, 0.1))
    np.testing.assert_allclose(actual, [[0.1, 1e-5, 0.1], [1, 1e-5, 0.1], [10, 1e-5, 0.1]])
    np.testing.assert_array_equal(np.array(visited)[:, 1:], [[-5, -1]] * 3)


def test_fixed_beta_CR_control_matches_analytic_two_level_population():
    matrices = np.zeros((4, 2, 2))
    matrices[0] = [[-2, 0], [2, 0]]
    matrices[2] = [[0, 4], [0, -4]]
    response = FixedTeCRResponse(("g", "e"), matrices, np.eye(2))
    result = fixed_beta_signals(response.signal, np.array([15.0, 16.0, 17.0]), (0.5, 0.1))
    excitation = np.array([0.2, 2.0, 20.0])
    np.testing.assert_allclose(result[:, 1], excitation / (excitation + 2), rtol=1e-12)


@pytest.mark.parametrize(
    "density,betas",
    [
        ([], (0.1, 0.1)),
        ([14.0], (0.1, 0.1)),
        ([16.0], (0.0, 0.1)),
        ([16.0], (0.1, np.nan)),
        ([16.0], (1.1, 0.1)),
    ],
)
def test_invalid_fixed_beta_domain_rejected(density, betas):
    with pytest.raises(ValueError):
        fixed_beta_signals(lambda p: np.ones(3), np.array(density), betas)


def test_density_comparison_selects_policy_minimum_and_keeps_signed_search_gap():
    free = [
        dict(case_id="q", fixed_value="15", weighted_sse="10"),
        dict(case_id="q", fixed_value="16", weighted_sse="4"),
    ]
    fixed = [
        dict(case_id="q", log_ne=15.0, weighted_sse=9.0, onset_policy="zero_onset"),
        dict(case_id="q", log_ne=15.0, weighted_sse=12.0, onset_policy="clipped_table"),
        dict(case_id="q", log_ne=16.0, weighted_sse=6.0, onset_policy="zero_onset"),
        dict(case_id="q", log_ne=16.0, weighted_sse=5.0, onset_policy="clipped_table"),
    ]
    result = compare_density_nodes(free, fixed)
    assert [r["fixed_beta_sse"] for r in result] == [9.0, 5.0]
    assert [r["fixed_minus_free_sse"] for r in result] == [-1.0, 1.0]
    assert [r["free_delta_sse"] for r in result] == [6.0, 0.0]
    assert [r["fixed_delta_sse"] for r in result] == [4.0, 0.0]


def test_density_comparison_rejects_unmatched_nodes():
    free = [dict(case_id="q", fixed_value="15", weighted_sse="1")]
    fixed = [dict(case_id="q", log_ne=16.0, weighted_sse=1.0, onset_policy="zero_onset")]
    with pytest.raises(ValueError, match="nodes"):
        compare_density_nodes(free, fixed)
