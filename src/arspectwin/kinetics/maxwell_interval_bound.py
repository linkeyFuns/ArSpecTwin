"""Conditional bounds for a missing electron-impact energy interval."""

from __future__ import annotations

import math

from scipy.constants import electron_mass, elementary_charge
from scipy.integrate import quad


def maxwell_interval_rate_upper_bound(
    *, lower_eV: float, upper_eV: float, electron_temperature_eV: float, sigma_upper_m2: float
) -> float:
    """Bound <sigma v> on an interval assuming 0 <= sigma(E) <= sigma_upper_m2.

    The caller must justify the cap independently. This does not infer a cap from
    endpoint values, estimate a physical uncertainty, or modify any rate model.
    """
    values = (lower_eV, upper_eV, electron_temperature_eV, sigma_upper_m2)
    if not all(math.isfinite(x) for x in values):
        raise ValueError("finite interval, temperature and cross-section bound required")
    if lower_eV < 0 or upper_eV < lower_eV or electron_temperature_eV <= 0 or sigma_upper_m2 < 0:
        raise ValueError("ordered nonnegative interval and cap and positive temperature required")
    if upper_eV == lower_eV or sigma_upper_m2 == 0:
        return 0.0
    temperature = electron_temperature_eV
    integral, _ = quad(lambda energy: energy * math.exp(-energy / temperature), lower_eV, upper_eV)
    factor = 2 * math.sqrt(2 * elementary_charge / electron_mass / math.pi) / temperature**1.5
    result = sigma_upper_m2 * factor * integral
    if not math.isfinite(result):
        raise ValueError("interval bound overflow")
    return float(result)
