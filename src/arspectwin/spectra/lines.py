"""M0/M1 emission-line calculations.

All wavelength arguments use metres unless the function name says otherwise.  Excitation
temperature is represented as energy in eV, so this module never conflates it with electron
temperature.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.constants import c, h
from scipy.special import wofz

from arspectwin.schemas import Transition, WavelengthMedium
from arspectwin.spectra.coordinates import convert_wavelength_medium

FloatArray = NDArray[np.float64]


def _as_float_array(value: ArrayLike, *, name: str) -> FloatArray:
    array = np.asarray(value, dtype=np.float64)
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must contain only finite values")
    return array


def line_centers_for_medium(
    transitions: Sequence[Transition],
    wavelength_medium: WavelengthMedium | str | None = None,
) -> tuple[FloatArray, WavelengthMedium]:
    """Return line centres on the requested grid; ``None`` preserves legacy tabulation."""

    if not transitions:
        raise ValueError("at least one transition is required")
    media = {transition.wavelength_medium for transition in transitions}
    if len(media) != 1:
        raise ValueError("selected transitions must use one wavelength-medium convention")
    source_medium = next(iter(media))
    centers = np.array([transition.wavelength_nm * 1e-9 for transition in transitions])
    if wavelength_medium is None:
        return np.asarray(centers, dtype=np.float64), source_medium
    target_medium = WavelengthMedium(wavelength_medium)
    converted = convert_wavelength_medium(centers, source=source_medium, target=target_medium)
    return converted, target_medium


def line_radiance(
    upper_column_density_m2: ArrayLike,
    einstein_a_s: ArrayLike,
    wavelength_m: ArrayLike,
) -> FloatArray:
    r"""Return optically thin isotropic line radiance in W m\ :sup:`-2` sr\ :sup:`-1`.

    The input population is the line-of-sight upper-state column density \(\int n_u ds\).
    """

    density = _as_float_array(upper_column_density_m2, name="upper_column_density_m2")
    a_value = _as_float_array(einstein_a_s, name="einstein_a_s")
    wavelength = _as_float_array(wavelength_m, name="wavelength_m")
    if np.any(density < 0.0):
        raise ValueError("upper column density must be non-negative")
    if np.any(a_value <= 0.0) or np.any(wavelength <= 0.0):
        raise ValueError("Einstein A and wavelength must be positive")
    result = h * c * a_value * density / (4.0 * np.pi * wavelength)
    return np.asarray(result, dtype=np.float64)


def voigt_profile(
    wavelength_m: ArrayLike,
    center_m: float,
    gaussian_sigma_m: float,
    lorentz_hwhm_m: float,
) -> FloatArray:
    """Evaluate a unit-area Voigt density per metre.

    `gaussian_sigma_m` is the Gaussian standard deviation. `lorentz_hwhm_m` is the
    Lorentzian half width at half maximum. Exactly one width may be zero; both zero would be a
    Dirac delta and is intentionally rejected on a finite grid.
    """

    wavelength = _as_float_array(wavelength_m, name="wavelength_m")
    if wavelength.ndim != 1:
        raise ValueError("wavelength_m must be one-dimensional")
    if not np.isfinite(center_m):
        raise ValueError("center_m must be finite")
    if gaussian_sigma_m < 0.0 or lorentz_hwhm_m < 0.0:
        raise ValueError("line widths must be non-negative")
    if gaussian_sigma_m == 0.0 and lorentz_hwhm_m == 0.0:
        raise ValueError("at least one line width must be positive")

    offset = wavelength - center_m
    if gaussian_sigma_m == 0.0:
        gamma = lorentz_hwhm_m
        result = gamma / (np.pi * (offset * offset + gamma * gamma))
        return np.asarray(result, dtype=np.float64)
    if lorentz_hwhm_m == 0.0:
        normalizer = gaussian_sigma_m * np.sqrt(2.0 * np.pi)
        result = np.exp(-0.5 * (offset / gaussian_sigma_m) ** 2) / normalizer
        return np.asarray(result, dtype=np.float64)

    z = (offset + 1j * lorentz_hwhm_m) / (gaussian_sigma_m * np.sqrt(2.0))
    result = np.real(wofz(z)) / (gaussian_sigma_m * np.sqrt(2.0 * np.pi))
    return np.asarray(result, dtype=np.float64)


def integrate_pixels(
    wavelength_m: ArrayLike,
    spectral_density_per_m: ArrayLike,
    pixel_edges_m: ArrayLike,
) -> FloatArray:
    """Integrate sampled spectral density over pixels with local linear interpolation.

    Each source-grid interval is visited only by the pixels it intersects. This preserves the
    original CPU trapezoid rule without scanning the complete source grid for every pixel.
    """

    wavelength = _as_float_array(wavelength_m, name="wavelength_m")
    density = _as_float_array(spectral_density_per_m, name="spectral_density_per_m")
    edges = _as_float_array(pixel_edges_m, name="pixel_edges_m")
    if wavelength.ndim != 1 or density.ndim != 1 or edges.ndim != 1:
        raise ValueError("wavelength, density, and pixel edges must be one-dimensional")
    if wavelength.size != density.size or wavelength.size < 2:
        raise ValueError("wavelength and density must have matching lengths of at least two")
    if edges.size < 2:
        raise ValueError("at least two pixel edges are required")
    if np.any(np.diff(wavelength) <= 0.0) or np.any(np.diff(edges) <= 0.0):
        raise ValueError("wavelength and pixel edges must be strictly increasing")
    if edges[0] < wavelength[0] or edges[-1] > wavelength[-1]:
        raise ValueError("pixel edges must lie inside the sampled wavelength range")

    result = np.empty(edges.size - 1, dtype=np.float64)
    # Values equal to a pixel edge belong to its boundary interpolation, not its interior.
    first_inside = np.searchsorted(wavelength, edges[:-1], side="right")
    after_inside = np.searchsorted(wavelength, edges[1:], side="left")
    boundary_density = np.interp(edges, wavelength, density)
    for index, (left, right) in enumerate(zip(edges[:-1], edges[1:], strict=True)):
        start = int(first_inside[index])
        stop = int(after_inside[index])
        x = np.concatenate(([left], wavelength[start:stop], [right]))
        y = np.concatenate(
            ([boundary_density[index]], density[start:stop], [boundary_density[index + 1]])
        )
        result[index] = np.trapezoid(y, x)
    return result


def boltzmann_population(
    energy_eV: ArrayLike,
    degeneracy: ArrayLike,
    excitation_temperature_eV: float,
) -> FloatArray:
    """Return normalized Boltzmann relative populations for an effective excitation temperature."""

    energy = _as_float_array(energy_eV, name="energy_eV")
    weights = _as_float_array(degeneracy, name="degeneracy")
    if energy.ndim != 1 or weights.ndim != 1 or energy.size != weights.size:
        raise ValueError("energy and degeneracy must be matching one-dimensional arrays")
    if energy.size == 0:
        raise ValueError("at least one level is required")
    if np.any(weights <= 0.0):
        raise ValueError("degeneracies must be positive")
    if not np.isfinite(excitation_temperature_eV) or excitation_temperature_eV <= 0.0:
        raise ValueError("excitation_temperature_eV must be positive and finite")

    log_population = np.log(weights) - energy / excitation_temperature_eV
    log_population -= np.max(log_population)
    population = np.exp(log_population)
    return np.asarray(population / np.sum(population), dtype=np.float64)


@lru_cache(maxsize=128)
def _cached_voigt_profile(
    wavelength_bytes: bytes,
    center_m: float,
    gaussian_sigma_m: float,
    lorentz_hwhm_m: float,
) -> FloatArray:
    wavelength = np.frombuffer(wavelength_bytes, dtype=np.float64)
    profile = voigt_profile(wavelength, center_m, gaussian_sigma_m, lorentz_hwhm_m)
    profile.setflags(write=False)
    return profile


def intrinsic_spectrum(
    wavelength_m: ArrayLike,
    centers_m: ArrayLike,
    integrated_radiances: ArrayLike,
    gaussian_sigmas_m: ArrayLike,
    lorentz_hwhms_m: ArrayLike,
) -> FloatArray:
    """Sum unit-area line profiles scaled by integrated line radiances."""

    wavelength = _as_float_array(wavelength_m, name="wavelength_m")
    centers = _as_float_array(centers_m, name="centers_m")
    radiances = _as_float_array(integrated_radiances, name="integrated_radiances")
    sigmas = _as_float_array(gaussian_sigmas_m, name="gaussian_sigmas_m")
    gammas = _as_float_array(lorentz_hwhms_m, name="lorentz_hwhms_m")
    if wavelength.ndim != 1 or np.any(np.diff(wavelength) <= 0.0):
        raise ValueError("wavelength_m must be a strictly increasing one-dimensional array")
    sizes = {centers.size, radiances.size, sigmas.size, gammas.size}
    if len(sizes) != 1:
        raise ValueError("all line-parameter arrays must have equal lengths")
    if np.any(radiances < 0.0):
        raise ValueError("integrated radiances must be non-negative")

    wavelength_bytes = np.ascontiguousarray(wavelength, dtype="<f8").tobytes()
    result = np.zeros_like(wavelength)
    for center, radiance, sigma, gamma in zip(
        centers, radiances, sigmas, gammas, strict=True
    ):
        profile = _cached_voigt_profile(
            wavelength_bytes, float(center), float(sigma), float(gamma)
        )
        result += radiance * profile
    return result
