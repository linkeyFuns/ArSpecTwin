"""Profiled local refinement and compiled fixed-Te CR pixel response."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import least_squares

from arspectwin.kinetics.system import PopulationConstraint, RateSystem, solve_population
from arspectwin.kinetics.temperature_population_grid import population_diagnostics

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class FixedTeCRResponse:
    """Four matrices: electrons at ne1e16,fixed radiation,beta1s4*A,beta1s2*A."""

    state_ids: tuple[str, ...]
    matrices_s: FloatArray
    state_measurement_rate: FloatArray

    def signal(self, log_parameters: FloatArray) -> FloatArray:
        p = np.asarray(log_parameters, dtype=float)
        if p.shape != (3,) or not np.isfinite(p).all():
            raise ValueError("three finite log10(ne,beta1s4,beta1s2) parameters required")
        weights = np.array([10.0 ** (p[0] - 16), 1.0, 10.0 ** p[1], 10.0 ** p[2]])
        matrix = np.einsum("k,kij->ij", weights, self.matrices_s)
        system = RateSystem(self.state_ids, matrix, np.zeros(len(self.state_ids)))
        population = solve_population(system, PopulationConstraint(1.0)).population_m3
        population_diagnostics(system, population)
        return np.asarray(population @ self.state_measurement_rate, dtype=float)


@dataclass(frozen=True)
class ProfiledRefinement:
    log_parameters: FloatArray
    initial_sse: float
    weighted_sse: float
    brightness_scale: float
    optimizer_success: bool
    optimizer_status: int
    optimizer_message: str
    forward_calls: int
    nfev: int
    active_bounds: tuple[int, ...]
    jacobian_singular_values: tuple[float, ...]
    selected_from: str


def refine_profiled_counts(
    forward: Callable[[FloatArray], FloatArray],
    target: FloatArray,
    variance: FloatArray,
    headroom: FloatArray,
    initial: FloatArray,
    lower: FloatArray,
    upper: FloatArray,
    *,
    max_nfev: int = 80,
) -> ProfiledRefinement:
    """Local least squares with analytic nonnegative shared brightness at fixed weights.

    Keep the best valid point visited,including the seed.A failed optimizer remains
    explicitly failed even when an intermediate point reduces SSE.Forward exceptions
    are recorded after a valid initial evaluation;invalid initial inputs raise.
    Normalize residuals by the initial norm only for solver stopping/scaling;
    returned scores are always original weighted SSE.No global-minimum claim.
    """
    arrays = [np.asarray(v, dtype=float) for v in (target, variance, headroom)]
    y, v, h = arrays
    initial, lower, upper = (np.asarray(a, dtype=float) for a in (initial, lower, upper))
    if (
        y.ndim != 1
        or not y.size
        or any(a.shape != y.shape or not np.isfinite(a).all() for a in arrays)
        or np.any(v <= 0)
        or np.any(h <= 0)
        or initial.ndim != 1
        or initial.size == 0
        or any(
            a.shape != initial.shape or not np.isfinite(a).all() for a in (initial, lower, upper)
        )
        or np.any(lower >= upper)
        or np.any(initial < lower)
        or np.any(initial > upper)
        or not isinstance(max_nfev, int)
        or max_nfev < 1
    ):
        raise ValueError("finite weighted observations and feasible bounded parameters required")
    calls = 0
    best_score = float("inf")
    best_parameters = initial.copy()
    best_scale = 0.0

    def evaluate(parameters: FloatArray) -> FloatArray:
        nonlocal calls, best_score, best_parameters, best_scale
        calls += 1
        x = np.asarray(forward(parameters), dtype=float)
        if x.shape != y.shape or not np.isfinite(x).all() or np.any(x < 0) or not np.any(x > 0):
            raise ValueError("finite nonnegative nonzero template signal required")
        denominator = float(np.sum(x * x / v))
        raw = float(np.sum(x * y / v)) / denominator
        cap = float(np.nextafter(np.min(h[x > 0] / x[x > 0]), 0))
        scale = min(max(raw, 0), cap)
        residual = (y - scale * x) / np.sqrt(v)
        score = float(residual @ residual)
        if not np.isfinite([denominator, scale, score]).all() or denominator <= 0:
            raise ValueError("nonfinite profiled fit")
        if score < best_score:
            best_score, best_parameters, best_scale = score, parameters.copy(), scale
        return residual

    first = evaluate(initial)
    initial_score = float(first @ first)
    normalization = max(float(np.linalg.norm(first)), np.finfo(float).eps)
    success, status, message, nfev = False, -1, "", 0
    bounds = tuple(0 for _ in initial)
    singular: tuple[float, ...] = ()
    try:
        result = least_squares(
            lambda p: evaluate(p) / normalization,
            initial,
            bounds=(lower, upper),
            ftol=1e-8,
            xtol=1e-8,
            gtol=1e-8,
            max_nfev=max_nfev,
        )
        success, status, message, nfev = (
            bool(result.success),
            int(result.status),
            str(result.message),
            int(result.nfev),
        )
        bounds = tuple(int(i) for i in result.active_mask)
        singular = tuple(float(s) for s in np.linalg.svd(result.jac, compute_uv=False))
    except Exception as error:
        message = type(error).__name__ + ": " + str(error)
    return ProfiledRefinement(
        best_parameters,
        initial_score,
        best_score,
        best_scale,
        success,
        status,
        message,
        calls,
        nfev,
        bounds,
        singular,
        "initial" if np.array_equal(best_parameters, initial) else "visited_point",
    )
