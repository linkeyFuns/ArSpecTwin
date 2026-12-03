"""Uniform emission and absorption along one ray on a common spectral grid."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.schemas import WavelengthMedium

FloatArray = NDArray[np.float64]


def propagate_uniform_slab(
    thin_spectral_radiance: ArrayLike,
    optical_depth: ArrayLike,
    *,
    incident_spectral_radiance: ArrayLike = 0.0,
) -> NDArray[np.float64]:
    """Return the emergent spectral radiance from a uniform, non-scattering slab.

    The arguments are j * path length, dimensionless absorption depth, and
    radiance entering the back of the slab. Use one spectral-density convention
    for both radiances, e.g. W m^-2 sr^-1 m^-1. Arrays must be aligned on the
    same grid and have the same shape. Scalars apply to every sample.

    Optical depth is supplied by the caller. Negative absorption (gain) and
    scattering are outside the model. Apply this operator before the instrument
    response and pixel integration.
    """
    thin = np.asarray(thin_spectral_radiance, dtype=np.float64)
    depth = np.asarray(optical_depth, dtype=np.float64)
    incident = np.asarray(incident_spectral_radiance, dtype=np.float64)
    shapes = set()
    for label, values in (
        ("thin_spectral_radiance", thin),
        ("optical_depth", depth),
        ("incident_spectral_radiance", incident),
    ):
        if not values.size or not np.isfinite(values).all() or np.any(values < 0):
            raise ValueError(f"{label} must be nonempty, finite and nonnegative")
        if values.ndim:
            shapes.add(values.shape)
    if len(shapes) > 1:
        raise ValueError("spectral arrays must have the same shape")

    # expm1 evaluates 1 - exp(-depth) without subtracting nearly equal numbers.
    slab_factor = np.divide(-np.expm1(-depth), depth, out=np.ones_like(depth), where=depth > 0)
    with np.errstate(over="ignore"):
        emerged = incident * np.exp(-depth) + thin * slab_factor
    if not np.isfinite(emerged).all():
        raise ValueError("emergent spectral radiance exceeds the finite range")
    return np.asarray(emerged, dtype=np.float64)


@dataclass(frozen=True)
class GridUniformSlabTransfer:
    wavelength_m: FloatArray
    wavelength_medium: WavelengthMedium
    optical_depth: FloatArray
    emergent_spectral_radiance: FloatArray


def propagate_uniform_slab_on_grid(
    wavelength_m: ArrayLike,
    thin_spectral_radiance: ArrayLike,
    optical_depth: ArrayLike | None,
    *,
    wavelength_medium: WavelengthMedium | str,
    incident_spectral_radiance: ArrayLike | float = 0.0,
) -> GridUniformSlabTransfer:
    """Apply the slab operator on an explicitly declared wavelength coordinate."""

    medium = WavelengthMedium(wavelength_medium)
    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    if (
        wavelength.ndim != 1
        or wavelength.size < 2
        or not np.all(np.isfinite(wavelength))
        or np.any(wavelength <= 0.0)
        or np.any(np.diff(wavelength) <= 0.0)
    ):
        raise ValueError("wavelength_m must be a positive strictly increasing one-dimensional grid")
    thin = np.asarray(thin_spectral_radiance, dtype=np.float64)
    if thin.shape != wavelength.shape:
        raise ValueError("thin spectral radiance must match the wavelength grid")
    if optical_depth is None:
        raise ValueError("optical_depth is required; unprovided absorption is not zero")
    try:
        depth = np.broadcast_to(np.asarray(optical_depth, dtype=np.float64), wavelength.shape)
    except ValueError as error:
        raise ValueError(
            "optical_depth is not broadcast-compatible with the wavelength grid"
        ) from error
    emerged = propagate_uniform_slab(
        thin,
        depth,
        incident_spectral_radiance=incident_spectral_radiance,
    )
    return GridUniformSlabTransfer(
        wavelength_m=wavelength,
        wavelength_medium=medium,
        optical_depth=np.asarray(depth, dtype=np.float64),
        emergent_spectral_radiance=emerged,
    )
