"""Mathematical controls and undefined-reference rejection for finite-factor comparison."""

import numpy as np
import pytest

from arspectwin.identifiability.factor_interaction import multiplicative_line_reference


def test_exactly_separable_control_and_dimensional_scaling():
    baseline = np.array([1.0, 2.0, 4.0])
    factors = np.array([baseline * 2, baseline * 0.5, baseline * 3])
    result = multiplicative_line_reference(baseline, factors)
    np.testing.assert_array_equal(result, baseline * 3)
    np.testing.assert_array_equal(
        multiplicative_line_reference(8 * baseline, 8 * factors), 8 * result
    )


def test_a_zero_factor_is_zero_without_changing_other_lines():
    np.testing.assert_array_equal(
        multiplicative_line_reference([1.0, 2.0], [[0.0, 4.0]]), [0.0, 4.0]
    )


@pytest.mark.parametrize(
    "base,factors",
    [
        ([], [[]]),
        ([0.0, 1.0], [[1.0, 1.0]]),
        ([-1.0], [[1.0]]),
        ([float("nan")], [[1.0]]),
        ([1.0], [[float("inf")]]),
        ([1.0], [[-1.0]]),
        ([1.0, 2.0], [[1.0]]),
        ([1.0], []),
        ([1.0], [1.0]),
        ([1e-300], [[1e300], [1e300]]),
    ],
)
def test_invalid_or_nonfinite_reference_is_rejected(base, factors):
    with pytest.raises(ValueError):
        multiplicative_line_reference(base, factors)
