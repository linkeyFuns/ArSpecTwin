import pytest

from workflows.compare_m2_pixel_line_shapes import sampled_profile


def test_sampled_peak_and_half_height_interpolation():
    result = sampled_profile([0, 1, 2], [0.2, 2.2, 0.2], 1, 0.2, 1, half_window_nm=1)
    assert result["peak_wavelength_nm"] == 1
    assert result["peak_counts_per_nm"] == pytest.approx(2)
    assert result["sampled_fwhm_nm"] == pytest.approx(1)


def test_missing_half_height_is_rejected():
    with pytest.raises(ValueError, match="half-height"):
        sampled_profile([0, 1, 2], [1, 2, 1.5], 1, 0, 1, half_window_nm=1)
