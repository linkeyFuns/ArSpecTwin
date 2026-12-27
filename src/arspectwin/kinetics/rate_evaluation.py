# ruff: noqa: E501
"""Canonical SI rate evaluation for state-resolved CR datasets.

One interpolation and unit-normalization path is shared by the solver and metrics:
transitions (s^-1), two-body collisions (m^3/s or cm^3/s) and three-body processes
(m^6/s or cm^6/s). Rates outside the tabulated/applicability temperature range raise
unless extrapolation is explicitly requested; no silent clamping is performed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import KineticProcess

SUPPORTED_COEFFICIENT_UNITS = ("m3/s", "m6/s", "cm3/s", "cm6/s")
UNIT_DENSITY_POWER: dict[str, int] = {"s-1": 0, "m3/s": 1, "m6/s": 2}
MCELROY_SOURCE_ID = "mcelroy-2024-ar2-adf04"
MCELROY_TEMPERATURE_POLICY = "mcelroy-tabulated-nodes/1"


@dataclass(frozen=True)
class RateEvaluation:
    """Normalized rate coefficient and its electron-density factor."""

    process_id: str
    coefficient_si: float
    canonical_unit: str
    density_power: int
    temperature_eV: float
    grid_min_eV: float | None = None
    grid_max_eV: float | None = None
    temperature_in_table: bool | None = None
    temperature_in_applicability: bool | None = None
    interpolation: str = "linear"
    extrapolation_used: bool = False

    def per_second(self, ne_m3: float) -> float:
        ne = float(ne_m3)
        if not math.isfinite(ne) or ne < 0.0:
            raise ValueError(f"electron density must be finite nonnegative: {ne_m3}")
        if self.density_power == 0:
            return self.coefficient_si
        if self.coefficient_si == 0.0:
            return 0.0
        return self.coefficient_si * (ne ** self.density_power)


def canonical_unit_for_process(process: KineticProcess) -> tuple[str, int]:
    if process.quantity == "effective_cr_rate":
        raise ValueError("effective CR coefficients must stay separate from the state-resolved solver")
    if process.axis != "electron_temperature_eV":
        raise ValueError(f"unsupported non-thermal kinetic process: {process.process_id}")
    if process.kind == "recombination" and process.recombination_mechanism == "three_body":
        return "m6/s", 2
    if process.kind == "recombination" and process.recombination_mechanism == "effective":
        raise ValueError("effective recombination coefficients must stay separate from the state-resolved solver")
    return "m3/s", 1


def _linear_extrapolate(x: float, xs: np.ndarray, ys: np.ndarray) -> float:
    if len(xs) < 2:
        raise ValueError("cannot extrapolate a single-point rate table without explicit model")
    if x <= xs[0]:
        x0, x1, y0, y1 = xs[0], xs[1], ys[0], ys[1]
    else:
        x0, x1, y0, y1 = xs[-2], xs[-1], ys[-2], ys[-1]
    return float(y0 + (x - x0) * (y1 - y0) / (x1 - x0))


def evaluate_kinetic_process(
    process: KineticProcess,
    te_eV: float,
    *,
    allow_extrapolation: bool = False,
) -> RateEvaluation:
    """Evaluate a tabulated kinetic process in canonical SI units.

    ``values_si()`` performs the single cm->m conversion; the density power is derived
    from the process mechanism/quantity, never from caller assumptions.
    """
    te = float(te_eV)
    if not math.isfinite(te) or te <= 0.0:
        raise ValueError(f"electron temperature must be finite positive: {te_eV}")
    canonical_unit, power = canonical_unit_for_process(process)
    values = np.asarray(process.values_si(), dtype=np.float64)
    grid = np.asarray(process.grid_eV, dtype=np.float64)
    if values.shape != grid.shape or len(grid) == 0:
        raise ValueError(f"rate table shape mismatch for {process.process_id}")
    if not np.all(np.isfinite(values)) or np.any(values < 0.0):
        raise ValueError(f"rate table contains non-finite or negative values: {process.process_id}")
    lo, hi = float(grid[0]), float(grid[-1])
    app = process.applicability
    app_lo = float(app.temperature_min_eV) if app and app.temperature_min_eV is not None else lo
    app_hi = float(app.temperature_max_eV) if app and app.temperature_max_eV is not None else hi
    domain_lo, domain_hi = max(lo, app_lo), min(hi, app_hi)
    if domain_hi < domain_lo:
        raise ValueError(f"empty rate applicability domain for {process.process_id}")
    tol = 1e-12 * max(abs(domain_hi), 1.0)
    in_domain = domain_lo - tol <= te <= domain_hi + tol
    if process.source_id == MCELROY_SOURCE_ID:
        if not in_domain or te not in process.grid_eV:
            nodes = ", ".join(f"{node:g}" for node in process.grid_eV if domain_lo <= node <= domain_hi)
            raise ValueError(
                f"temperature {te:g} eV is not a verified McElroy temperature node; "
                f"allowed nodes (eV): {nodes} ({MCELROY_TEMPERATURE_POLICY})"
            )
        coefficient = float(values[process.grid_eV.index(te)])
        method = MCELROY_TEMPERATURE_POLICY
    elif not in_domain:
        if not allow_extrapolation:
            raise ValueError(
                f"temperature {te:g} eV outside rate domain [{domain_lo:g}, {domain_hi:g}] eV "
                f"for {process.process_id}"
            )
        if len(grid) == 1:
            raise ValueError(f"single-point rate table cannot be extrapolated: {process.process_id}")
        coefficient = _linear_extrapolate(te, grid, values)
        method = "explicit_linear_extrapolation"
    elif len(grid) == 1:
        if abs(te - float(grid[0])) > tol and not allow_extrapolation:
            raise ValueError(f"single-point rate table requires exact temperature: {process.process_id}")
        coefficient = float(values[0])
        method = "constant_single_point"
    else:
        coefficient = float(np.interp(te, grid, values))
        method = "linear"
    if not math.isfinite(coefficient) or coefficient < 0.0:
        raise ValueError(f"evaluated rate is not finite nonnegative: {process.process_id}")
    return RateEvaluation(
        process_id=process.process_id,
        coefficient_si=coefficient,
        canonical_unit=canonical_unit,
        density_power=power,
        temperature_eV=te,
        grid_min_eV=lo,
        grid_max_eV=hi,
        temperature_in_table=lo - tol <= te <= hi + tol,
        temperature_in_applicability=app_lo - tol <= te <= app_hi + tol,
        interpolation=method,
        extrapolation_used=not in_domain,
    )


def evaluate_process_rate(process: Any, te_eV: float, *, allow_extrapolation: bool = False) -> RateEvaluation:
    """Alias for callers that pass contract objects from the atomic layer."""
    return evaluate_kinetic_process(process, te_eV, allow_extrapolation=allow_extrapolation)


def interpolate_rate_curve_loglog(
    source_temperature_eV: Any,
    source_rate_si: Any,
    target_temperature_eV: Any,
    *,
    allow_extrapolation: bool = False,
) -> np.ndarray:
    """Interpolate tabulated collisional rate coefficients in log-log space.

    Used only during data intake (FAC table temperatures -> canonical solver grid).
    Target temperatures outside the source table raise unless extrapolation is explicit.
    """
    x_src = np.asarray(source_temperature_eV, dtype=np.float64)
    y_src = np.asarray(source_rate_si, dtype=np.float64)
    x_tgt = np.asarray(target_temperature_eV, dtype=np.float64)
    if x_src.ndim != 1 or y_src.shape != x_src.shape or x_tgt.ndim != 1:
        raise ValueError("rate curve arrays must be one-dimensional and matching")
    if len(x_src) < 2 or np.any(np.diff(x_src) <= 0.0) or np.any(x_src <= 0.0):
        raise ValueError("source temperature grid must be strictly increasing and positive")
    if np.any(~np.isfinite(y_src)) or np.any(y_src < 0.0) or np.any(~np.isfinite(x_tgt)) or np.any(x_tgt <= 0.0):
        raise ValueError("rate curve values/targets must be finite nonnegative")
    if not allow_extrapolation and (np.any(x_tgt < x_src[0]) or np.any(x_tgt > x_src[-1])):
        raise ValueError("target temperature outside source rate table; explicit extrapolation required")
    if np.all(y_src <= 0.0):
        return np.zeros_like(x_tgt)
    floor = max(float(np.max(y_src)) * 1e-300, 1e-300)
    log_xs = np.log(x_src)
    log_ys = np.log(np.maximum(y_src, floor))
    log_tgt = np.log(x_tgt)
    out = np.interp(log_tgt, log_xs, log_ys)
    if allow_extrapolation:
        low_mask = x_tgt < x_src[0]
        high_mask = x_tgt > x_src[-1]
        if np.any(low_mask):
            slope = (log_ys[1] - log_ys[0]) / (log_xs[1] - log_xs[0])
            out[low_mask] = log_ys[0] + slope * (log_tgt[low_mask] - log_xs[0])
        if np.any(high_mask):
            slope = (log_ys[-1] - log_ys[-2]) / (log_xs[-1] - log_xs[-2])
            out[high_mask] = log_ys[-1] + slope * (log_tgt[high_mask] - log_xs[-1])
    result = np.exp(out)
    return np.asarray(np.maximum(result, 0.0), dtype=np.float64)


def evaluate_radiative_rate(transition: Any) -> RateEvaluation:
    """Return the spontaneous-emission s^-1 coefficient (density power 0)."""
    a_s = float(transition.einstein_a_s)
    if not math.isfinite(a_s) or a_s <= 0.0:
        raise ValueError(f"Einstein A must be finite positive: {getattr(transition, 'transition_id', '')}")
    return RateEvaluation(
        process_id=str(getattr(transition, "transition_id", "radiative")),
        coefficient_si=a_s,
        canonical_unit="s-1",
        density_power=0,
        temperature_eV=float("nan"),
        interpolation="spontaneous",
    )
