"""Wavelength-medium and spectral-density coordinate conversions.

Frequency and wavenumber density coordinates use vacuum ``lambda = c / nu``. Standard-air
wavelengths use the explicit dispersion conversion and Jacobian instead.
"""

from __future__ import annotations

from enum import StrEnum

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.constants import c, h

from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.photon_energy import (
    air_to_vacuum_wavelength,
    standard_air_refractive_index,
    standard_air_refractive_index_derivative,
    vacuum_to_air_wavelength,
)

FloatArray = NDArray[np.float64]
_C = float(c)
_H = float(h)


class SpectralDensityUnit(StrEnum):
    """Coordinate in which a spectral density is expressed per unit interval."""

    PER_METRE = "per_metre"
    PER_NANOMETRE = "per_nanometre"
    PER_HERTZ = "per_hertz"
    PER_RADIAN_PER_SECOND = "per_radian_per_second"
    PER_METRE_WAVENUMBER = "per_metre_wavenumber"
    PER_CENTIMETRE_WAVENUMBER = "per_centimetre_wavenumber"


def _validated(wavelength_m: ArrayLike, density: ArrayLike) -> tuple[FloatArray, FloatArray]:
    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    values = np.asarray(density, dtype=np.float64)
    if wavelength.ndim != 1 or values.ndim != 1 or wavelength.shape != values.shape:
        raise ValueError("wavelength and density must be equal-length one-dimensional arrays")
    if wavelength.size < 1:
        raise ValueError("at least one sample is required")
    if not np.all(np.isfinite(wavelength)) or np.any(wavelength <= 0):
        raise ValueError("wavelengths must be finite and positive")
    if not np.all(np.isfinite(values)):
        raise ValueError("density values must be finite")
    return wavelength, values


def _jacobian(wavelength_m: FloatArray, unit: SpectralDensityUnit) -> FloatArray:
    """Magnitude of d(lambda)/d(coordinate) for a density per unit coordinate."""
    wavelength = wavelength_m
    if unit is SpectralDensityUnit.PER_METRE:
        return np.ones_like(wavelength)
    if unit is SpectralDensityUnit.PER_NANOMETRE:
        return np.full_like(wavelength, 1e-9)
    if unit is SpectralDensityUnit.PER_HERTZ:
        return wavelength**2 / _C
    if unit is SpectralDensityUnit.PER_RADIAN_PER_SECOND:
        return wavelength**2 / (2.0 * np.pi * _C)
    if unit is SpectralDensityUnit.PER_METRE_WAVENUMBER:
        return wavelength**2
    if unit is SpectralDensityUnit.PER_CENTIMETRE_WAVENUMBER:
        return 100.0 * wavelength**2
    raise ValueError(f"unsupported density unit: {unit}")


def _coordinate(wavelength_m: FloatArray, unit: SpectralDensityUnit) -> FloatArray:
    wavelength = wavelength_m
    if unit is SpectralDensityUnit.PER_METRE:
        return wavelength
    if unit is SpectralDensityUnit.PER_NANOMETRE:
        return wavelength * 1e9
    if unit is SpectralDensityUnit.PER_HERTZ:
        return _C / wavelength
    if unit is SpectralDensityUnit.PER_RADIAN_PER_SECOND:
        return 2.0 * np.pi * _C / wavelength
    if unit is SpectralDensityUnit.PER_METRE_WAVENUMBER:
        return 1.0 / wavelength
    if unit is SpectralDensityUnit.PER_CENTIMETRE_WAVENUMBER:
        return 1e-2 / wavelength
    raise ValueError(f"unsupported coordinate unit: {unit}")


def convert_wavelength_medium(
    wavelength_m: ArrayLike,
    *,
    source: WavelengthMedium | str,
    target: WavelengthMedium | str,
) -> FloatArray:
    """Convert wavelength coordinates with the standard-air dispersion model."""

    source_medium = WavelengthMedium(source)
    target_medium = WavelengthMedium(target)
    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    if not np.all(np.isfinite(wavelength)) or np.any(wavelength <= 0.0):
        raise ValueError("wavelengths must be finite and positive")
    if source_medium is target_medium:
        return np.asarray(wavelength, dtype=np.float64)
    if source_medium is WavelengthMedium.AIR:
        return air_to_vacuum_wavelength(wavelength)
    return vacuum_to_air_wavelength(wavelength)


def wavelength_medium_jacobian(
    wavelength_m: ArrayLike,
    *,
    source: WavelengthMedium | str,
    target: WavelengthMedium | str,
) -> FloatArray:
    """Return |d(lambda_source)/d(lambda_target)| including air dispersion.

    For ``lambda_air = lambda_vac / n(lambda_vac)`` the air-to-vacuum
    derivative is ``1/n - lambda_vac n'/n**2``; the reverse is its reciprocal.
    """

    source_medium = WavelengthMedium(source)
    target_medium = WavelengthMedium(target)
    if source_medium is target_medium:
        return np.ones_like(np.asarray(wavelength_m, dtype=np.float64))
    target_wavelength = convert_wavelength_medium(
        wavelength_m, source=source_medium, target=target_medium
    )
    if source_medium is WavelengthMedium.VACUUM:
        vacuum = np.asarray(wavelength_m, dtype=np.float64)
    else:
        vacuum = target_wavelength
    refractive_index = standard_air_refractive_index(vacuum)
    derivative = standard_air_refractive_index_derivative(vacuum)
    air_derivative = 1.0 / refractive_index - vacuum * derivative / refractive_index**2
    factor = air_derivative if source_medium is WavelengthMedium.AIR else 1.0 / air_derivative
    return np.asarray(factor, dtype=np.float64)


def convert_spectral_density(
    wavelength_m: ArrayLike,
    density: ArrayLike,
    *,
    wavelength_medium: WavelengthMedium | str,
    source: SpectralDensityUnit | str,
    target: SpectralDensityUnit | str,
) -> tuple[FloatArray, FloatArray]:
    """Return the target coordinate and density, preserving input order.

    The wavelength medium is required because frequency and wavenumber coordinates use
    vacuum wavelength. For air data, convert to vacuum with its density Jacobian first.
    """
    medium = WavelengthMedium(wavelength_medium)
    source_unit = SpectralDensityUnit(source)
    target_unit = SpectralDensityUnit(target)
    wavelength_only_units = {
        SpectralDensityUnit.PER_METRE,
        SpectralDensityUnit.PER_NANOMETRE,
    }
    if medium is WavelengthMedium.AIR and (
        source_unit not in wavelength_only_units or target_unit not in wavelength_only_units
    ):
        raise ValueError("frequency and wavenumber density coordinates require vacuum wavelengths")
    wavelength, values = _validated(wavelength_m, density)
    converted = values * (_jacobian(wavelength, target_unit) / _jacobian(wavelength, source_unit))
    return _coordinate(wavelength, target_unit), converted


def integrate_spectral_density(coordinate: ArrayLike, density: ArrayLike) -> float:
    """Integrate a density over its coordinate, sorting descending axes first."""
    axis = np.asarray(coordinate, dtype=np.float64)
    values = np.asarray(density, dtype=np.float64)
    if axis.ndim != 1 or values.ndim != 1 or axis.shape != values.shape:
        raise ValueError("coordinate and density must be equal-length one-dimensional arrays")
    if axis.size < 2:
        raise ValueError("at least two samples are required for integration")
    if not np.all(np.isfinite(axis)) or not np.all(np.isfinite(values)):
        raise ValueError("coordinate and density must be finite")
    order = np.argsort(axis)
    return float(np.trapezoid(values[order], axis[order]))


def _radiance_pair(wavelength_m: ArrayLike, radiance: ArrayLike) -> tuple[FloatArray, FloatArray]:
    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    values = np.asarray(radiance, dtype=np.float64)
    if wavelength.ndim != 1 or values.ndim != 1 or wavelength.shape != values.shape:
        raise ValueError("wavelength and radiance must be equal-length one-dimensional arrays")
    if not np.all(np.isfinite(wavelength)) or np.any(wavelength <= 0):
        raise ValueError("wavelengths must be finite and positive")
    if not np.all(np.isfinite(values)):
        raise ValueError("radiance values must be finite")
    return wavelength, values


def energy_radiance_to_photon_radiance(
    wavelength_m: ArrayLike, energy_radiance: ArrayLike
) -> FloatArray:
    """Convert energy radiance to photon radiance by dividing by photon energy."""
    wavelength, values = _radiance_pair(wavelength_m, energy_radiance)
    return np.asarray(values * wavelength / (_H * _C), dtype=np.float64)


def photon_radiance_to_energy_radiance(
    wavelength_m: ArrayLike, photon_radiance: ArrayLike
) -> FloatArray:
    """Convert photon radiance to energy radiance by multiplying by photon energy."""
    wavelength, values = _radiance_pair(wavelength_m, photon_radiance)
    return np.asarray(values * _H * _C / wavelength, dtype=np.float64)
