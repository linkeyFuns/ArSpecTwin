"""Maxwellian contribution over the sampled domain of a collision table."""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
from scipy.constants import electron_mass, elementary_charge
from scipy.integrate import quad


def sampled_interval_rate(
    energies_eV: Sequence[float], cross_sections_m2: Sequence[float], *, temperature_eV: float
) -> float:
    """Integrate piecewise-linear cross sections only between first and last samples.

    No threshold segment, tail, or unsampled resonance is inferred. The value is
    a table/interpolation-dependent contribution, not a complete physical rate.
    """
    energy = np.asarray(energies_eV, dtype=float)
    sigma = np.asarray(cross_sections_m2, dtype=float)
    if (
        energy.ndim != 1
        or energy.size < 2
        or sigma.shape != energy.shape
        or not np.isfinite(energy).all()
        or not np.isfinite(sigma).all()
        or np.any(energy < 0)
        or np.any(np.diff(energy) <= 0)
        or np.any(sigma < 0)
        or not math.isfinite(temperature_eV)
        or temperature_eV <= 0
    ):
        raise ValueError(
            "finite increasing samples, nonnegative cross sections and positive Te required"
        )
    scale = float(np.max(sigma))
    if scale == 0:
        return 0.0
    temp = temperature_eV
    integral = 0.0
    for i in range(len(energy) - 1):
        left, right = float(energy[i]), float(energy[i + 1])
        s0, s1 = float(sigma[i] / scale), float(sigma[i + 1] / scale)
        value, _ = quad(
            lambda x, a=s0, b=s1, lo=left, hi=right: (
                a + (b - a) * (x - lo) / (hi - lo)
            )
            * x
            * math.exp(-x / temp),
            left,
            right,
        )
        integral += value
    factor = 2 * math.sqrt(2 * elementary_charge / electron_mass / math.pi) / temp**1.5
    result = scale * factor * integral
    if not math.isfinite(result):
        raise ValueError("sampled rate overflow")
    return float(result)
