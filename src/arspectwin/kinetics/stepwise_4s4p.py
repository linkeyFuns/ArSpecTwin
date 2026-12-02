"""Explicit paired 4s-to-4p Maxwellian coefficient attachment, without defaults.

This module validates state-resolved supplied k, not the scientific provenance
of bare caller-created records. Use the hash-bound loader for file inputs.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from arspectwin.kinetics.maxwellian_network import (
    MaxwellianReferenceNetwork,
    maxwellian_deexcitation_coefficient,
)
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix
from arspectwin.schemas import AtomicSnapshot


@dataclass(frozen=True)
class StepwiseExcitationCoefficient:
    process_id: str
    lower_level_id: str
    upper_level_id: str
    atomic_gap_eV: float
    rate_coefficient_m3_s: float


@dataclass(frozen=True)
class StepwiseCollisionPair:
    process_id: str
    lower_level_id: str
    upper_level_id: str
    atomic_gap_eV: float
    lower_degeneracy: int
    upper_degeneracy: int
    excitation_rate_m3_s: float
    deexcitation_rate_m3_s: float


@dataclass(frozen=True)
class StepwiseAssembly:
    network: MaxwellianReferenceNetwork
    collision_pairs: tuple[StepwiseCollisionPair, ...]
    missing_pairs: tuple[tuple[str, str], ...]


def stepwise_pair_inventory(atomic: AtomicSnapshot) -> tuple[tuple[str, str], ...]:
    """All 4s/4p electron-collision state pairs, not an E1 radiative selection."""
    atomic = AtomicSnapshot.model_validate(atomic.model_dump())
    lower = [level for level in atomic.levels if ".4s" in (level.configuration or "")]
    upper = [level for level in atomic.levels if ".4p" in (level.configuration or "")]
    if (
        not lower
        or not upper
        or any(not math.isfinite(level.energy_eV) for level in (*lower, *upper))
    ):
        raise ValueError("finite explicit 4s and 4p levels required")
    if any(p.energy_eV <= s.energy_eV for s in lower for p in upper):
        raise ValueError("all 4p energies must exceed the 4s energies")
    return tuple((s.level_id, p.level_id) for s in lower for p in upper)


def validate_stepwise_coefficients(
    atomic: AtomicSnapshot,
    coefficients: tuple[StepwiseExcitationCoefficient, ...],
    *,
    coverage_mode: str,
) -> tuple[tuple[str, str], ...]:
    """Report missing pairs; never replace absent coefficients by zeros."""
    inventory = stepwise_pair_inventory(atomic)
    if coverage_mode not in {"declared_subset", "complete_4s4p"} or not coefficients:
        raise ValueError("nonempty explicitly subset/complete stepwise input required")
    atomic = AtomicSnapshot.model_validate(atomic.model_dump())
    levels = {level.level_id: level for level in atomic.levels}
    identities = [r.process_id for r in coefficients]
    pairs = [(r.lower_level_id, r.upper_level_id) for r in coefficients]
    if len(set(identities)) != len(identities) or len(set(pairs)) != len(pairs):
        raise ValueError("duplicate stepwise identifier or state pair")
    for record, pair in zip(coefficients, pairs, strict=True):
        if not record.process_id.strip() or pair not in inventory:
            raise ValueError("stepwise direction must be bound 4s to bound 4p")
        gap = levels[record.upper_level_id].energy_eV - levels[record.lower_level_id].energy_eV
        if (
            isinstance(record.atomic_gap_eV, bool)
            or isinstance(record.rate_coefficient_m3_s, bool)
            or not math.isfinite(record.atomic_gap_eV)
            or abs(record.atomic_gap_eV - gap) > 1e-8
            or not math.isfinite(record.rate_coefficient_m3_s)
            or record.rate_coefficient_m3_s <= 0
        ):
            raise ValueError("positive finite k and matching atomic upper-minus-lower gap required")
    missing = tuple(pair for pair in inventory if pair not in pairs)
    if coverage_mode == "complete_4s4p" and missing:
        raise ValueError("complete stepwise input is missing state pairs")
    return missing


def add_stepwise_pairs(
    base: MaxwellianReferenceNetwork,
    atomic: AtomicSnapshot,
    coefficients: tuple[StepwiseExcitationCoefficient, ...],
    *,
    electron_temperature_eV: float,
    electron_density_m3: float,
    distribution_model: str,
    coverage_mode: str,
    include_excitation: bool,
    include_deexcitation: bool,
) -> StepwiseAssembly:
    """Append ne*k upward and Maxwellian-paired downward rates independently.

    g_lower is the selected 4s level's weight, not the ground weight. A non-
    Maxwellian coefficient/mean-energy axis cannot be substituted. Ground-pair
    metadata stays separate from this new stepwise-pair metadata.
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
        raise ValueError("explicit Maxwellian temperature/density and boolean switches required")
    atomic = AtomicSnapshot.model_validate(atomic.model_dump())
    missing = validate_stepwise_coefficients(atomic, coefficients, coverage_mode=coverage_mode)
    ground = base.system.state_ids[0]
    if (
        base.system.state_ids != (ground, *(level.level_id for level in atomic.levels))
        or ground in {level.level_id for level in atomic.levels}
        or np.any(base.system.source_m3_s != 0)
        or not np.array_equal(
            assemble_rate_matrix(base.system.state_ids, base.active_processes).matrix_s,
            base.system.matrix_s,
        )
    ):
        raise ValueError("base state/process/matrix identities do not match")
    # A typed Maxwellian base retains its ground-pair coefficients. Cross-check
    # them so a selection cannot accidentally mix different Te/ne conditions.
    processes_by_id = {p.process_id: p for p in (*base.active_processes, *base.disabled_processes)}
    levels = {level.level_id: level for level in atomic.levels}
    for old in base.collision_pairs:
        level = levels.get(old.level_id)
        if (
            level is None
            or old.atomic_gap_eV != level.energy_eV
            or old.upper_degeneracy != level.degeneracy
        ):
            raise ValueError("base atomic energy/weight metadata does not match supplied snapshot")
        expected_down = maxwellian_deexcitation_coefficient(
            old.excitation_rate_m3_s,
            gap_eV=old.atomic_gap_eV,
            temperature_eV=electron_temperature_eV,
            lower_degeneracy=old.lower_degeneracy,
            upper_degeneracy=old.upper_degeneracy,
        )
        up_process = processes_by_id.get(f"electron-excitation:{old.source_process_id}")
        if (
            not math.isclose(expected_down, old.deexcitation_rate_m3_s, rel_tol=1e-10, abs_tol=0)
            or up_process is None
            or not math.isclose(
                up_process.rate_s,
                electron_density_m3 * old.excitation_rate_m3_s,
                rel_tol=1e-10,
                abs_tol=0,
            )
        ):
            raise ValueError("base plasma conditions do not match stepwise Te/ne")
    radiation = {
        p.process_id: p
        for p in (*base.active_processes, *base.disabled_processes)
        if p.process_group == "radiative_4p_to_4s"
    }
    if radiation:
        if set(radiation) != {f"radiative:{t.transition_id}" for t in atomic.transitions}:
            raise ValueError("base atomic radiation inventory does not match supplied snapshot")
        for transition in atomic.transitions:
            process = radiation[f"radiative:{transition.transition_id}"]
            if (
                process.from_state != transition.upper_level_id
                or process.to_state != transition.lower_level_id
                or process.rate_s != transition.einstein_a_s
            ):
                raise ValueError("base atomic radiative branch does not match supplied snapshot")
    existing = {
        frozenset((p.from_state, p.to_state))
        for p in (*base.active_processes, *base.disabled_processes)
        if p.process_group in {"electron_stepwise_4s_to_4p", "electron_stepwise_4p_to_4s"}
    }
    if any(frozenset((r.lower_level_id, r.upper_level_id)) in existing for r in coefficients):
        raise ValueError("stepwise pair already attached to base")
    active, disabled = list(base.active_processes), list(base.disabled_processes)
    pairs = []
    for record in coefficients:
        lower, upper = levels[record.lower_level_id], levels[record.upper_level_id]
        gap = upper.energy_eV - lower.energy_eV
        down = maxwellian_deexcitation_coefficient(
            record.rate_coefficient_m3_s,
            gap_eV=gap,
            temperature_eV=electron_temperature_eV,
            lower_degeneracy=lower.degeneracy,
            upper_degeneracy=upper.degeneracy,
        )
        pair = StepwiseCollisionPair(
            record.process_id,
            lower.level_id,
            upper.level_id,
            gap,
            lower.degeneracy,
            upper.degeneracy,
            record.rate_coefficient_m3_s,
            down,
        )
        pairs.append(pair)
        for enabled, source, target, k, direction in (
            (
                include_excitation,
                lower.level_id,
                upper.level_id,
                record.rate_coefficient_m3_s,
                "4s_to_4p",
            ),
            (include_deexcitation, upper.level_id, lower.level_id, down, "4p_to_4s"),
        ):
            rate = electron_density_m3 * k
            if not math.isfinite(rate) or rate <= 0:
                raise ValueError("first-order stepwise rate overflow/underflow")
            process = RateProcess(
                f"stepwise-{direction}:{record.process_id}",
                source,
                target,
                rate,
                f"electron_stepwise_{direction}",
                "Maxwellian_stepwise_pair",
            )
            (active if enabled else disabled).append(process)
    network = MaxwellianReferenceNetwork(
        assemble_rate_matrix(base.system.state_ids, tuple(active)),
        tuple(active),
        tuple(disabled),
        base.collision_pairs,
    )
    return StepwiseAssembly(network, tuple(pairs), missing)
