# ruff: noqa: E501
"""AKD-31 radiative integration and analytical conservation helpers (research only)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.constants import pi

from arspectwin.spectra.lines import intrinsic_spectrum, voigt_profile


def photon_energy_J(wavelength_m: float) -> float:
    if not math.isfinite(wavelength_m) or wavelength_m <= 0.0:
        raise ValueError("wavelength_m must be positive finite")
    return float(PLANCK * SPEED_OF_LIGHT / wavelength_m)


def analytic_line_radiance(
    upper_population_m3: float,
    einstein_a_s: float,
    wavelength_m: float,
    line_of_sight_m: float,
) -> float:
    """Optically thin line integrated energy radiance in W m^-2 sr^-1."""
    if upper_population_m3 < 0.0 or einstein_a_s <= 0.0 or line_of_sight_m <= 0.0:
        raise ValueError("nonnegative population and positive A/LOS required")
    return float(
        upper_population_m3 * einstein_a_s * photon_energy_J(wavelength_m) * line_of_sight_m
        / (4.0 * pi)
    )


def analytic_line_photon_radiance(
    upper_population_m3: float,
    einstein_a_s: float,
    line_of_sight_m: float,
) -> float:
    """Optically thin line integrated photon radiance in photons m^-2 sr^-1 s^-1."""
    if upper_population_m3 < 0.0 or einstein_a_s <= 0.0 or line_of_sight_m <= 0.0:
        raise ValueError("nonnegative population and positive A/LOS required")
    return float(upper_population_m3 * einstein_a_s * line_of_sight_m / (4.0 * pi))


def combined_gaussian_sigma(sigma_physical_m: np.ndarray | float, sigma_ilsf_m: float) -> np.ndarray:
    sigma = np.asarray(sigma_physical_m, dtype=np.float64)
    if np.any(~np.isfinite(sigma)) or np.any(sigma < 0.0):
        raise ValueError("physical Gaussian sigma must be finite nonnegative")
    if not math.isfinite(sigma_ilsf_m) or sigma_ilsf_m < 0.0:
        raise ValueError("instrument Gaussian sigma must be finite nonnegative")
    return np.hypot(sigma, sigma_ilsf_m)


def gaussian_fwhm_to_sigma(fwhm_m: float) -> float:
    if not math.isfinite(fwhm_m) or fwhm_m <= 0.0:
        raise ValueError("FWHM must be positive finite")
    return float(fwhm_m / (2.0 * math.sqrt(2.0 * math.log(2.0))))


def voigt_spectrum(
    wavelength_m: np.ndarray,
    centers_m: np.ndarray,
    integrated_radiances: np.ndarray,
    gaussian_sigma_m: np.ndarray,
    lorentz_hwhm_m: np.ndarray,
) -> np.ndarray:
    """Evaluate the unit-area Voigt spectrum; wrapper around repository intrinsic_spectrum."""
    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    spectrum = intrinsic_spectrum(
        wavelength,
        np.asarray(centers_m, dtype=np.float64),
        np.asarray(integrated_radiances, dtype=np.float64),
        np.asarray(gaussian_sigma_m, dtype=np.float64),
        np.asarray(lorentz_hwhm_m, dtype=np.float64),
    )
    if np.any(~np.isfinite(spectrum)) or np.any(spectrum < -1e-12):
        raise ValueError("non-finite or significantly negative spectral density")
    return np.maximum(spectrum, 0.0)


def instrument_voigt_spectrum(
    wavelength_m: np.ndarray,
    centers_m: np.ndarray,
    integrated_radiances: np.ndarray,
    sigma_physical_m: np.ndarray,
    lorentz_hwhm_m: np.ndarray,
    *,
    instrument_sigma_m: float,
) -> np.ndarray:
    """Analytically convolve Voigt lines with a Gaussian instrument line shape.

    Convolution increases the Gaussian sigma in quadrature while leaving the
    Lorentzian HWHM unchanged; this avoids under-sampling narrow intrinsic peaks
    before instrument convolution.
    """
    sigma_total = combined_gaussian_sigma(sigma_physical_m, instrument_sigma_m)
    return voigt_spectrum(
        wavelength_m, centers_m, integrated_radiances, sigma_total, lorentz_hwhm_m,
    )


def integrate_spectrum(wavelength_m: np.ndarray, spectral_density: np.ndarray) -> float:
    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    density = np.asarray(spectral_density, dtype=np.float64)
    if wavelength.ndim != 1 or density.shape != wavelength.shape or wavelength.size < 2:
        raise ValueError("wavelength and spectral density must be matching 1D arrays")
    if np.any(np.diff(wavelength) <= 0.0):
        raise ValueError("wavelength grid must be strictly increasing")
    return float(np.trapezoid(density, wavelength))


def ideal_line_mixture_case(
    *,
    spacing_m: float,
    offset_m: float = 0.0,
    overlap: bool = False,
) -> dict[str, Any]:
    """Deterministic ideal multi-line conservation test with known analytic sum."""
    if spacing_m <= 0.0 or not math.isfinite(spacing_m):
        raise ValueError("spacing must be positive finite")
    if not math.isfinite(offset_m):
        raise ValueError("offset must be finite")
    lower_nm, upper_nm = 390.0, 420.0
    start = lower_nm * 1e-9 + offset_m
    count = int(math.floor((upper_nm * 1e-9 - start) / spacing_m)) + 1
    wavelength = start + spacing_m * np.arange(count, dtype=np.float64)
    centers_nm = [402.0, 405.2, 407.7]
    radiances = [1.0, 0.7, 1.3]
    sigma_nm = [0.12, 0.18, 0.15]
    gamma_nm = [0.00001, 0.00001, 0.00001]
    if overlap:
        centers_nm = [404.90, 405.00, 405.12]
        sigma_nm = [0.08, 0.08, 0.08]
    spectrum = voigt_spectrum(
        wavelength,
        np.asarray(centers_nm) * 1e-9,
        np.asarray(radiances),
        np.asarray(sigma_nm) * 1e-9,
        np.asarray(gamma_nm) * 1e-9,
    )
    discrete = integrate_spectrum(wavelength, spectrum)
    analytic = float(sum(radiances))
    return {
        "spacing_nm": spacing_m * 1e9,
        "offset_nm": offset_m * 1e9,
        "overlap": overlap,
        "grid_points": int(count),
        "analytic_integral": analytic,
        "discrete_integral": discrete,
        "relative_error": abs(discrete - analytic) / analytic,
    }


def narrow_line_case(*, spacing_m: float) -> dict[str, Any]:
    """Show failure of a coarse grid for an extremely narrow resolved line."""
    if spacing_m <= 0.0 or not math.isfinite(spacing_m):
        raise ValueError("spacing must be positive finite")
    lower_nm, upper_nm = 400.0, 410.0
    count = int(math.floor((upper_nm - lower_nm) * 1e-9 / spacing_m)) + 1
    wavelength = lower_nm * 1e-9 + spacing_m * np.arange(count, dtype=np.float64)
    center = 405.123456e-9
    sigma = 0.0004e-9
    gamma = 0.00001e-9
    radiance = 2.4e-3
    spectrum = voigt_spectrum(
        wavelength, np.asarray([center]), np.asarray([radiance]),
        np.asarray([sigma]), np.asarray([gamma]),
    )
    discrete = integrate_spectrum(wavelength, spectrum)
    return {
        "spacing_nm": spacing_m * 1e9,
        "analytic_integral": radiance,
        "discrete_integral": discrete,
        "relative_error": abs(discrete - radiance) / radiance,
        "profile_peak_per_m": float(voigt_profile(wavelength, center, sigma, gamma).max()),
    }
