"""Disjoint detector-window accounting, reusing the existing band partition."""

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.identifiability.spectral_residual_attribution import partition_wavelength_bands

FEATURES = ("750.3869", "751.4652", "811.5311", "other")
EDGES_NM = (650.0, 749.9869, 750.7869, 751.0652, 751.8652, 811.1311, 811.9311, 1100.0)


def feature_window_sse(
    wavelength_nm: ArrayLike, residual: ArrayLike
) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
    """Three center±0.4nm windows plus complement; no pixel omitted or counted twice.

    Window edges are left-inclusive/right-exclusive; the detector's1100nm edge
    belongs to the complement. Windows are pixel accounting, not line separation.
    """
    with np.errstate(over="ignore", invalid="ignore"):
        squared = np.asarray(residual, dtype=np.float64) ** 2
    totals, counts = partition_wavelength_bands(wavelength_nm, squared, EDGES_NM)
    return (
        np.array([totals[1], totals[3], totals[5], totals[[0, 2, 4, 6]].sum()]),
        np.array([counts[1], counts[3], counts[5], counts[[0, 2, 4, 6]].sum()], dtype=np.int64),
    )
