from __future__ import annotations

import numpy as np
import pytest

from arspectwin.instrument import (
    apply_response,
    apply_saturation,
    expected_counts,
    gaussian_ilsf,
    sample_detector,
)


def test_response_refuses_silent_extrapolation() -> None:
    with pytest.raises(ValueError, match="does not cover"):
        apply_response([0.0, 1.0], [1.0, 1.0], [0.1, 0.9], [1.0, 1.0])


def test_gaussian_ilsf_preserves_area() -> None:
    wavelength = np.linspace(-10.0, 10.0, 10_001)
    spectrum = np.exp(-0.5 * wavelength**2)
    broadened = gaussian_ilsf(wavelength, spectrum, sigma_m=0.2)
    assert np.trapezoid(broadened, wavelength) == pytest.approx(
        np.trapezoid(spectrum, wavelength), rel=1e-12
    )
    assert broadened.max() < spectrum.max()


def test_expected_counts_includes_dark_rate() -> None:
    result = expected_counts(
        spectral_density=[2.0, 3.0],
        pixel_width_m=[0.5, 0.5],
        exposure_s=2.0,
        conversion_counts_m2_sr_per_joule=4.0,
        dark_rate_counts_s=1.0,
    )
    np.testing.assert_allclose(result, [10.0, 14.0])


def test_detector_sampling_is_reproducible_with_explicit_seed() -> None:
    first = sample_detector([10.0, 20.0], 1.5, np.random.default_rng(42))
    second = sample_detector([10.0, 20.0], 1.5, np.random.default_rng(42))
    np.testing.assert_array_equal(first, second)


def test_saturation_returns_mask_instead_of_hiding_clipping() -> None:
    result = apply_saturation([1.0, 5.0, 8.0], full_well_counts=5.0)
    np.testing.assert_array_equal(result.counts, [1.0, 5.0, 5.0])
    np.testing.assert_array_equal(result.saturated_mask, [False, True, True])
