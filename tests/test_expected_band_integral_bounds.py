import numpy as np
import pytest

from arspectwin.instrument.band_bounds import expected_band_integral_bounds


def test_partial_band_contains_known_uniform_signal_integral():
    result = expected_band_integral_bounds(
        [0, 1, 2, 3],
        [1.1, 2.2, 3.3],
        [0.1, 0.2, 0.3],
        band_min_nm=0.5,
        band_max_nm=2.5,
        assume_nonnegative_net_density=True,
    )
    assert result.lower_counts == pytest.approx(2)
    assert result.upper_counts == pytest.approx(6)
    assert result.lower_counts <= 4 <= result.upper_counts  # known piecewise-constant integral
    assert (result.fully_contained_pixels, result.intersecting_pixels) == (1, 3)


def test_aligned_band_is_exact_and_one_partial_pixel_has_zero_lower():
    aligned = expected_band_integral_bounds(
        [0, 1, 2], [3, 4], 1, band_min_nm=0, band_max_nm=1, assume_nonnegative_net_density=True
    )
    assert aligned.lower_counts == aligned.upper_counts == 2
    partial = expected_band_integral_bounds(
        [0, 1, 2], [3, 4], 1, band_min_nm=0.2, band_max_nm=0.8, assume_nonnegative_net_density=True
    )
    assert (partial.lower_counts, partial.upper_counts) == (0, 2)


def test_caller_must_justify_assumption_and_data_must_be_valid():
    with pytest.raises(ValueError, match="explicitly assume"):
        expected_band_integral_bounds(
            [0, 1], [1], 0, band_min_nm=0, band_max_nm=1, assume_nonnegative_net_density=False
        )
    with pytest.raises(ValueError, match="negative net"):
        expected_band_integral_bounds(
            [0, 1], [0.5], 1, band_min_nm=0, band_max_nm=1, assume_nonnegative_net_density=True
        )
    with pytest.raises(ValueError, match="invalid"):
        expected_band_integral_bounds(
            [0, 1, 2],
            [1, 1],
            [0, np.nan],
            band_min_nm=0,
            band_max_nm=2,
            assume_nonnegative_net_density=True,
        )
