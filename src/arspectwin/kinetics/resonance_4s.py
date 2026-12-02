"""Explicit Ar I 4s resonance-to-ground losses, not complete 4s closure.

Vacuum-UV loss lines stay separate from the air-wavelength observation snapshot.
Escape factors are supplied assumptions, not an optical-depth calculation.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np

from arspectwin.atomic.io import file_sha256
from arspectwin.kinetics.maxwellian_network import MaxwellianReferenceNetwork
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, Transition, WavelengthMedium


def classify_4s_levels(atomic: AtomicSnapshot) -> dict[str, str]:
    """Require the Ar I quartet J=2,1,0,1; label E1-to-ground selection roles."""
    atomic = AtomicSnapshot.model_validate(atomic.model_dump())
    quartet = [level for level in atomic.levels if ".4s" in (level.configuration or "")]
    if (
        len(quartet) != 4
        or sorted(level.j_value or "" for level in quartet) != ["0", "1", "1", "2"]
        or any(
            level.species != "Ar I" or level.degeneracy != 2 * int(level.j_value or "-1") + 1
            for level in quartet
        )
    ):
        raise ValueError("explicit Ar I 4s quartet with consistent J/weights required")
    return {
        level.level_id: "resonance" if level.j_value == "1" else "metastable" for level in quartet
    }


def _validated_branches(
    atomic: AtomicSnapshot, resonance: AtomicSnapshot
) -> tuple[Transition, ...]:
    roles = classify_4s_levels(atomic)
    resonance = AtomicSnapshot.model_validate(resonance.model_dump())
    if resonance.sources != atomic.sources:
        raise ValueError("resonance source identity must match the frozen atomic source")
    ground = [level for level in resonance.levels if level.energy_eV == 0]
    if (
        len(ground) != 1
        or ground[0].species != "Ar I"
        or ground[0].degeneracy != 1
        or ground[0].j_value != "0"
        or ground[0].configuration != "3s2.3p6"
        or ground[0].term != "1S"
    ):
        raise ValueError("explicit neutral Ar ground level required")
    expected = {identity for identity, role in roles.items() if role == "resonance"}
    if (
        len(resonance.transitions) != 2
        or {t.upper_level_id for t in resonance.transitions} != expected
        or {level.level_id for level in resonance.levels} != expected | {ground[0].level_id}
    ):
        raise ValueError("exactly one ground branch for each resonance state required")
    old_levels = {level.level_id: level for level in atomic.levels}
    for level in resonance.levels:
        if level.level_id in expected and level != old_levels[level.level_id]:
            raise ValueError("resonance upper level must exactly match frozen atomic level")
    for branch in resonance.transitions:
        if (
            branch.lower_level_id != ground[0].level_id
            or branch.wavelength_medium != WavelengthMedium.VACUUM
            or not 104.0 <= branch.wavelength_nm <= 107.0
            or not math.isfinite(branch.einstein_a_s)
            or not branch.transition_probability_reference
        ):
            raise ValueError("sourced vacuum-UV resonance-to-ground branch required")
    return resonance.transitions


def extract_resonance_snapshot(raw: Path, atomic: AtomicSnapshot) -> AtomicSnapshot:
    """Select two complete NIST ground branches from exactly the bound raw bytes."""
    atomic = AtomicSnapshot.model_validate(atomic.model_dump())
    if len(atomic.sources) != 1 or file_sha256(raw) != atomic.sources[0].source_hash:
        raise ValueError("raw source bytes do not match the frozen atomic source")
    source = atomic.sources[0]
    ground = AtomicLevel(
        level_id="ar-i-resonance-source-ground",
        species="Ar I",
        display_name="3s2.3p6 1S J=0",
        energy_eV=0.0,
        degeneracy=1,
        source_id=source.source_id,
        configuration="3s2.3p6",
        term="1S",
        j_value="0",
    )
    # The frozen general importer uses an expanded enum value for column lookup;
    # NIST vacuum exports use the literal suffix 'vac'. Read those columns explicitly.
    branches: list[Transition] = []
    selected_levels = {}
    header: list[str] = []
    with raw.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.reader(stream, delimiter="\t"):
            if not row:
                continue
            if row[0].startswith("obs_wl_"):
                header = row
                continue
            if not header or "obs_wl_vac(nm)" not in header or len(row) != len(header):
                continue
            record = dict(zip(header, row, strict=True))
            if not record["obs_wl_vac(nm)"]:
                continue
            wavelength = float(record["obs_wl_vac(nm)"])
            if not 104.0 <= wavelength <= 107.0:
                continue
            if (
                record["conf_i"] != ground.configuration
                or record["term_i"] != ground.term
                or record["J_i"] != ground.j_value
                or float(record["Ei(eV)"]) != 0.0
                or float(record["g_i"]) != 1.0
            ):
                raise ValueError("VUV row does not identify the neutral ground state")
            matches = [
                level
                for level in atomic.levels
                if level.configuration == record["conf_k"]
                and level.term == record["term_k"]
                and level.j_value == record["J_k"]
                and level.energy_eV == float(record["Ek(eV)"])
                and level.degeneracy == float(record["g_k"])
            ]
            if len(matches) != 1:
                raise ValueError("VUV upper level does not exactly match atomic source")
            upper = matches[0]
            selected_levels[upper.level_id] = upper
            branches.append(
                Transition(
                    transition_id=f"resonance-{upper.level_id}",
                    upper_level_id=upper.level_id,
                    lower_level_id=ground.level_id,
                    wavelength_nm=wavelength,
                    wavelength_medium=WavelengthMedium.VACUUM,
                    observed_wavelength_nm=wavelength,
                    ritz_wavelength_nm=float(record["ritz_wl_vac(nm)"])
                    if record["ritz_wl_vac(nm)"]
                    else None,
                    einstein_a_s=float(record["Aki(s^-1)"]),
                    einstein_a_accuracy_code=record["Acc"],
                    transition_probability_reference=record["tp_ref"],
                    line_reference=record["line_ref"],
                    source_id=source.source_id,
                )
            )
    branches.sort(key=lambda t: t.wavelength_nm)
    resonance = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id=f"{atomic.snapshot_id}-4s-ground-resonance",
        sources=atomic.sources,
        levels=(ground, *selected_levels.values()),
        transitions=tuple(branches),
    )
    _validated_branches(atomic, resonance)
    return resonance


def add_resonance_losses(
    base: MaxwellianReferenceNetwork,
    atomic: AtomicSnapshot,
    resonance: AtomicSnapshot,
    *,
    ground_state_id: str,
    escape_factors: dict[str, float],
) -> MaxwellianReferenceNetwork:
    """Append beta*A returns to ground, conserving atoms; no implicit beta.

    beta=1 is the imposed optically thin escape limit; beta=0 disables net
    radiative loss as a mathematical comparison, not a solved trapping model.
    Metastables receive no invented E1 decay or wall-loss constant.
    """
    atomic = AtomicSnapshot.model_validate(atomic.model_dump())
    branches = _validated_branches(atomic, resonance)
    expected = {t.upper_level_id for t in branches}
    if set(escape_factors) != expected or any(
        isinstance(x, bool) or not math.isfinite(x) or not 0 <= x <= 1
        for x in escape_factors.values()
    ):
        raise ValueError(
            "explicit finite escape factors in [0,1] for both resonance states required"
        )
    if (
        base.system.state_ids != (ground_state_id, *(level.level_id for level in atomic.levels))
        or ground_state_id in {level.level_id for level in atomic.levels}
        or np.any(base.system.source_m3_s != 0)
        or not np.array_equal(
            assemble_rate_matrix(base.system.state_ids, base.active_processes).matrix_s,
            base.system.matrix_s,
        )
    ):
        raise ValueError("base network ground/state/process identities do not match")
    added = tuple(
        RateProcess(
            f"resonance-ground:{t.transition_id}",
            t.upper_level_id,
            ground_state_id,
            escape_factors[t.upper_level_id] * t.einstein_a_s,
            "4s_resonance_ground_radiation",
            "explicit_escape_factor_times_atomic_A",
        )
        for t in branches
    )
    active = base.active_processes + added
    return MaxwellianReferenceNetwork(
        assemble_rate_matrix(base.system.state_ids, active),
        active,
        base.disabled_processes,
        base.collision_pairs,
    )
