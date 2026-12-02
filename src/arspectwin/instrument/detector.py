"""Deterministic and stochastic spectrometer response components."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.ndimage import gaussian_filter1d

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]


@dataclass(frozen=True)
class DetectorObservation:
    counts: FloatArray
    saturated_mask: BoolArray


def _array(value: ArrayLike, *, name: str) -> FloatArray:
    result = np.asarray(value, dtype=np.float64)
    if not np.all(np.isfinite(result)):
        raise ValueError(f"{name} must contain only finite values")
    return result


def apply_response(
    wavelength_m: ArrayLike,
    spectral_density: ArrayLike,
    response_wavelength_m: ArrayLike,
    response: ArrayLike,
) -> FloatArray:
    """Apply a non-negative relative or absolute response curve without extrapolation."""

    wavelength = _array(wavelength_m, name="wavelength_m")
    spectrum = _array(spectral_density, name="spectral_density")
    response_wavelength = _array(response_wavelength_m, name="response_wavelength_m")
    response_value = _array(response, name="response")
    if wavelength.ndim != 1 or spectrum.shape != wavelength.shape:
        raise ValueError("spectrum must match the one-dimensional wavelength grid")
    if response_wavelength.ndim != 1 or response_value.shape != response_wavelength.shape:
        raise ValueError("response values must match their one-dimensional wavelength grid")
    if response_wavelength.size < 2 or np.any(np.diff(response_wavelength) <= 0.0):
        raise ValueError("response wavelength must be strictly increasing")
    if wavelength[0] < response_wavelength[0] or wavelength[-1] > response_wavelength[-1]:
        raise ValueError("response curve does not cover the complete spectrum")
    if np.any(response_value < 0.0):
        raise ValueError("response must be non-negative")
    return spectrum * np.interp(wavelength, response_wavelength, response_value)


def gaussian_ilsf(
    wavelength_m: ArrayLike,
    spectral_density: ArrayLike,
    sigma_m: float,
    *,
    truncate_sigma: float = 8.0,
) -> FloatArray:
    """Convolve a spectrum on a uniform grid with a Gaussian ILSF and preserve area."""

    wavelength = _array(wavelength_m, name="wavelength_m")
    spectrum = _array(spectral_density, name="spectral_density")
    if wavelength.ndim != 1 or wavelength.size < 3 or spectrum.shape != wavelength.shape:
        raise ValueError("spectrum must match a wavelength grid with at least three points")
    spacing = np.diff(wavelength)
    if np.any(spacing <= 0.0) or not np.allclose(spacing, spacing[0], rtol=1e-9, atol=0.0):
        raise ValueError("gaussian_ilsf requires a strictly increasing uniform wavelength grid")
    if not np.isfinite(sigma_m) or sigma_m <= 0.0:
        raise ValueError("sigma_m must be positive and finite")
    if truncate_sigma <= 0.0:
        raise ValueError("truncate_sigma must be positive")

    broadened = gaussian_filter1d(
        spectrum,
        sigma=sigma_m / spacing[0],
        mode="constant",
        cval=0.0,
        truncate=truncate_sigma,
    )
    before = np.trapezoid(spectrum, wavelength)
    after = np.trapezoid(broadened, wavelength)
    if before > 0.0 and after > 0.0:
        broadened *= before / after
    return np.asarray(broadened, dtype=np.float64)


def expected_counts(
    spectral_density: ArrayLike,
    pixel_width_m: ArrayLike,
    exposure_s: float,
    conversion_counts_m2_sr_per_joule: float,
    dark_rate_counts_s: ArrayLike | float = 0.0,
) -> FloatArray:
    """Convert pixel spectral density into non-negative expected detector counts."""

    spectrum = _array(spectral_density, name="spectral_density")
    width = _array(pixel_width_m, name="pixel_width_m")
    dark_rate = _array(dark_rate_counts_s, name="dark_rate_counts_s")
    if np.any(spectrum < 0.0) or np.any(width <= 0.0) or np.any(dark_rate < 0.0):
        message = "spectrum and dark rate must be non-negative; pixel width must be positive"
        raise ValueError(message)
    if exposure_s <= 0.0 or conversion_counts_m2_sr_per_joule <= 0.0:
        raise ValueError("exposure and conversion factor must be positive")
    try:
        signal = spectrum * width * exposure_s * conversion_counts_m2_sr_per_joule
        return np.asarray(signal + dark_rate * exposure_s, dtype=np.float64)
    except ValueError as error:
        raise ValueError("spectrum, width, and dark rate are not broadcast-compatible") from error


def sample_detector(
    mean_counts: ArrayLike,
    read_noise_std_counts: float,
    rng: np.random.Generator,
) -> FloatArray:
    """Sample Poisson shot noise followed by zero-mean Gaussian read noise."""

    mean = _array(mean_counts, name="mean_counts")
    if np.any(mean < 0.0):
        raise ValueError("mean counts must be non-negative")
    if read_noise_std_counts < 0.0 or not np.isfinite(read_noise_std_counts):
        raise ValueError("read noise standard deviation must be non-negative and finite")
    shot = rng.poisson(mean).astype(np.float64)
    if read_noise_std_counts == 0.0:
        return shot
    return shot + rng.normal(0.0, read_noise_std_counts, size=mean.shape)


def apply_saturation(counts: ArrayLike, full_well_counts: float) -> DetectorObservation:
    """Clip detector counts at full well and return an explicit saturation mask."""

    values = _array(counts, name="counts")
    if full_well_counts <= 0.0 or not np.isfinite(full_well_counts):
        raise ValueError("full_well_counts must be positive and finite")
    mask = values >= full_well_counts
    return DetectorObservation(
        counts=np.minimum(values, full_well_counts),
        saturated_mask=np.asarray(mask, dtype=np.bool_),
    )
