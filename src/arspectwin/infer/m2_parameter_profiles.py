"""Finite-start fixed-coordinate profiles, without confidence-interval claims."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from arspectwin.infer.m2_continuous_refinement import FloatArray, ProfiledRefinement
from arspectwin.infer.m2_continuous_refinement import refine_profiled_counts as refine


@dataclass(frozen=True)
class FixedCoordinateFit:
    """Full best-visited parameters and the optimizer's free-coordinate diagnostics."""

    parameters: FloatArray
    fit: ProfiledRefinement


def refine_fixed_coordinate(
    forward: Callable[[FloatArray], FloatArray],
    target: FloatArray,
    variance: FloatArray,
    headroom: FloatArray,
    initial: FloatArray,
    lower: FloatArray,
    upper: FloatArray,
    *,
    axis: int,
    value: float,
    max_nfev: int = 80,
) -> FixedCoordinateFit:
    """Fix one coordinate exactly and locally refine the others with shared brightness.

    Coordinates have the caller's units (here log10 parameters). The initial full
    vector must be feasible; its fixed coordinate is replaced before evaluation.
    Failed attempts retain the original optimizer's explicit status. The best
    visited full parameters need not be the endpoint described by fit diagnostics.
    """
    initial, lower, upper = (np.asarray(a, dtype=float) for a in (initial, lower, upper))
    if (
        initial.ndim != 1
        or initial.size < 2
        or any(
            a.shape != initial.shape or not np.isfinite(a).all() for a in (initial, lower, upper)
        )
        or np.any(lower >= upper)
        or np.any(initial < lower)
        or np.any(initial > upper)
        or type(axis) is not int
        or not 0 <= axis < initial.size
        or not np.isfinite(value)
    ):
        raise ValueError("feasible full vectors and a finite valid fixed coordinate required")
    if not lower[axis] <= value <= upper[axis]:
        raise ValueError("fixed coordinate outside bounds")
    free = np.arange(initial.size) != axis

    def expand(parameters: FloatArray) -> FloatArray:
        full = initial.copy()
        full[axis], full[free] = value, parameters
        return full

    fit = refine(
        lambda p: forward(expand(p)),
        target,
        variance,
        headroom,
        initial[free],
        lower[free],
        upper[free],
        max_nfev=max_nfev,
    )
    return FixedCoordinateFit(expand(fit.log_parameters), fit)
