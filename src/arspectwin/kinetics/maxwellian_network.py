"""Explicit Maxwellian excitation/deexcitation reference-network assembly.

This bypasses neither the old BOLSIG format nor its gates: it is a separate
reference path. Atomic energies relative to ground=0 define detailed-balance
gaps. Nominal cross-section threshold offsets are recorded, not silently shifted.
No wall, quenching, resonance radiation or radiation trapping is inferred.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from arspectwin.kinetics.radiative import radiative_processes
from arspectwin.kinetics.system import RateProcess, RateSystem, assemble_rate_matrix
from arspectwin.schemas import AtomicSnapshot


@dataclass(frozen=True)
class GroundExcitationCoefficient:
    process_id: str
    level_id: str
    nominal_threshold_eV: float
    rate_coefficient_m3_s: float


@dataclass(frozen=True)
class MaxwellianCollisionPair:
    source_process_id: str
    level_id: str
    atomic_gap_eV: float
    nominal_threshold_eV: float
    threshold_minus_atomic_gap_eV: float
    lower_degeneracy: int
    upper_degeneracy: int
    excitation_rate_m3_s: float
    deexcitation_rate_m3_s: float


@dataclass(frozen=True)
class MaxwellianReferenceNetwork:
    system: RateSystem
    active_processes: tuple[RateProcess, ...]
    disabled_processes: tuple[RateProcess, ...]
    collision_pairs: tuple[MaxwellianCollisionPair, ...]


def _positive_weight(value: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def maxwellian_deexcitation_coefficient(
    excitation_rate_m3_s: float,
    *,
    gap_eV: float,
    temperature_eV: float,
    lower_degeneracy: int,
    upper_degeneracy: int,
) -> float:
    """k_down=k_up*(g_lower/g_upper)*exp(gap/Te), only for Maxwellian electrons.

    A log-domain evaluation avoids intermediate overflow. This infers a paired
    coefficient from an assumed distribution; it is not an independent measurement.
    """
    if (
        not all(math.isfinite(x) and x > 0 for x in (excitation_rate_m3_s, gap_eV, temperature_eV))
        or not _positive_weight(lower_degeneracy)
        or not _positive_weight(upper_degeneracy)
    ):
        raise ValueError(
            "positive finite coefficient, gap, temperature and integer weights required"
        )
    logarithm = (
        math.log(excitation_rate_m3_s)
        + math.log(lower_degeneracy)
        - math.log(upper_degeneracy)
        + gap_eV / temperature_eV
    )
    if not math.isfinite(logarithm) or logarithm > math.log(np.finfo(float).max):
        raise ValueError("detailed-balance coefficient overflow")
    result = math.exp(logarithm)
    if not math.isfinite(result) or result <= 0:
        raise ValueError("detailed-balance coefficient underflow or nonfinite result")
    return result


def assemble_maxwellian_network(
    atomic_snapshot: AtomicSnapshot,
    coefficients: tuple[GroundExcitationCoefficient, ...],
    *,
    electron_temperature_eV: float,
    electron_density_m3: float,
    ground_state_id: str,
    ground_degeneracy: int,
    distribution_model: str,
    include_deexcitation: bool,
    include_radiation: bool,
    mapping_tolerance_eV: float = 0.01,
) -> MaxwellianReferenceNetwork:
    """Join explicit ne*k pairs and all candidate4p→4s branches, conserving atoms.

    All excited states must have exactly one coefficient. Ground identity/weight
    and switches are required, not borrowed from an old topology. No Te/E-N
    conversion or effective4s closure is performed. The matrix uses dn/dt=M@n.
    """
    if distribution_model != "Maxwellian":
        raise ValueError("Maxwellian rates required; no E/N or arbitrary-EEDF substitution")
    if (
        not all(
            math.isfinite(x) and x > 0
            for x in (electron_temperature_eV, electron_density_m3, mapping_tolerance_eV)
        )
        or not _positive_weight(ground_degeneracy)
        or not ground_state_id.strip()
        or not isinstance(include_deexcitation, bool)
        or not isinstance(include_radiation, bool)
    ):
        raise ValueError(
            "valid explicit ground, plasma conditions, tolerance and switches required"
        )
    atomic = AtomicSnapshot.model_validate(atomic_snapshot.model_dump())
    levels = {level.level_id: level for level in atomic.levels}
    if not levels or ground_state_id in levels:
        raise ValueError("separate ground reservoir and nonempty excited-state inventory required")
    roles = {}
    for level in atomic.levels:
        configuration = level.configuration or ""
        role = "4s" if ".4s" in configuration else "4p" if ".4p" in configuration else None
        if role is None or not math.isfinite(level.energy_eV) or level.energy_eV <= 0:
            raise ValueError("positive finite4s/4p energies relative to ground=0 required")
        roles[level.level_id] = role
    identities = [record.process_id for record in coefficients]
    targets = [record.level_id for record in coefficients]
    if (
        len(identities) != len(set(identities))
        or len(targets) != len(set(targets))
        or set(targets) != set(levels)
        or any(not identity.strip() for identity in identities)
    ):
        raise ValueError(
            "unique coefficient identities and complete excited-state coverage required"
        )
    pairs: list[MaxwellianCollisionPair] = []
    active: list[RateProcess] = []
    disabled: list[RateProcess] = []
    for record in coefficients:
        level = levels[record.level_id]
        threshold, k_up = record.nominal_threshold_eV, record.rate_coefficient_m3_s
        if (
            not math.isfinite(threshold)
            or threshold <= 0
            or abs(threshold - level.energy_eV) > mapping_tolerance_eV
        ):
            raise ValueError("nominal threshold does not match atomic excitation gap")
        k_down = maxwellian_deexcitation_coefficient(
            k_up,
            gap_eV=level.energy_eV,
            temperature_eV=electron_temperature_eV,
            lower_degeneracy=ground_degeneracy,
            upper_degeneracy=level.degeneracy,
        )
        pair = MaxwellianCollisionPair(
            record.process_id,
            record.level_id,
            level.energy_eV,
            threshold,
            threshold - level.energy_eV,
            ground_degeneracy,
            level.degeneracy,
            k_up,
            k_down,
        )
        pairs.append(pair)
        up = RateProcess(
            f"electron-excitation:{record.process_id}",
            ground_state_id,
            record.level_id,
            electron_density_m3 * k_up,
            f"electron_ground_to_{roles[record.level_id]}",
            "Maxwellian_reference_excitation",
        )
        down = RateProcess(
            f"electron-deexcitation:{record.process_id}",
            record.level_id,
            ground_state_id,
            electron_density_m3 * k_down,
            f"electron_{roles[record.level_id]}_to_ground",
            "Maxwellian_detailed_balance",
        )
        if up.rate_s <= 0 or down.rate_s <= 0:
            raise ValueError("first-order rate underflow")
        active.append(up)
        (active if include_deexcitation else disabled).append(down)
    branch_pairs = [(t.upper_level_id, t.lower_level_id) for t in atomic.transitions]
    if len(branch_pairs) != len(set(branch_pairs)):
        raise ValueError("duplicate radiative state pair")
    for transition in atomic.transitions:
        if roles[transition.upper_level_id] != "4p" or roles[transition.lower_level_id] != "4s":
            raise ValueError("reference radiative inventory must contain only4p→4s branches")
    radiation = radiative_processes(atomic)
    (active if include_radiation else disabled).extend(radiation)
    state_ids = (ground_state_id, *(level.level_id for level in atomic.levels))
    return MaxwellianReferenceNetwork(
        assemble_rate_matrix(state_ids, tuple(active)), tuple(active), tuple(disabled), tuple(pairs)
    )
