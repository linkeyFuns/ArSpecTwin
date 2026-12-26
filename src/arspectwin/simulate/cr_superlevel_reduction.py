# ruff: noqa: E501
"""Statistical-weight superlevel reduction of explicit CR datasets.

Explicit states of the CR v1.3 n=11-20 s/p/d bands are collapsed onto the historical
AKD98 n-band superlevels: loss channels of an explicit state are weighted by its
degeneracy fraction within the superlevel, gain channels are summed over the
superlevel constituents, and transitions inside a single superlevel are dropped
(recorded as internal counts). The reduction is a structural comparison model only.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from datetime import date
from typing import Any, cast

import numpy as np

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticProcess,
    ProcessKind,
    QuantityKind,
    RecombinationMechanism,
    TableUnit,
)
from arspectwin.schemas import (
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)

TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
_PAYLOAD_SHIFT = 25


def _wavelength_nm(gap_eV: float) -> float:
    return 1239.841984 / gap_eV


def superlevel_for_explicit_state(level_id: str, configuration: str, base_super_configs: dict[str, str]) -> str | None:
    """Return the AKD98 superlevel ID whose n-range/orbital contains this explicit state."""
    match = re.fullmatch(r"3p5\.?(\d+)([spd])1", str(configuration).replace(" ", ""))
    if not match:
        return None
    n, orbital = int(match.group(1)), match.group(2)
    for super_id, super_conf in base_super_configs.items():
        info = re.search(r"n=(\d+)_(\d+) l=([spdfghi])", super_conf)
        if info and info.group(3) == orbital and int(info.group(1)) <= n <= int(info.group(2)):
            return super_id
    return None


def aggregate_bands_to_superlevels(
    explicit: AtomicKineticDataset,
    base: AtomicKineticDataset,
    *,
    snapshot_id: str,
    source_version: str,
    selected_super_ids: set[str] | None = None,
    degeneracy_override: dict[str, int] | None = None,
    drop_direction_conflicts: bool = False,
    preserve_unmapped_processes: bool = False,
) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    """Build the superlevel-reduced dataset from an explicit-band dataset and the 306-state base.

    drop_direction_conflicts: drop aggregated excitation/deexcitation processes whose direction
        conflicts with the averaged superlevel energy ordering (explicit-band crossing artifact).
    preserve_unmapped_processes: carry over explicit processes whose endpoints are both outside
        the mapped superlevel groups (e.g. retained HI_BASE/HI_FG/low-state channels) as-is,
        instead of rebuilding the non-super process list from the base dataset.
    """
    base_levels = list(base.snapshot.levels)
    base_energy = {lv.level_id: float(lv.energy_eV) for lv in base_levels}
    super_configs = {
        lv.level_id: str(lv.configuration)
        for lv in base_levels
        if "superlevel" in str(lv.configuration)
    }
    if selected_super_ids is not None:
        super_configs = {k: v for k, v in super_configs.items() if k in selected_super_ids}
    super_set = set(super_configs)
    base_deg = {lv.level_id: int(lv.degeneracy) for lv in base_levels}
    group_members: dict[str, list[Any]] = defaultdict(list)
    for lv in explicit.snapshot.levels:
        if lv.level_id.startswith("ArI:CRV13_"):
            target = superlevel_for_explicit_state(lv.level_id, str(lv.configuration), super_configs)
            if target is not None:
                group_members[target].append(lv)
    if not group_members:
        raise ValueError("no explicit CRV13 states mapped to selected superlevels")
    group_deg = {target: int(sum(int(lv.degeneracy) for lv in members)) for target, members in group_members.items()}
    if degeneracy_override:
        for target, override_value in degeneracy_override.items():
            if target in group_deg:
                if int(override_value) <= 0:
                    raise ValueError(f"degeneracy override must be positive for {target}")
                group_deg[target] = int(override_value)
    degeneracy_differences = {
        target: {"base_superlevel_degeneracy": base_deg.get(target), "explicit_group_degeneracy": degenerate}
        for target, degenerate in group_deg.items()
        if base_deg.get(target) is not None and base_deg[target] != degenerate
    }
    state_to_super: dict[str, str] = {}
    explicit_deg: dict[str, int] = {}
    for target, members in group_members.items():
        for lv in members:
            state_to_super[lv.level_id] = target
            explicit_deg[lv.level_id] = int(lv.degeneracy)

    def mapped(sid: str) -> str:
        return state_to_super.get(sid, sid)

    def source_weight(sid: str) -> float:
        if sid in state_to_super:
            return explicit_deg[sid] / group_deg[state_to_super[sid]]
        return 1.0

    # --- transitions ---
    rad_accumulator: dict[tuple[str, str], float] = defaultdict(float)
    internal_transitions = 0
    for tr in explicit.snapshot.transitions:
        up, lo = tr.upper_level_id, tr.lower_level_id
        if up not in state_to_super and lo not in state_to_super:
            continue
        m_up, m_lo = mapped(up), mapped(lo)
        if m_up == m_lo:
            internal_transitions += 1
            continue
        rad_accumulator[(m_up, m_lo)] += source_weight(up) * float(tr.einstein_a_s)
    base_energy = {lv.level_id: float(lv.energy_eV) for lv in base_levels}
    reduced_transitions: list[Transition] = []
    nonpositive_gap_transitions = 0
    for (m_up, m_lo), a_value in sorted(rad_accumulator.items()):
        if a_value <= 0:
            continue
        up_energy = base_energy.get(m_up)
        lo_energy = base_energy.get(m_lo)
        if up_energy is None or lo_energy is None:
            raise ValueError(f"missing superlevel energy for {m_up}->{m_lo}")
        gap = up_energy - lo_energy
        if gap <= 0:
            # Explicit n labels are not strictly energy-ordered across adjacent n bands (configuration mixing);
            # the reduced superlevel ordering has no positive gap for these transitions, they are dropped and counted.
            nonpositive_gap_transitions += 1
            continue
        reduced_transitions.append(Transition(
            transition_id=f"crv13_super_reduced_rad:{m_up}->{m_lo}",
            upper_level_id=m_up, lower_level_id=m_lo,
            wavelength_nm=_wavelength_nm(gap), wavelength_medium=WavelengthMedium.VACUUM,
            wavelength_kind=WavelengthKind.RITZ, einstein_a_s=float(a_value),
            source_id="crv13-m2-super-reduced",
        ))

    # --- kinetic processes ---
    explicit_unmapped_processes: list[KineticProcess] = []
    if preserve_unmapped_processes:
        for proc in explicit.processes:
            if proc.from_level_id not in state_to_super and proc.to_level_id not in state_to_super:
                if proc.unit in ("cm3/s", "cm6/s"):
                    raise ValueError(f"explicit process values must be SI before reduction: {proc.process_id}")
                explicit_unmapped_processes.append(proc)
    value_accumulator: dict[tuple[str, str, str, str], np.ndarray] = {}
    meta_by_key: dict[tuple[str, str, str, str], tuple[str, str]] = {}
    internal_processes = 0
    for proc in explicit.processes:
        frm, to = proc.from_level_id, proc.to_level_id
        if frm not in state_to_super and to not in state_to_super:
            continue
        m_from, m_to = mapped(frm), mapped(to)
        if m_from == m_to:
            internal_processes += 1
            continue
        if proc.unit in ("cm3/s", "cm6/s"):
            raise ValueError(f"explicit process values must be SI before reduction: {proc.process_id}")
        weight = source_weight(frm)
        key = (m_from, m_to, str(proc.kind), str(proc.recombination_mechanism or "none"))
        if key not in value_accumulator:
            value_accumulator[key] = np.zeros(len(TE_GRID), dtype=np.float64)
            meta_by_key[key] = (str(proc.quantity), str(proc.unit))
        values = np.asarray(proc.values, dtype=np.float64)
        if values.shape != value_accumulator[key].shape:
            raise ValueError(f"unexpected rate grid for {proc.process_id}")
        value_accumulator[key] += weight * values
    applicability = KineticApplicability(
        temperature_min_eV=float(TE_GRID[0]), temperature_max_eV=float(TE_GRID[-1]),
        electron_distribution="Maxwellian",
        note="CR v1.3 M2 superlevel-reduced aggregate of explicit n=11-20 s/p/d FAC channels; research only",
    )
    reduced_processes: list[KineticProcess] = []
    direction_conflict_processes = 0
    for (m_from, m_to, kind, mech), values in sorted(value_accumulator.items()):
        if not np.any(values > 0):
            continue
        if drop_direction_conflicts and kind in ("excitation", "deexcitation"):
            e_from = base_energy.get(m_from)
            e_to = base_energy.get(m_to)
            if e_from is not None and e_to is not None:
                gap = e_to - e_from
                if (kind == "excitation" and gap <= 0.0) or (kind == "deexcitation" and gap >= 0.0):
                    direction_conflict_processes += 1
                    continue
        quantity_name, unit_name = meta_by_key[(m_from, m_to, kind, mech)]
        reduced_processes.append(KineticProcess(
            process_id=f"crv13_super_reduced_{kind}_{mech}:{m_from}->{m_to}",
            from_level_id=m_from, to_level_id=m_to, kind=cast(ProcessKind, kind),
            recombination_mechanism=None if mech == "none" else cast(RecombinationMechanism, mech),
            quantity=cast(QuantityKind, quantity_name), unit=cast(TableUnit, unit_name),
            axis="electron_temperature_eV", grid_eV=TE_GRID,
            values=tuple(float(v) for v in values), source_id="crv13-m2-super-reduced",
            applicability=applicability.model_copy(update={"note": (applicability.note or "")[:240]}),
        ))
    base_processes = [p for p in base.processes if p.from_level_id not in super_set and p.to_level_id not in super_set]
    if preserve_unmapped_processes:
        out_processes = list(explicit_unmapped_processes) + reduced_processes
    else:
        out_processes = base_processes + reduced_processes
    base_transitions = [t for t in base.snapshot.transitions if t.upper_level_id not in super_set and t.lower_level_id not in super_set]
    payload = base.model_dump(mode="json")
    payload["snapshot"]["snapshot_id"] = snapshot_id
    payload["snapshot"]["transitions"] = [t.model_dump(mode="json") for t in base_transitions + reduced_transitions]
    payload["processes"] = [p.model_dump(mode="json") for p in out_processes]
    source = SourceRecord(
        source_id="crv13-m2-super-reduced", source_version=source_version,
        access_date=date(2026, 12, 26), source_hash="sha256:" + hashlib.sha256(f"crv13-m2-super-reduced:{source_version}".encode()).hexdigest(), license_status=LicenseStatus.UNKNOWN,
    )
    payload["snapshot"]["sources"] = [s for s in payload["snapshot"]["sources"] if s["source_id"] != source.source_id] + [source.model_dump(mode="json")]
    if preserve_unmapped_processes:
        existing_source_ids = {s["source_id"] for s in payload["snapshot"]["sources"]}
        for explicit_source in explicit.snapshot.sources:
            if explicit_source.source_id not in existing_source_ids:
                payload["snapshot"]["sources"].append(explicit_source.model_dump(mode="json"))
                existing_source_ids.add(explicit_source.source_id)
    dataset = AtomicKineticDataset.model_validate(payload)
    meta = {
        "internal_transitions_dropped": internal_transitions,
        "nonpositive_superlevel_gap_transitions_dropped": nonpositive_gap_transitions,
        "internal_processes_dropped": internal_processes,
        "group_degeneracy": group_deg,
        "base_vs_explicit_degeneracy_differences": degeneracy_differences,
        "group_state_counts": {target: len(members) for target, members in group_members.items()},
        "reduced_transition_count": len(reduced_transitions),
        "reduced_process_count": len(reduced_processes),
        "direction_conflict_processes_dropped": direction_conflict_processes,
        "unmapped_explicit_processes_preserved": len(explicit_unmapped_processes),
    }
    return dataset, meta
