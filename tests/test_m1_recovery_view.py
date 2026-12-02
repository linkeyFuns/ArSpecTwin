"""Saved-array display arithmetic fixtures; not a physical reference spectrum."""

import numpy as np
import pytest

from arspectwin.platform.m1_recovery_view import native_curve


def test_native_values_and_masked_weighted_residual_without_imputation():
    edges = np.arange(6, dtype=float) + 1
    observed = np.array([4, 8, 9, np.nan, 7.0])
    sigma = np.array([2, 0, 1, 1, 1.0])
    mask = np.array([True, True, False, True, True])
    fit = np.array([6, 10, 11, 10, np.nan])
    curve = native_curve(edges, observed, sigma, mask, {"software-arm": fit})
    assert curve["observed_counts"] == [4, 8, 9, None, 7]
    assert curve["sigma_counts"][1] == 0
    assert curve["weighted_residual"]["software-arm"] == [1, None, None, None, None]
    assert curve["fit_mask"] == mask.tolist()
    assert curve["predicted_counts"]["software-arm"][-1] is None


def test_display_contract_rejects_shape_and_nonboolean_mask():
    with pytest.raises(ValueError):
        native_curve(np.arange(6), np.zeros(5), np.ones(5), np.ones(5), {})
    with pytest.raises(ValueError):
        native_curve(np.arange(5), np.zeros(5), np.ones(5), np.ones(5, bool), {})
