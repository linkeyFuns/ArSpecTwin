"""Explicit state-resolved4s electron mixing; no effective loss or unknown-rate filling."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from arspectwin.atomic.lxcat import (
    LXCatCollisionType,
    LXCatCrossSectionDataset,
    LXCatCrossSectionProcess,
    parse_lxcat_cross_sections,
)
from arspectwin.kinetics.maxwellian_network import (
    MaxwellianReferenceNetwork,
    maxwellian_deexcitation_coefficient,
)
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix
from arspectwin.schemas import AtomicLevel, AtomicSnapshot

DuplicatePolicy = Literal["reject", "keep_first", "keep_last"]
_STATES = {
    "1s5": (2, 11.54835442),
    "1s4": (1, 11.62359272),
    "1s3": (0, 11.72316039),
    "1s2": (1, 11.82807116),
}
_LABEL = re.compile(r"Ar\(3p5\s+4s\s+[Jj]\s*=\s*(\d)\s+(1s[2345])\)")


@dataclass(frozen=True)
class MixingExport:
    dataset: LXCatCrossSectionDataset
    conflicts: tuple[dict[str, Any], ...]
    duplicate_policy: DuplicatePolicy


@dataclass(frozen=True)
class Mapped4sMixing:
    process: LXCatCrossSectionProcess
    lower_level_id: str
    upper_level_id: str
    lower_paschen: str
    upper_paschen: str
    atomic_gap_eV: float
    threshold_minus_atomic_gap_eV: float
    threshold_interval_supported: bool


@dataclass(frozen=True)
class MixingCoefficient:
    process_id: str
    lower_level_id: str
    upper_level_id: str
    atomic_gap_eV: float
    rate_coefficient_m3_s: float


@dataclass(frozen=True)
class MixingCollisionPair:
    process_id: str
    lower_level_id: str
    upper_level_id: str
    atomic_gap_eV: float
    lower_degeneracy: int
    upper_degeneracy: int
    excitation_rate_m3_s: float
    deexcitation_rate_m3_s: float


@dataclass(frozen=True)
class MixingAssembly:
    network: MaxwellianReferenceNetwork
    collision_pairs: tuple[MixingCollisionPair, ...]
    missing_pairs: tuple[tuple[str, str], ...]


def read_mixing_export(text: str, *, duplicate_policy: DuplicatePolicy = "reject") -> MixingExport:
    """Resolve adjacent duplicate energies only by an explicitly selected row policy.

    Default rejection includes equal-value duplicates. No sorting, averaging or
    raw-file modification. A conflicting choice is a modeling decision, not a
    source correction; both original values and line numbers remain in the audit.
    """
    if duplicate_policy not in ("reject", "keep_first", "keep_last"):
        raise ValueError("explicit supported duplicate policy required")
    lines = text.splitlines()
    output: list[str] = []
    conflicts = []
    inside = False
    previous: tuple[float, float, int, int] | None = None
    target = ""
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped == "EXCITATION":
            target = lines[number].strip() if number < len(lines) else ""
        if len(stripped) >= 5 and set(stripped) == {"-"}:
            inside = not inside
            previous = None
        elif inside:
            fields = stripped.split()
            if len(fields) != 2:
                raise ValueError("two-column mixing table required")
            energy, sigma = map(float, fields)
            if previous is not None and energy == previous[0]:
                if duplicate_policy == "reject":
                    raise ValueError("duplicate energy in source table")
                conflicts.append(
                    dict(
                        target=target,
                        energy_eV=energy,
                        first_sigma_m2=previous[1],
                        last_sigma_m2=sigma,
                        first_line=previous[2],
                        last_line=number,
                        selected_policy=duplicate_policy,
                    )
                )
                if duplicate_policy == "keep_last":
                    output[previous[3]] = line
                    previous = (energy, sigma, number, previous[3])
                continue
            previous = (energy, sigma, number, len(output))
        output.append(line)
    return MixingExport(
        parse_lxcat_cross_sections("\n".join(output)), tuple(conflicts), duplicate_policy
    )


def _4s_levels(atomic: AtomicSnapshot) -> dict[str, AtomicLevel]:
    levels = {}
    for label, (j, energy) in _STATES.items():
        matches = [
            level
            for level in atomic.levels
            if level.species == "Ar I"
            and ".4s" in (level.configuration or "")
            and level.j_value == str(j)
            and level.degeneracy == 2 * j + 1
            and abs(level.energy_eV - energy) <= 1e-7
        ]
        if len(matches) != 1:
            raise ValueError(f"atomic4s identity missing/ambiguous:{label}")
        levels[label] = matches[0]
    if len([level for level in atomic.levels if ".4s" in (level.configuration or "")]) != 4:
        raise ValueError("explicit four-state4s inventory required")
    return levels


def map_4s_mixing(
    processes: tuple[LXCatCrossSectionProcess, ...],
    atomic: AtomicSnapshot,
) -> tuple[Mapped4sMixing, ...]:
    """Match both4s labels/J/g/energies; upward excitation only, not reverse tables."""
    levels = _4s_levels(atomic)
    if not processes:
        raise ValueError("nonempty mixing process inventory required")
    result = []
    seen = set()
    identities = set()
    for p in processes:
        labels = [_LABEL.fullmatch(part.strip()) for part in p.target.split(" -> ")]
        if len(labels) != 2 or any(label is None for label in labels):
            raise ValueError("explicit Ar4s->Ar4s labels required")
        lower, upper = labels
        assert lower is not None and upper is not None
        lj, lname = lower.groups()
        uj, uname = upper.groups()
        if int(lj) != _STATES[lname][0] or int(uj) != _STATES[uname][0]:
            raise ValueError("Paschen/J mismatch")
        gap = levels[uname].energy_eV - levels[lname].energy_eV
        energy = np.asarray(p.energy_eV)
        sigma = np.asarray(p.cross_section_m2)
        if (
            p.collision_type != LXCatCollisionType.EXCITATION
            or gap <= 0
            or p.threshold_eV is None
            or not math.isfinite(p.threshold_eV)
            or p.threshold_eV <= 0
            or abs(p.threshold_eV - gap) > 0.002
            or p.metadata.get("COLUMNS") != "Energy (eV) | Cross section (m2)"
            or energy.ndim != 1
            or len(energy) < 2
            or sigma.shape != energy.shape
            or not np.all(np.isfinite(energy))
            or not np.all(np.isfinite(sigma))
            or np.any(energy < 0)
            or np.any(sigma < 0)
            or np.any(np.diff(energy) <= 0)
            or energy[-1] <= p.threshold_eV
        ):
            raise ValueError("invalid upward mixing table, units or nominal threshold")
        pair = (lname, uname)
        if pair in seen or not p.process_id.strip() or p.process_id in identities:
            raise ValueError("duplicate mixing process/state pair")
        seen.add(pair)
        identities.add(p.process_id)
        result.append(
            Mapped4sMixing(
                p,
                levels[lname].level_id,
                levels[uname].level_id,
                lname,
                uname,
                gap,
                p.threshold_eV - gap,
                bool(energy[0] <= p.threshold_eV),
            )
        )
    return tuple(result)


def add_4s_mixing_pairs(
    base: MaxwellianReferenceNetwork,
    atomic: AtomicSnapshot,
    coefficients: tuple[MixingCoefficient, ...],
    *,
    electron_temperature_eV: float,
    electron_density_m3: float,
    distribution_model: str,
    coverage_mode: str,
    include_excitation: bool,
    include_deexcitation: bool,
) -> MixingAssembly:
    """Append transfers, not losses; ne once and NIST gaps/4s weights in detailed balance.

    This numerical API does not certify scientific provenance. Available baseline
    metadata are checked; the source-bound workflow checks actual saved identities.
    """
    if (
        distribution_model != "Maxwellian"
        or type(include_excitation) is not bool
        or type(include_deexcitation) is not bool
        or any(
            isinstance(x, bool) or not math.isfinite(x) or x <= 0
            for x in (electron_temperature_eV, electron_density_m3)
        )
    ):
        raise ValueError("explicit Maxwellian Te/ne and boolean switches required")
    levels = _4s_levels(atomic)
    inventory = tuple(
        (lo.level_id, hi.level_id)
        for lo in levels.values()
        for hi in levels.values()
        if hi.energy_eV > lo.energy_eV
    )
    all_levels = {level.level_id: level for level in atomic.levels}
    pairs = [(r.lower_level_id, r.upper_level_id) for r in coefficients]
    if (
        not coefficients
        or coverage_mode not in ("declared_subset", "complete_4s_pairs")
        or len(set(pairs)) != len(pairs)
        or len({r.process_id for r in coefficients}) != len(coefficients)
    ):
        raise ValueError("nonempty unique mixing coefficients and declared coverage required")
    for r, pair in zip(coefficients, pairs, strict=True):
        if pair not in inventory or not r.process_id.strip():
            raise ValueError("upward4s pair required")
        gap = all_levels[r.upper_level_id].energy_eV - all_levels[r.lower_level_id].energy_eV
        if (
            isinstance(r.atomic_gap_eV, bool)
            or not math.isfinite(r.atomic_gap_eV)
            or abs(gap - r.atomic_gap_eV) > 1e-8
            or isinstance(r.rate_coefficient_m3_s, bool)
            or not math.isfinite(r.rate_coefficient_m3_s)
            or r.rate_coefficient_m3_s <= 0
        ):
            raise ValueError("positive finite coefficient and matching atomic gap required")
    missing = tuple(pair for pair in inventory if pair not in pairs)
    if coverage_mode == "complete_4s_pairs" and missing:
        raise ValueError("missing4s mixing pairs")
    states = base.system.state_ids
    if (
        states != (states[0], *(level.level_id for level in atomic.levels))
        or states[0] in all_levels
        or np.any(base.system.source_m3_s != 0)
        or not np.array_equal(
            assemble_rate_matrix(states, base.active_processes).matrix_s, base.system.matrix_s
        )
    ):
        raise ValueError("base state/process/matrix identity mismatch")
    existing = (*base.active_processes, *base.disabled_processes)
    lookup = {p.process_id: p for p in existing}
    for old in base.collision_pairs:
        level = all_levels.get(old.level_id)
        up = lookup.get(f"electron-excitation:{old.source_process_id}")
        if (
            level is None
            or old.atomic_gap_eV != level.energy_eV
            or old.upper_degeneracy != level.degeneracy
        ):
            raise ValueError("base atomic energy/weight mismatch")
        down = maxwellian_deexcitation_coefficient(
            old.excitation_rate_m3_s,
            gap_eV=old.atomic_gap_eV,
            temperature_eV=electron_temperature_eV,
            lower_degeneracy=old.lower_degeneracy,
            upper_degeneracy=old.upper_degeneracy,
        )
        if (
            up is None
            or not math.isclose(
                up.rate_s, electron_density_m3 * old.excitation_rate_m3_s, rel_tol=1e-10, abs_tol=0
            )
            or not math.isclose(down, old.deexcitation_rate_m3_s, rel_tol=1e-10, abs_tol=0)
        ):
            raise ValueError("base plasma Te/ne mismatch")
    radiation = {p.process_id: p for p in existing if p.process_group == "radiative_4p_to_4s"}
    if radiation:
        if set(radiation) != {f"radiative:{t.transition_id}" for t in atomic.transitions}:
            raise ValueError("base atomic radiation inventory mismatch")
        for t in atomic.transitions:
            p = radiation[f"radiative:{t.transition_id}"]
            if (p.from_state, p.to_state, p.rate_s) != (
                t.upper_level_id,
                t.lower_level_id,
                t.einstein_a_s,
            ):
                raise ValueError("base atomic radiative branch mismatch")
    if any(
        frozenset(pair) == frozenset((p.from_state, p.to_state)) for pair in pairs for p in existing
    ):
        raise ValueError("mixing state pair already present in base")
    active, disabled = list(base.active_processes), list(base.disabled_processes)
    paired = []
    for r in coefficients:
        lo, hi = all_levels[r.lower_level_id], all_levels[r.upper_level_id]
        down = maxwellian_deexcitation_coefficient(
            r.rate_coefficient_m3_s,
            gap_eV=r.atomic_gap_eV,
            temperature_eV=electron_temperature_eV,
            lower_degeneracy=lo.degeneracy,
            upper_degeneracy=hi.degeneracy,
        )
        paired.append(
            MixingCollisionPair(
                r.process_id,
                lo.level_id,
                hi.level_id,
                r.atomic_gap_eV,
                lo.degeneracy,
                hi.degeneracy,
                r.rate_coefficient_m3_s,
                down,
            )
        )
        for enabled, source, target, k, direction in (
            (include_excitation, lo.level_id, hi.level_id, r.rate_coefficient_m3_s, "up"),
            (include_deexcitation, hi.level_id, lo.level_id, down, "down"),
        ):
            rate = electron_density_m3 * k
            if not math.isfinite(rate) or rate <= 0:
                raise ValueError("mixing ne*k overflow/underflow")
            p = RateProcess(
                f"4s-mixing-{direction}:{r.process_id}",
                source,
                target,
                rate,
                f"electron_4s_mixing_{direction}",
                "Maxwellian_4s_fine_structure_pair",
            )
            (active if enabled else disabled).append(p)
    network = MaxwellianReferenceNetwork(
        assemble_rate_matrix(states, tuple(active)),
        tuple(active),
        tuple(disabled),
        base.collision_pairs,
    )
    return MixingAssembly(network, tuple(paired), missing)
