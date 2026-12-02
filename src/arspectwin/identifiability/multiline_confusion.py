"""Finite-library line-shape separation with an unconstrained common brightness.

This is deterministic template mismatch, not noise likelihood or structural
identifiability. All selected lines have equal log-residual importance.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class TemperatureAlternatives:
    nearest_indices: NDArray[np.int64]
    log_distances: FloatArray
    compared_unordered_pairs: int


def profiled_shape_distances(radiances: ArrayLike) -> FloatArray:
    """Return d(i,j)=min_c max_l |ln I_il-ln I_jl-c| for all saved pairs.

    The Chebyshev optimum is half the range of the line-wise log ratios;
    its offset c is their midrange. Thus exp(d) is the smallest symmetric
    multiplicative mismatch factor after free positive brightness scaling.
    Store d, not exp(d), so even extreme positive spectra remain representable.
    """
    values = np.asarray(radiances, dtype=np.float64)
    if (
        values.ndim != 2
        or values.shape[0] < 2
        or values.shape[1] < 2
        or not np.all(np.isfinite(values))
        or np.any(values <= 0)
    ):
        raise ValueError("at least two samples and two positive finite line radiances required")
    logs = np.log(values)
    # Remove a row constant first; the range is independent of this reference.
    logs = logs - logs[:, :1]
    lower = np.full((len(logs), len(logs)), np.inf)
    upper = np.full_like(lower, -np.inf)
    for line in logs.T:
        delta = line[:, None] - line[None, :]
        np.minimum(lower, delta, out=lower)
        np.maximum(upper, delta, out=upper)
    return np.asarray((upper - lower) * 0.5, dtype=np.float64)


def nearest_temperature_alternatives(
    distances: ArrayLike,
    *,
    temperature_eV: ArrayLike,
    electron_density_m3: ArrayLike,
    density_known: bool,
) -> TemperatureAlternatives:
    """Nearest different sampled Te; restrict exact ne only when explicitly known.

    Same-temperature alternatives are excluded even when onset or beta differs.
    Equal minima use the first input index. Every sample needs an eligible
    alternative; absent coverage raises rather than certifying separation.
    """
    d = np.asarray(distances, dtype=np.float64)
    temp = np.asarray(temperature_eV, dtype=np.float64)
    density = np.asarray(electron_density_m3, dtype=np.float64)
    if (
        d.ndim != 2
        or d.shape[0] < 2
        or d.shape[0] != d.shape[1]
        or temp.shape != (len(d),)
        or density.shape != temp.shape
        or type(density_known) is not bool
        or not np.all(np.isfinite(d))
        or np.any(d < 0)
        or not np.array_equal(d, d.T)
        or np.any(d.diagonal() != 0)
        or not np.all(np.isfinite(temp))
        or np.any(temp <= 0)
        or not np.all(np.isfinite(density))
        or np.any(density <= 0)
    ):
        raise ValueError(
            "symmetric distance matrix,positive sample coordinates and boolean mode required"
        )
    allowed = temp[:, None] != temp[None, :]
    if density_known:
        allowed &= density[:, None] == density[None, :]
    if not np.all(allowed.any(axis=1)):
        raise ValueError(
            "every sample needs a different-temperature alternative in the selected domain"
        )
    eligible = np.where(allowed, d, np.inf)
    nearest = np.asarray(np.argmin(eligible, axis=1), dtype=np.int64)
    return TemperatureAlternatives(
        nearest,
        np.asarray(eligible[np.arange(len(d)), nearest], dtype=np.float64),
        int(np.count_nonzero(np.triu(allowed, k=1))),
    )
