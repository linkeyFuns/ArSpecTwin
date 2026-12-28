"""Portable checks for the isolated R2.1 interpolation protocol."""

from __future__ import annotations

import numpy as np
import pytest

from scripts.r2_1_temperature_study import (
    METHODS,
    Pairs,
    interpolate,
    paired_rates,
    scalar_reference,
)


@pytest.mark.parametrize("method", METHODS)
def test_r21_interpolation_preserves_knots_and_rejects_extrapolation(method: str) -> None:
    knots = np.array([1.0, 1.5, 2.0, 4.5])
    strengths = np.array([[2.0, 1.0, 5.0, 10.0], [1.0, 4.0, 0.1, 3.0]])
    np.testing.assert_allclose(interpolate(knots, strengths, knots, method), strengths, rtol=1e-14)
    inside = interpolate(knots, strengths, np.array([1.25, 1.75, 3.0]), method)
    assert np.all(inside >= np.minimum(strengths[:, :-1], strengths[:, 1:]))
    assert np.all(inside <= np.maximum(strengths[:, :-1], strengths[:, 1:]))
    for outside in (0.99, 4.51, np.nan):
        with pytest.raises(ValueError, match="bracketed"):
            interpolate(knots, strengths, np.array([outside]), method)


def test_r21_paired_rates_against_scalar_reference() -> None:
    te = np.array([1.0, 1.3, 4.5])
    strengths = np.array([[0.1, 2.1, 1.2], [15, 5, 2]])
    gaps = np.array([0.0, 17.0])
    lower, upper = np.array([2, 4]), np.array([8, 2])
    pairs = Pairs((), (), strengths, gaps, lower, upper)
    forward, reverse = paired_rates(pairs, strengths, te)
    expected = (upper / lower)[:, None] * np.exp(-gaps[:, None] / te)
    np.testing.assert_allclose(forward / reverse, expected, rtol=1e-13)
    for row in range(2):
        for column, temperature in enumerate(te):
            upsilon = strengths[row, column]
            assert forward[row, column] == pytest.approx(
                scalar_reference(upsilon, temperature, gaps[row], lower[row]), rel=1e-13, abs=0,
            )
            assert reverse[row, column] == pytest.approx(
                scalar_reference(upsilon, temperature, 0, upper[row]), rel=1e-13, abs=0,
            )
