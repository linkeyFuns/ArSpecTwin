"""CPU-golden checks for the affine-response Gaussian-line backend."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from arspectwin.instrument import (
    GaussianLineInstrumentOperator,
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
)
from arspectwin.instrument.affine_response_lines import (
    CPU_GOLDEN_RELATIVE_L2_TOLERANCE,
    AffineResponseGaussianLineOperator,
)


@pytest.mark.parametrize("tilt_fraction", [-0.2, 0.2])
def test_affine_response_line_backend_matches_general_cpu(tilt_fraction: float) -> None:
    model = build_generic_silicon_oes_model(
        exposure_s=0.2, conversion_counts_m2_sr_per_joule=1.0e11,
        ilsf_fwhm_m=0.1e-9, dark_rate_counts_s=0.0,
        read_noise_std_counts=0.0, full_well_counts=1.0e9,
        wavelength_min_m=550e-9, wavelength_max_m=560e-9, pixel_count=100,
    )
    model = replace(model, response=np.array([1.0 - tilt_fraction, 1.0 + tilt_fraction]))
    center = 554.95e-9
    intrinsic_sigma_m = 0.02e-9
    line_radiance = 1.0e-7
    wavelength = np.linspace(550e-9, 560e-9, 40_001)
    density = line_radiance * np.exp(
        -0.5 * ((wavelength - center) / intrinsic_sigma_m) ** 2
    ) / (intrinsic_sigma_m * np.sqrt(2.0 * np.pi))
    cpu = simulate_general_spectrometer(
        wavelength, density, model, rng=None,
        max_ilsf_truncated_mass_fraction=1e-6,
        wavelength_medium=model.wavelength_medium,
    ).expected_linear_counts
    fast = AffineResponseGaussianLineOperator.from_model(
        model, [center]
    ).expected_linear_counts([line_radiance], intrinsic_sigma_m)
    active = cpu > 1e-5 * float(np.max(cpu))
    relative_l2 = float(np.linalg.norm((fast - cpu)[active]) / np.linalg.norm(cpu[active]))
    # Recorded agreement threshold for this finite-grid CPU golden case.
    assert relative_l2 < CPU_GOLDEN_RELATIVE_L2_TOLERANCE


def test_zero_slope_matches_existing_flat_operator() -> None:
    model = build_generic_silicon_oes_model(
        exposure_s=0.2, conversion_counts_m2_sr_per_joule=1.0e11,
        ilsf_fwhm_m=0.1e-9, dark_rate_counts_s=1.0,
        read_noise_std_counts=0.0, full_well_counts=1.0e9,
        wavelength_min_m=550e-9, wavelength_max_m=560e-9, pixel_count=100,
    )
    center = [554.95e-9]
    expected = GaussianLineInstrumentOperator.from_model(
        model, center
    ).expected_linear_counts([1.0e-7], 0.02e-9)
    actual = AffineResponseGaussianLineOperator.from_model(
        model, center
    ).expected_linear_counts([1.0e-7], 0.02e-9)
    np.testing.assert_allclose(actual, expected, rtol=1e-13, atol=1e-12)


def test_non_affine_or_non_gaussian_instrument_is_rejected() -> None:
    model = build_generic_silicon_oes_model(
        exposure_s=0.2, conversion_counts_m2_sr_per_joule=1.0e11,
        ilsf_fwhm_m=0.1e-9, dark_rate_counts_s=0.0,
        read_noise_std_counts=0.0, full_well_counts=1.0e9,
        wavelength_min_m=550e-9, wavelength_max_m=560e-9, pixel_count=100,
    )
    non_affine = replace(
        model, response_wavelength_m=np.array([550e-9, 555e-9, 560e-9]),
        response=np.array([0.8, 1.1, 1.2]),
    )
    with pytest.raises(ValueError, match="affine"):
        AffineResponseGaussianLineOperator.from_model(non_affine, [555e-9])
    non_gaussian = replace(model, ilsf_lorentz_fraction=np.array([0.1, 0.1]))
    with pytest.raises(ValueError, match="Gaussian"):
        AffineResponseGaussianLineOperator.from_model(non_gaussian, [555e-9])
