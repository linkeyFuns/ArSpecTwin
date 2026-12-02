"""Additive accounting of saved deterministic residuals, without refitting."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray


@dataclass(frozen=True)
class ResidualAttribution:
    residual: NDArray[np.float64]
    squared_residual: NDArray[np.float64]
    sse_fraction: NDArray[np.float64]
    total_sse: float
    query_energy: float
    relative_l2: float


def decompose_residual(
    query: ArrayLike, candidate: ArrayLike, brightness_scale: float, *, dark_counts: float = 0.0
) -> ResidualAttribution:
    """Use r=(query-dark)-a*(candidate-dark); a is supplied, never estimated.

    Each squared component contributes additively to total SSE. An exact fit
    returns zero fractions by convention rather than undefined 0/0 values.
    Signals follow the ideal nonnegative, known-dark contract of saved spectra.
    """
    y0, x0 = np.asarray(query, dtype=np.float64), np.asarray(candidate, dtype=np.float64)
    a, dark = np.asarray(brightness_scale), np.asarray(dark_counts)
    if (
        y0.ndim != 1
        or not y0.size
        or x0.shape != y0.shape
        or a.ndim != 0
        or dark.ndim != 0
        or isinstance(brightness_scale, (bool, np.bool_))
        or not np.isfinite([a, dark]).all()
        or a < 0
        or dark < 0
        or not np.isfinite(y0).all()
        or not np.isfinite(x0).all()
        or np.any(y0 < dark)
        or np.any(x0 < dark)
    ):
        raise ValueError("matching finite ideal signals and nonnegative scalar scale/dark required")
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        y, x = y0 - dark, x0 - dark
        residual = y - a * x
        squared = residual**2
        total, energy = float(squared.sum()), float(y @ y)
        if not np.isfinite([total, energy]).all() or energy <= 0:
            raise ValueError("finite SSE and positive query signal energy required")
        fractions = squared / total if total > 0 else np.zeros_like(squared)
        relative = float(np.sqrt(total / energy))
    if not np.isfinite(relative):
        raise ValueError("finite relative residual required")
    return ResidualAttribution(residual, squared, fractions, total, energy, relative)


def partition_wavelength_bands(
    wavelength_nm: ArrayLike, squared_residual: ArrayLike, edges_nm: ArrayLike
) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
    """Partition every pixel once: [left,right), with the last edge included.

    This is a disjoint detector-coordinate accounting, not a physical assignment
    to individual transitions. Pixel-center membership is used without resampling.
    """
    axis = np.asarray(wavelength_nm, dtype=np.float64)
    squared = np.asarray(squared_residual, dtype=np.float64)
    edges = np.asarray(edges_nm, dtype=np.float64)
    if (
        axis.ndim != 1
        or not axis.size
        or squared.shape != axis.shape
        or edges.ndim != 1
        or edges.size < 2
        or not np.isfinite(axis).all()
        or not np.isfinite(edges).all()
        or not np.isfinite(squared).all()
        or np.any(squared < 0)
        or np.any(np.diff(axis) <= 0)
        or np.any(np.diff(edges) <= 0)
        or axis[0] < edges[0]
        or axis[-1] > edges[-1]
    ):
        raise ValueError(
            "increasing finite axis, covering edges and nonnegative squared values required"
        )
    membership = np.minimum(np.searchsorted(edges, axis, side="right") - 1, len(edges) - 2)
    totals = np.bincount(membership, weights=squared, minlength=len(edges) - 1)
    counts = np.bincount(membership, minlength=len(edges) - 1).astype(np.int64)
    return totals, counts
