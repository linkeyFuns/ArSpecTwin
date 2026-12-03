from __future__ import annotations

from math import atan, erf, pi, sqrt

import numpy as np
import pytest
from scipy.constants import c, h

from arspectwin.spectra import (
    boltzmann_population,
    integrate_pixels,
    intrinsic_spectrum,
    line_radiance,
    voigt_profile,
)


def test_line_radiance_matches_optically_thin_formula() -> None:
    result = line_radiance(2.0, 3.0, 4.0)
    assert result == pytest.approx(h * c * 6.0 / (4.0 * np.pi * 4.0))


def test_line_radiance_rejects_negative_population() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        line_radiance(-1.0, 1.0, 1.0)


def test_voigt_gaussian_limit_is_normalized() -> None:
    wavelength = np.linspace(-8.0, 8.0, 40_001)
    profile = voigt_profile(wavelength, 0.0, 1.0, 0.0)
    assert np.all(profile >= 0.0)
    assert np.trapezoid(profile, wavelength) == pytest.approx(1.0, abs=1e-12)


def test_voigt_lorentzian_limit_matches_formula() -> None:
    wavelength = np.array([-1.0, 0.0, 1.0])
    profile = voigt_profile(wavelength, 0.0, 0.0, 2.0)
    expected = 2.0 / (np.pi * (wavelength**2 + 4.0))
    np.testing.assert_allclose(profile, expected, rtol=1e-14)


def test_voigt_rejects_dirac_delta_on_finite_grid() -> None:
    with pytest.raises(ValueError, match="at least one"):
        voigt_profile(np.array([0.0, 1.0]), 0.5, 0.0, 0.0)


def test_pixel_integrals_preserve_piecewise_linear_area() -> None:
    wavelength = np.linspace(0.0, 4.0, 41)
    density = wavelength**2
    edges = np.linspace(0.0, 4.0, 9)
    pixels = integrate_pixels(wavelength, density, edges)
    assert pixels.sum() == pytest.approx(np.trapezoid(density, wavelength), rel=1e-14)


def test_boltzmann_population_normalizes_and_respects_degeneracy() -> None:
    population = boltzmann_population([0.0, 0.0], [1.0, 3.0], 2.0)
    np.testing.assert_allclose(population, [0.25, 0.75], rtol=1e-14)
    assert population.sum() == pytest.approx(1.0)


def test_intrinsic_spectrum_integrates_to_line_radiance() -> None:
    wavelength = np.linspace(-10.0, 10.0, 80_001)
    spectrum = intrinsic_spectrum(
        wavelength,
        centers_m=[0.0],
        integrated_radiances=[2.5],
        gaussian_sigmas_m=[1.0],
        lorentz_hwhms_m=[0.0],
    )
    assert np.trapezoid(spectrum, wavelength) == pytest.approx(2.5, rel=1e-12)


def test_gaussian_finite_window_matches_analytic_area() -> None:
    sigma = 0.7
    bound = 8.0 * sigma
    wavelength = np.linspace(-bound, bound, 160_001)
    profile = voigt_profile(wavelength, 0.0, sigma, 0.0)
    expected = erf(bound / (sqrt(2.0) * sigma))
    assert np.trapezoid(profile, wavelength) == pytest.approx(expected, rel=1e-12)


def test_lorentzian_finite_window_matches_analytic_area() -> None:
    gamma = 2.0
    bound = 10.0 * gamma
    wavelength = np.linspace(-bound, bound, 400_001)
    profile = voigt_profile(wavelength, 0.0, 0.0, gamma)
    expected = (atan(bound / gamma) - atan(-bound / gamma)) / pi
    assert np.trapezoid(profile, wavelength) == pytest.approx(expected, rel=1e-9)

