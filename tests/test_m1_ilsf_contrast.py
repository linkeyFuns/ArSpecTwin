"""Numerical tests for deterministic, per-pixel ILSF contrast only."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from arspectwin.instrument import GeneralSpectrometerModel
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.m1_ilsf_contrast import _only_width_differs, compute_ilsf_contrast


def test_contrast_uses_nominal_noise_scale_and_keeps_both_signs() -> None:
    # Synthetic software-only counts, not atomic or measured spectra.
    result = compute_ilsf_contrast(
        pixel_centers_m=np.array([650.0, 650.1, 650.2, 650.3]) * 1e-9,
        line_centers_m=np.array([650.1]) * 1e-9,
        nominal_counts=np.array([10.0, 20.0, 30.0, 40.0]),
        narrow_counts=np.array([10.0, 24.0, 28.0, 40.0]),
        broad_counts=np.array([10.0, 18.0, 32.0, 40.0]),
        nominal_sigma_counts=np.array([2.0, 4.0, 2.0, 5.0]),
        line_half_window_m=0.11e-9,
    )
    np.testing.assert_array_equal(result.narrow_delta_counts, [0.0, 4.0, -2.0, 0.0])
    np.testing.assert_array_equal(result.broad_delta_counts, [0.0, -2.0, 2.0, 0.0])
    np.testing.assert_array_equal(result.narrow_delta_over_sigma, [0.0, 1.0, -1.0, 0.0])
    np.testing.assert_array_equal(result.line_window_mask, [True, True, True, False])
    assert result.narrow_summary["line_window_pixels_at_or_above_1sigma"] == 2
    assert result.broad_summary["line_window_pixels_at_or_above_1sigma"] == 1


def test_contrast_rejects_zero_noise_scale_and_empty_line_window() -> None:
    pixels = np.array([650.0, 650.1]) * 1e-9
    counts = np.array([10.0, 10.0])
    kwargs = dict(
        pixel_centers_m=pixels, line_centers_m=np.array([650.0e-9]),
        nominal_counts=counts, narrow_counts=counts, broad_counts=counts,
        line_half_window_m=0.05e-9,
    )
    with pytest.raises(ValueError, match="noise scale"):
        compute_ilsf_contrast(**kwargs, nominal_sigma_counts=np.array([0.0, 2.0]))
    with pytest.raises(ValueError, match="line window"):
        compute_ilsf_contrast(
            **{**kwargs, "line_centers_m": np.array([660e-9])},
            nominal_sigma_counts=np.array([2.0, 2.0]),
        )


def test_contrast_accepts_only_monotone_width_change() -> None:
    model = GeneralSpectrometerModel(
        model_id="synthetic-test-only", wavelength_medium=WavelengthMedium.AIR,
        pixel_edges_m=np.array([650.0, 650.1, 650.2]) * 1e-9,
        ilsf_wavelength_m=np.array([649.0, 651.0]) * 1e-9,
        ilsf_fwhm_m=np.array([0.10, 0.10]) * 1e-9,
        ilsf_lorentz_fraction=np.zeros(2),
        response_wavelength_m=np.array([649.0, 651.0]) * 1e-9,
        response=np.ones(2), exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1e8, dark_rate_counts_s=0.1,
        read_noise_std_counts=3.0, full_well_counts=65535.0, adc_bits=16,
    )
    narrow = replace(model, ilsf_fwhm_m=np.array([0.09, 0.09]) * 1e-9)
    broad = replace(model, ilsf_fwhm_m=np.array([0.11, 0.11]) * 1e-9)
    assert np.allclose(_only_width_differs((narrow, model, broad)),
                       np.array([0.09, 0.10, 0.11]) * 1e-9)
    with pytest.raises(ValueError, match="read_noise_std_counts"):
        _only_width_differs((replace(narrow, read_noise_std_counts=5.0), model, broad))
