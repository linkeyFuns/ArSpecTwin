"""Maxwellian electron-impact ionization averages with explicit onset policy."""

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.constants import elementary_charge, m_e
from scipy.integrate import quad
from scipy.special import gammaincc

from arspectwin.atomic.lxcat import LXCatCollisionType, LXCatCrossSectionProcess


@dataclass(frozen=True)
class IonizationAverage:
    rate_coefficient_m3_s: float
    quadrature_error_m3_s: float
    uncovered_probability: float
    threshold_eV: float
    upper_energy_eV: float
    onset_policy: str
    tail_rate_error_bounded: bool = False


def average_ionization_maxwellian(
    process: LXCatCrossSectionProcess,
    temperature_eV: float,
    *,
    onset_policy: Literal["zero_onset", "clipped_table"],
    max_uncovered_probability: float = 1e-6,
) -> IonizationAverage:
    """Integrate only the represented sigma*v*P_M; do not extrapolate or shift energy.

    Use the declared incident-energy threshold. zero_onset inserts zero there and
    retains only higher samples; clipped_table retains its original interpolant
    at and above threshold. These are modeling choices, not uncertainty bounds.
    No inverse recombination rate or secondary-electron energy model is inferred.
    """
    e = np.asarray(process.energy_eV, dtype=float)
    s = np.asarray(process.cross_section_m2, dtype=float)
    threshold = process.threshold_eV
    if (
        process.collision_type != LXCatCollisionType.IONIZATION
        or not process.process_id.strip()
        or process.metadata.get("COLUMNS") != "Energy (eV) | Cross section (m2)"
        or threshold is None
        or not math.isfinite(threshold)
        or threshold <= 0
        or e.ndim != 1
        or len(e) < 2
        or s.shape != e.shape
        or not np.isfinite(e).all()
        or not np.isfinite(s).all()
        or (e < 0).any()
        or (s < 0).any()
        or (np.diff(e) <= 0).any()
        or e[0] > threshold
        or e[-1] <= threshold
        or not (s > 0).any()
    ):
        raise ValueError("covered ionization table with finite eV/m2 samples required")
    if (
        isinstance(temperature_eV, bool)
        or not math.isfinite(temperature_eV)
        or temperature_eV <= 0
        or onset_policy not in ("zero_onset", "clipped_table")
        or not math.isfinite(max_uncovered_probability)
        or not 0 <= max_uncovered_probability < 1
    ):
        raise ValueError("positive finite Te and supported onset/tail controls required")
    tail = float(gammaincc(1.5, e[-1] / temperature_eV))
    if tail > max_uncovered_probability:
        raise ValueError("uncovered probability exceeds allowed tail")
    above = e > threshold
    grid = np.concatenate(([threshold], e[above]))
    values = np.concatenate(
        ([0.0 if onset_policy == "zero_onset" else float(np.interp(threshold, e, s))], s[above])
    )
    scale = float(values.max())
    if scale <= 0:
        raise ValueError("positive represented ionization cross section required")
    integrals, errors = [], []

    def kernel(energy: float, lo: float, hi: float, sl: float, sh: float) -> float:
        sigma_scaled = (sl + (sh - sl) * (energy - lo) / (hi - lo)) / scale
        return float(sigma_scaled * energy * math.exp(-energy / temperature_eV))

    for lo, hi, sl, sh in zip(grid[:-1], grid[1:], values[:-1], values[1:], strict=True):
        value, error = quad(kernel, lo, hi, args=(lo, hi, sl, sh), epsabs=1e-12, epsrel=1e-10)
        integrals.append(value)
        errors.append(error)
    prefactor = math.sqrt(8 * elementary_charge / (math.pi * m_e)) * scale / temperature_eV**1.5
    rate, error = prefactor * math.fsum(integrals), prefactor * math.fsum(errors)
    if not math.isfinite(rate) or not math.isfinite(error) or rate <= 0:
        raise ValueError("finite positive ionization average required")
    return IonizationAverage(rate, error, tail, threshold, float(e[-1]), onset_policy)
