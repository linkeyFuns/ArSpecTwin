"""Geometric band-integral bounds for nonnegative expected pixel signals."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike


@dataclass(frozen=True)
class BandIntegralBounds:
    lower_counts: float
    upper_counts: float
    fully_contained_pixels: int
    intersecting_pixels: int


def expected_band_integral_bounds(
    pixel_edges_nm: ArrayLike,
    expected_counts: ArrayLike,
    expected_background_counts: ArrayLike,
    *,
    band_min_nm: float,
    band_max_nm: float,
    assume_nonnegative_net_density: bool,
) -> BandIntegralBounds:
    """Bound the band integral without assuming a shape inside edge pixels.

    Each expected count is a pixel integral, and background is a known expected
    per-pixel integral (scalar or matching vector). The caller must justify that
    the continuous background-subtracted signal is nonnegative everywhere;
    nonnegative pixel sums alone cannot establish that property. Results are not
    confidence intervals and do not separate neighboring lines.
    """
    if assume_nonnegative_net_density is not True:
        raise ValueError("caller must explicitly assume nonnegative continuous net density")
    edges = np.asarray(pixel_edges_nm, dtype=float)
    counts = np.asarray(expected_counts, dtype=float)
    background = np.asarray(expected_background_counts, dtype=float)
    if (
        edges.ndim != 1
        or counts.ndim != 1
        or edges.size != counts.size + 1
        or counts.size == 0
        or not np.isfinite(edges).all()
        or not np.isfinite(counts).all()
        or np.any(np.diff(edges) <= 0)
        or np.any(counts < 0)
        or background.ndim not in (0, 1)
        or (background.ndim == 1 and background.shape != counts.shape)
        or not np.isfinite(background).all()
        or np.any(background < 0)
        or not np.isfinite([band_min_nm, band_max_nm]).all()
        or not edges[0] <= band_min_nm < band_max_nm <= edges[-1]
    ):
        raise ValueError("invalid pixel geometry, expected counts, background or band")
    net = counts - background
    if np.any(net < 0):
        raise ValueError("negative net pixel count conflicts with nonnegative-density assumption")
    contained = (edges[:-1] >= band_min_nm) & (edges[1:] <= band_max_nm)
    intersecting = (edges[1:] > band_min_nm) & (edges[:-1] < band_max_nm)
    return BandIntegralBounds(
        lower_counts=float(net[contained].sum()),
        upper_counts=float(net[intersecting].sum()),
        fully_contained_pixels=int(contained.sum()),
        intersecting_pixels=int(intersecting.sum()),
    )
