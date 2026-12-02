"""Uniform emission and absorption along one ray on a common spectral grid."""

import numpy as np
from numpy.typing import ArrayLike, NDArray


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
