"""Deterministic source-only projection; known dark must not scale with brightness."""

import numpy as np
import pytest

from arspectwin.identifiability.deterministic_spectrum_distance import compare_saved_spectra


def test_identical_and_pure_brightness():
    x = np.array([1.0, 2.0, 4.0])
    same = compare_saved_spectra(x, x)
    assert same.brightness_scale == 1 and same.fixed_sse == same.profiled_sse == 0
    scaled = compare_saved_spectra(3 * x, x)
    assert scaled.brightness_scale == 3 and scaled.profiled_sse == 0
    assert scaled.fixed_sse == 84 and scaled.fixed_relative_l2 == pytest.approx(2 / 3)


def test_dark_is_subtracted_and_never_scaled():
    result = compare_saved_spectra([12, 14], [11, 12], dark_counts=10)
    assert result.brightness_scale == 2 and result.profiled_sse == 0
    predicted = 10 + result.brightness_scale * (np.array([11, 12]) - 10)
    np.testing.assert_array_equal(predicted, [12, 14])
    assert result.brightness_scale != pytest.approx(np.dot([12, 14], [11, 12]) / 265)


def test_orthogonal_shapes_have_nonnegative_zero_projection():
    result = compare_saved_spectra([1, 0], [0, 1])
    assert result.brightness_scale == 0 and result.profiled_sse == 1
    assert result.fixed_sse == 2 and result.profiled_relative_l2 == 1


@pytest.mark.parametrize(
    "query,candidate,dark",
    [
        ([], [], 0),
        ([1, 2], [1], 0),
        ([[1]], [[1]], 0),
        ([0, 0], [1, 2], 0),
        ([1, 2], [0, 0], 0),
        ([1, np.nan], [1, 2], 0),
        ([1, 2], [1, np.inf], 0),
        ([1, 2], [1, 2], -1),
        ([1, 2], [1, 2], np.nan),
        ([1, 2], [1, 2], 1.5),
        ([1e300], [1e300], 0),
    ],
)
def test_invalid_or_undefined_signal_rejected(query, candidate, dark):
    with pytest.raises(ValueError):
        compare_saved_spectra(query, candidate, dark_counts=dark)
