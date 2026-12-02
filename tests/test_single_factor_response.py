"""Shape invariance to brightness and correct known-dark handling."""

import pytest

from arspectwin.identifiability.single_factor_response import signal_response


def test_proportional_signal_changes_brightness_without_shape():
    assert signal_response([2.0, 4.0], [4.0, 8.0]) == dict(
        total_signal_ratio=2.0, fixed_relative_l2=1.0, normalized_shape_relative_l2=0.0
    )


def test_dark_is_removed_before_normalization():
    result = signal_response([3.0, 5.0], [5.0, 9.0], dark=1.0)
    assert result["total_signal_ratio"] == 2 and result["normalized_shape_relative_l2"] == 0


def test_equal_totals_can_have_shape_change():
    result = signal_response([1.0, 3.0], [3.0, 1.0])
    assert result["total_signal_ratio"] == 1 and result["normalized_shape_relative_l2"] > 0


@pytest.mark.parametrize(
    "q,c,d",
    [
        ([], [], 0),
        ([1.0], [1.0, 2.0], 0),
        ([0.0], [0.0], 0),
        ([1.0], [float("nan")], 0),
        ([1.0], [1.0], -1),
        ([0.5], [1.0], 1),
        ([1.0], [1.0], float("inf")),
    ],
)
def test_invalid_signals_rejected(q, c, d):
    with pytest.raises(ValueError):
        signal_response(q, c, dark=d)
