"""Controlled interior grid phase with fixed detector endpoints and optical response."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np

from arspectwin.instrument.general import GeneralSpectrometerModel


def phased_pixel_model(base: GeneralSpectrometerModel, pixel_count: int,
                       phase_fraction: float) -> GeneralSpectrometerModel:
    """Translate interior edges only; first/last pixels absorb endpoint corrections."""
    if (type(pixel_count) is not int or pixel_count < 8
            or not np.isfinite(phase_fraction) or not 0 <= phase_fraction < 1):
        raise ValueError("integer pixel count >=8 and phase fraction in [0,1) required")
    if base.bad_pixel_indices:
        raise ValueError("changed geometry requires explicit bad-pixel remapping")
    edges = np.linspace(base.pixel_edges_m[0], base.pixel_edges_m[-1], pixel_count + 1)
    step = (edges[-1] - edges[0]) / pixel_count
    edges[1:-1] += phase_fraction * step
    return replace(base, pixel_edges_m=edges)


def line_pixel_phases(edges_m: Any, centers_m: Any) -> list[dict[str, Any]]:
    """Actual line-center fractions in their containing pixels, not nominal grid phase."""
    edges, centers = np.asarray(edges_m, float), np.asarray(centers_m, float)
    if (edges.ndim != 1 or edges.size < 3 or centers.ndim != 1 or not centers.size
            or not np.isfinite(edges).all() or not np.isfinite(centers).all()
            or np.any(np.diff(edges) <= 0) or np.any(centers <= edges[0])
            or np.any(centers >= edges[-1])):
        raise ValueError("ordered edges and strictly interior finite centers required")
    index = np.searchsorted(edges, centers, side="right") - 1
    width = edges[index + 1] - edges[index]
    return [dict(line_index=k, line_center_m=float(center), pixel_index=int(i),
                 pixel_width_m=float(w), fraction_from_left_edge=float((center - edges[i]) / w))
            for k, (center, i, w) in enumerate(zip(centers, index, width, strict=True))]
