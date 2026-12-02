"""Unweighted deterministic distances, with an analytic nonnegative source scale."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike


@dataclass(frozen=True)
class SavedSpectrumDistance:
    brightness_scale: float
    fixed_sse: float
    profiled_sse: float
    fixed_relative_l2: float
    profiled_relative_l2: float


def compare_saved_spectra(
    query: ArrayLike, candidate: ArrayLike, *, dark_counts: float = 0.0
) -> SavedSpectrumDistance:
    """Compare y=query-dark and x=candidate-dark using a=max(0,x.y/x.x).

    Return raw sums of squares and their L2 norms relative to ||y||. Both signals
    must be finite/nonnegative and nonzero; zero signals have no defined relative
    distance/projection and are rejected. A scalar known dark is never multiplied
    by a. No variance weighting, saturation cap, interpolation or physical fit.
    """
    observed = np.asarray(query, dtype=np.float64)
    alternative = np.asarray(candidate, dtype=np.float64)
    dark = np.asarray(dark_counts, dtype=np.float64)
    if (
        observed.ndim != 1
        or observed.size == 0
        or alternative.shape != observed.shape
        or dark.ndim != 0
        or not np.isfinite(dark)
        or dark < 0
        or not np.isfinite(observed).all()
        or not np.isfinite(alternative).all()
        or np.any(observed < dark)
        or np.any(alternative < dark)
    ):
        raise ValueError("matching finite nonnegative signals and scalar known dark required")
    y, x = observed - dark, alternative - dark
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        ynorm2, xnorm2 = float(y @ y), float(x @ x)
        if not np.isfinite([ynorm2, xnorm2]).all() or min(ynorm2, xnorm2) <= 0:
            raise ValueError("nonzero finite signal energy required")
        scale = max(0.0, float(x @ y) / xnorm2)
        fixed = float(np.sum((y - x) ** 2))
        profiled = float(np.sum((y - scale * x) ** 2))
        relative = np.sqrt([fixed / ynorm2, profiled / ynorm2])
    if not np.isfinite([scale, fixed, profiled, *relative]).all():
        raise ValueError("nonfinite deterministic distance")
    return SavedSpectrumDistance(scale, fixed, profiled, float(relative[0]), float(relative[1]))
