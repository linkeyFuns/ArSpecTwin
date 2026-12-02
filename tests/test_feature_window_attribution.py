"""Window boundaries, complete coverage, sign invariance and invalid arrays."""

import numpy as np
import pytest

from arspectwin.identifiability.feature_window_attribution import EDGES_NM, feature_window_sse


def test_edges_are_disjoint_and_include_detector_endpoint():
    residual = np.arange(1.0, 9.0)
    sse, counts = feature_window_sse(EDGES_NM, residual)
    np.testing.assert_array_equal(counts, [1, 1, 1, 5])
    np.testing.assert_array_equal(sse, [4.0, 16.0, 36.0, 148.0])
    assert counts.sum() == len(residual) and sse.sum() == sum(residual**2)


def test_sign_does_not_change_sse_and_zero_energy_is_supported():
    axis = [650.0, 750.3869, 751.4652, 811.5311, 1100.0]
    positive, counts = feature_window_sse(axis, [1.0, 2.0, 3.0, 4.0, 5.0])
    negative, _ = feature_window_sse(axis, [-1.0, -2.0, -3.0, -4.0, -5.0])
    np.testing.assert_array_equal(positive, negative)
    zero, _ = feature_window_sse(axis, [0.0] * 5)
    np.testing.assert_array_equal(zero, [0.0] * 4)
    assert counts.sum() == 5


@pytest.mark.parametrize(
    "axis,residual",
    [
        ([], []),
        ([650.0, 650.0], [1.0, 2.0]),
        ([649.0], [1.0]),
        ([1101.0], [1.0]),
        ([650.0], [1.0, 2.0]),
        ([float("nan")], [1.0]),
        ([650.0], [float("inf")]),
        ([650.0], [1e308]),
        ([[650.0]], [[1.0]]),
    ],
)
def test_invalid_axis_or_residual_rejected(axis, residual):
    with pytest.raises(ValueError):
        feature_window_sse(axis, residual)
