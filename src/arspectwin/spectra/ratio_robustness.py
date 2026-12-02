"""Finite-grid physics-only ratio screening, not uncertainty or inference accuracy."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from arspectwin.schemas import AtomicSnapshot, Transition, WavelengthMedium


@dataclass(frozen=True)
class RatioScore:
    eligible: bool
    monotonic_direction: str
    worst_nuisance_ratio_factor: float
    min_temperature_log_span: float
    confounding_score: float | None
    rejection_reasons: tuple[str, ...]


def representative_branches(
    atomic: AtomicSnapshot,
    *,
    wavelength_min_nm: float,
    wavelength_max_nm: float,
) -> tuple[Transition, ...]:
    """One strongest A*energy branch per upper state inside a declared AIR band.

    Avoid selecting numerous exact branching-ratio copies as independent
    diagnostics. Brightness ranking is relative within one upper state only.
    """
    if (
        not all(math.isfinite(x) and x > 0 for x in (wavelength_min_nm, wavelength_max_nm))
        or wavelength_min_nm >= wavelength_max_nm
        or any(t.wavelength_medium != WavelengthMedium.AIR for t in atomic.transitions)
    ):
        raise ValueError("ordered finite positive air-wavelength bounds and air branches required")
    levels = {level.level_id: level for level in atomic.levels}
    best: dict[str, tuple[float, Transition]] = {}
    for t in atomic.transitions:
        if not wavelength_min_nm <= t.wavelength_nm <= wavelength_max_nm:
            continue
        energy = levels[t.upper_level_id].energy_eV - levels[t.lower_level_id].energy_eV
        weight = t.einstein_a_s * energy
        if not math.isfinite(weight) or weight <= 0:
            raise ValueError("positive finite emission weight required")
        if t.upper_level_id not in best or weight > best[t.upper_level_id][0]:
            best[t.upper_level_id] = (weight, t)
    return tuple(
        sorted(
            (item[1] for item in best.values()), key=lambda t: (t.wavelength_nm, t.transition_id)
        )
    )


def evaluate_ratio(
    radiances: ArrayLike,
    *,
    temperature_eV: tuple[float, ...],
    upper_state_ids: tuple[str, ...],
    numerator_index: int,
    denominator_index: int,
    min_endpoint_ratio_change: float,
    max_nuisance_ratio_factor: float,
) -> RatioScore:
    """Axes=(density,temperature,nuisance,line); density also enters nuisance width.

    Require one common strict monotonic direction at ALL sampled density/nuisance
    paths,minimum endpoint response,and a bounded max/min envelope at each Te.
    No interpolation,probability weights,noise model or continuous monotonicity.
    """
    z = np.asarray(radiances, dtype=float)
    temperature = np.asarray(temperature_eV, dtype=float)
    if (
        z.ndim != 4
        or any(n < 1 for n in z.shape)
        or z.shape[-1] < 2
        or z.shape[1] < 3
        or temperature.shape != (z.shape[1],)
        or not np.all(np.isfinite(temperature))
        or np.any(temperature <= 0)
        or np.any(np.diff(temperature) <= 0)
        or not np.all(np.isfinite(z))
        or np.any(z <= 0)
        or len(upper_state_ids) != z.shape[-1]
        or any(not s.strip() for s in upper_state_ids)
        or type(numerator_index) is not int
        or type(denominator_index) is not int
        or not 0 <= numerator_index < z.shape[-1]
        or not 0 <= denominator_index < z.shape[-1]
        or numerator_index == denominator_index
        or upper_state_ids[numerator_index] == upper_state_ids[denominator_index]
        or isinstance(min_endpoint_ratio_change, bool)
        or not math.isfinite(min_endpoint_ratio_change)
        or min_endpoint_ratio_change <= 0
        or isinstance(max_nuisance_ratio_factor, bool)
        or not math.isfinite(max_nuisance_ratio_factor)
        or max_nuisance_ratio_factor < 1
    ):
        raise ValueError(
            "valid distinct-upper ratio,positive4D grid and explicit screening controls required"
        )
    # Log first: avoids overflow from dividing very different positive line areas.
    log_ratio = np.log(z[:, :, :, numerator_index]) - np.log(z[:, :, :, denominator_index])
    difference = np.diff(log_ratio, axis=1)
    if np.all(difference > 1e-10):
        direction = "increasing"
    elif np.all(difference < -1e-10):
        direction = "decreasing"
    else:
        direction = "not_common_monotonic"
    # Max/min across density and all declared nuisance combinations at each Te.
    width = float(np.max(np.max(log_ratio, axis=(0, 2)) - np.min(log_ratio, axis=(0, 2))))
    span = float(np.min(abs(log_ratio[:, -1, :] - log_ratio[:, 0, :])))
    reasons = []
    if direction == "not_common_monotonic":
        reasons.append("non_monotonic_or_direction_changes")
    if span < math.log1p(min_endpoint_ratio_change):
        reasons.append("insufficient_Te_span")
    if width > math.log(max_nuisance_ratio_factor) + 1e-12:
        reasons.append("nuisance_spread_above_limit")
    if width >= math.log(np.finfo(float).max):
        raise ValueError("ratio envelope exceeds representable finite factor")
    factor = math.exp(width)
    return RatioScore(
        not reasons, direction, factor, span, width / span if span > 1e-12 else None, tuple(reasons)
    )
