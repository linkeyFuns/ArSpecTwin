import pytest

from workflows.compare_m2_phase_line_bands import band_bounds


def test_non_aligned_band_bounds_and_dark_subtraction():
    assert band_bounds([0, 1, 2, 3], [1.1, 2.1, 3.1], 0.1, 0.5, 2.5) == pytest.approx((2, 6))
    assert band_bounds([0, 1, 2, 3], [1.1, 2.1, 3.1], 0.1, 1, 2) == pytest.approx((2, 2))


def test_reject_negative_signal_and_outside_band():
    with pytest.raises(ValueError, match="nonnegative"):
        band_bounds([0, 1], [0.05], 0.1, 0, 1)
    with pytest.raises(ValueError, match="invalid"):
        band_bounds([0, 1], [1], 0, -0.5, 0.5)
