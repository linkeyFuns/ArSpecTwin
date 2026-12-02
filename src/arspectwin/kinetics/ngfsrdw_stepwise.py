"""Explicit NGFSRDW Ar4s→4p mapping and assumed-onset Maxwellian averages.

Raw tables are never modified. Both onset policies are numerical assumptions,
not threshold-physics validation. No sigma extrapolation or E/N conversion.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from scipy.constants import elementary_charge, m_e
from scipy.integrate import quad
from scipy.special import gammaincc

from arspectwin.atomic.lxcat import LXCatCollisionType, LXCatCrossSectionProcess
from arspectwin.schemas import AtomicSnapshot

OnsetPolicy = Literal["zero_onset", "clipped_table"]

# NIST levels in the frozen14-level snapshot. Paschen identity alone is not enough:
# shell, J, energy and degeneracy must also agree. This is an explicit Ar mapping,
# not a generic nearest-threshold matcher.
_STATES = {
    "1s5": ("4s", 2, 11.54835442),
    "1s4": ("4s", 1, 11.62359272),
    "1s3": ("4s", 0, 11.72316039),
    "1s2": ("4s", 1, 11.82807116),
    "2p10": ("4p", 1, 12.90701530),
    "2p9": ("4p", 3, 13.07571571),
    "2p8": ("4p", 2, 13.09487256),
    "2p7": ("4p", 1, 13.15314387),
    "2p6": ("4p", 2, 13.17177770),
    "2p5": ("4p", 0, 13.27303810),
    "2p4": ("4p", 1, 13.28263902),
    "2p3": ("4p", 2, 13.30222747),
    "2p2": ("4p", 1, 13.32785705),
    "2p1": ("4p", 0, 13.47988682),
}
_LABEL = re.compile(r"Ar\(3p5\s+(4[sp])\s+[Jj]\s*=\s*(\d)\s+(1s\d|2p\d{1,2})\)")


@dataclass(frozen=True)
class MappedStepwiseCrossSection:
    process: LXCatCrossSectionProcess
    lower_level_id: str
    upper_level_id: str
    lower_paschen: str
    upper_paschen: str
    atomic_gap_eV: float
    threshold_minus_atomic_gap_eV: float
    threshold_interval_supported: bool


@dataclass(frozen=True)
class NGFSRDWRateAverage:
    rate_coefficient_m3_s: float
    onset_policy: OnsetPolicy
    integration_min_eV: float
    integration_max_eV: float
    first_strictly_above_threshold_eV: float
    discarded_subthreshold_samples: int
    quadrature_absolute_error_m3_s: float
    uncovered_probability: float
    tail_rate_error_bounded: bool = False


def _table(
    process: LXCatCrossSectionProcess,
) -> tuple[NDArray[np.float64], NDArray[np.float64], float]:
    energy = np.asarray(process.energy_eV, dtype=float)
    sigma = np.asarray(process.cross_section_m2, dtype=float)
    threshold = process.threshold_eV
    if (
        process.collision_type != LXCatCollisionType.EXCITATION
        or not process.process_id.strip()
        or process.metadata.get("COLUMNS") != "Energy (eV) | Cross section (m2)"
        or threshold is None
        or not math.isfinite(threshold)
        or threshold <= 0
        or energy.ndim != 1
        or energy.size < 2
        or sigma.shape != energy.shape
        or not np.all(np.isfinite(energy))
        or not np.all(np.isfinite(sigma))
        or np.any(energy < 0)
        or np.any(np.diff(energy) <= 0)
        or np.any(sigma < 0)
        or not np.any(sigma > 0)
        or energy[-1] <= threshold
    ):
        raise ValueError("finite increasing excitation table with explicit eV/m2 units required")
    return energy, sigma, threshold


def map_ngfsrdw_processes(
    processes: tuple[LXCatCrossSectionProcess, ...], atomic: AtomicSnapshot
) -> tuple[MappedStepwiseCrossSection, ...]:
    """Map complete state labels with J/configuration/anchored atomic-energy checks."""
    if not processes:
        raise ValueError("nonempty stepwise process inventory required")
    levels = {}
    for label, (shell, j, anchor_energy) in _STATES.items():
        matches = [
            level
            for level in atomic.levels
            if level.species == "Ar I"
            and f".{shell}" in (level.configuration or "")
            and level.j_value == str(j)
            and level.degeneracy == 2 * j + 1
            and abs(level.energy_eV - anchor_energy) <= 1e-7
        ]
        if len(matches) != 1:
            raise ValueError(f"atomic identity missing/ambiguous for {label}")
        levels[label] = matches[0]
    result = []
    seen_pairs: set[tuple[str, str]] = set()
    seen_ids: set[str] = set()
    for p in processes:
        energy, _, threshold = _table(p)
        parts = p.target.split(" -> ")
        labels = [_LABEL.fullmatch(s.strip()) for s in parts]
        if len(labels) != 2 or any(m is None for m in labels):
            raise ValueError("explicit Ar4s -> Ar4p state labels required")
        lower, upper = labels
        assert lower is not None and upper is not None
        lshell, lj, lname = lower.groups()
        ushell, uj, uname = upper.groups()
        if (
            lname not in _STATES
            or uname not in _STATES
            or lshell != "4s"
            or ushell != "4p"
            or _STATES[lname][:2] != (lshell, int(lj))
            or _STATES[uname][:2] != (ushell, int(uj))
        ):
            raise ValueError("Paschen label, shell and J mismatch")
        pair = (lname, uname)
        if pair in seen_pairs or p.process_id in seen_ids:
            raise ValueError("duplicate stepwise pair/process")
        seen_pairs.add(pair)
        seen_ids.add(p.process_id)
        gap = levels[uname].energy_eV - levels[lname].energy_eV
        if abs(threshold - gap) > 0.002:
            raise ValueError("nominal threshold does not match atomic gap within0.002eV")
        result.append(
            MappedStepwiseCrossSection(
                p,
                levels[lname].level_id,
                levels[uname].level_id,
                lname,
                uname,
                gap,
                threshold - gap,
                bool(energy[0] <= threshold),
            )
        )
    return tuple(result)


def average_ngfsrdw_maxwellian(
    process: LXCatCrossSectionProcess,
    electron_temperature_eV: float,
    *,
    onset_policy: OnsetPolicy,
    max_uncovered_probability: float = 1e-6,
) -> NGFSRDWRateAverage:
    """Integrate sigma(E)*v(E)*P_Maxwell(E) over represented energies only.

    zero_onset discards samples <=threshold and inserts a zero at threshold;
    clipped_table keeps the original interpolant at and above threshold. Neither
    policy repairs a missing threshold interval. Probability-tail acceptance is
    not a bound on the missing rate, and quadrature error is only numerical.
    """
    energy, sigma, threshold = _table(process)
    temperature = electron_temperature_eV
    if (
        isinstance(temperature, bool)
        or not math.isfinite(temperature)
        or temperature <= 0
        or onset_policy not in ("zero_onset", "clipped_table")
        or not math.isfinite(max_uncovered_probability)
        or not 0 <= max_uncovered_probability < 1
    ):
        raise ValueError("positive finite Te and explicit supported onset/tail controls required")
    if energy[0] > threshold:
        raise ValueError("missing threshold interval; no extrapolation/filling allowed")
    tail = float(gammaincc(1.5, energy[-1] / temperature))
    if tail > max_uncovered_probability:
        raise ValueError("uncovered high-energy probability exceeds allowed tail")
    above = energy > threshold
    grid = np.concatenate(([threshold], energy[above]))
    start = 0.0 if onset_policy == "zero_onset" else float(np.interp(threshold, energy, sigma))
    values = np.concatenate(([start], sigma[above]))
    scale = float(np.max(values))
    if scale <= 0:
        raise ValueError("positive supported cross section required")
    total, error = 0.0, 0.0
    for left, right, sl, sr in zip(grid[:-1], grid[1:], values[:-1], values[1:], strict=True):
        # Scale sigma before quadrature so absolute tolerances do not swallow1e-20 m2 data.
        def kernel(
            e: float,
            left: float,
            right: float,
            sl: float,
            sr: float,
        ) -> float:
            fraction = (e - left) / (right - left)
            s = (sl + (sr - sl) * fraction) / scale
            return float(s * e * math.exp(-e / temperature))

        value, estimate = quad(
            kernel,
            float(left),
            float(right),
            args=(left, right, sl, sr),
            epsabs=1e-12,
            epsrel=1e-10,
        )
        total += value
        error += estimate
    factor = (
        2 / math.sqrt(math.pi) * math.sqrt(2 * elementary_charge / m_e) / temperature**1.5 * scale
    )
    rate = factor * total
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("invalid/underflowing Maxwellian rate")
    return NGFSRDWRateAverage(
        rate,
        onset_policy,
        threshold,
        float(energy[-1]),
        float(energy[above][0]),
        int(np.sum(energy < threshold)),
        factor * error,
        tail,
    )
