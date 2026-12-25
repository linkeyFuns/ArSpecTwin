# ruff: noqa: E501, E741
# ruff: noqa: E501
"""CR v1.3 targeted s/p/d n=11-20 assembly: explicit FAC model, reduced same-data model and one-factor channel substitutions."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.cross_section_rates import maxwellian_rate_from_cross_section
from arspectwin.atomic.data_hub.fac_backend import (
    parse_fac_levels,
    parse_fac_rate_table,
    parse_fac_rr_table,
    parse_fac_transition_table,
)
from arspectwin.atomic.data_hub.records import CrossSectionData
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticProcess,
)
from arspectwin.kinetics.rate_evaluation import interpolate_rate_curve_loglog
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import (
    AtomicLevel,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)
from arspectwin.simulate.cr_model_registry import (
    get_model_entry,
    load_registry,
    verify_model_dataset,
)
from scripts.akd_common import ROOT, new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_SPD_ASSEMBLY_SUMMARY.json"
FAC_DIR = ROOT / "outputs/akd01-akd07/runs/crv13_spd_fac"
BASE_MODEL_ID = "crv12_306state"
NEW_SOURCE_ID = "crv13-fac-spd-explicit"
FAC_SOURCE_ID = "crv13-fac-spd-reduced"
NIST_IP_EV = 15.7596119
T_RR = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)
T_CE = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
PARENT_BY_TWO_J = {3: "ArII:T01", 1: "ArII:T02"}
BANDS = {"11_15": tuple(range(11, 16)), "16_20": tuple(range(16, 21))}
SUPER_IDS = {f"{band}_{l}": f"ArI:AKD98_S{band}_{l}" for band in BANDS for l in ("s", "p", "d")}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _jstr(two_j: int) -> str:
    return str(two_j // 2) if two_j % 2 == 0 else f"{two_j}/2"


def _state_two_j(level: Any) -> int:
    if getattr(level, "j_value", None) is not None:
        try:
            return int(round(2.0 * float(level.j_value)))
        except (TypeError, ValueError):
            pass
    return int(level.degeneracy) - 1


def _curve(blocks: list[dict[str, Any]], temps: tuple[float, ...] = T_CE, *, column: int = 2, factor: float = 1e-16) -> tuple[float, ...]:
    merged: dict[float, float] = defaultdict(float)
    for block in blocks:
        for row in block["rows"]:
            if len(row) > column:
                merged[float(row[0])] += float(row[column]) * factor
    vals = np.asarray([max(merged.get(t, 0.0), 0.0) for t in temps], dtype=np.float64)
    if not np.any(vals > 0):
        return tuple(0.0 for _ in TE_GRID)
    interp = interpolate_rate_curve_loglog(temps, vals, TE_GRID)
    return tuple(float(v) for v in interp)


def _detailed_balance(k_exc: np.ndarray, gap_eV: float, g_low: int, g_up: int) -> np.ndarray:
    if gap_eV < 0 or g_low <= 0 or g_up <= 0:
        raise ValueError("invalid detailed-balance inputs")
    return (g_low / g_up) * np.exp(gap_eV / np.asarray(TE_GRID, dtype=np.float64)) * k_exc


def _map_base_levels(fac_levels: list[dict[str, Any]], base_levels: list[Any]) -> dict[int, str]:
    """Deterministic config + two_j + energy-rank mapping for base explicit and low states."""
    mapped: dict[int, str] = {}
    base_targets: dict[tuple[str, int], list[Any]] = defaultdict(list)
    for lv in base_levels:
        if lv.species != "ArI" or "superlevel" in str(lv.configuration):
            continue
        conf = _norm(lv.configuration)
        two_j = _state_two_j(lv)
        if conf == "3s23p6":
            base_targets[("3p6", 0)].append(lv)
        elif conf.startswith("3p5"):
            base_targets[(conf, two_j)].append(lv)
        elif conf.endswith(")4s"):
            base_targets[("3p54s1", two_j)].append(lv)
        elif conf.endswith(")4p"):
            base_targets[("3p54p1", two_j)].append(lv)
    for k in base_targets:
        base_targets[k].sort(key=lambda lv: float(lv.energy_eV))
    fac_groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for lv in fac_levels:
        conf = _norm(lv["configuration"])
        if conf in ("3p6", "3p54s1", "3p54p1") or conf.startswith("3p5"):
            fac_groups[(conf, int(lv["two_j"]))].append(lv)
    for k, items in fac_groups.items():
        if k not in base_targets:
            continue
        items.sort(key=lambda lv: float(lv["energy_eV"]))
        targets = base_targets[k]
        if len(items) != len(targets):
            raise ValueError(f"FAC/base level count mismatch for {k}: {len(items)} vs {len(targets)}")
        for rank, lv in enumerate(items):
            mapped[int(lv["index"])] = targets[rank].level_id
    return mapped


def _new_state_id(conf: str, two_j: int, rank: int) -> str:
    m = re.fullmatch(r"3p5(\d+)([spd])1", conf)
    if not m:
        raise ValueError(f"not a new s/p/d config: {conf}")
    return f"ArI:CRV13_{m.group(1)}{m.group(2)}_tj{two_j}_r{rank}"


def _map_new_levels(fac_levels: list[dict[str, Any]], bands: tuple[str, ...]) -> dict[int, str]:
    allowed_n = {n for band in bands for n in BANDS[band]}
    groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for lv in fac_levels:
        conf = _norm(lv["configuration"])
        m = re.fullmatch(r"3p5(\d+)([spd])1", conf)
        if m and int(m.group(1)) in allowed_n:
            groups[(conf, int(lv["two_j"]))].append(lv)
    mapped: dict[int, str] = {}
    for (conf, two_j), items in groups.items():
        items.sort(key=lambda lv: float(lv["energy_eV"]))
        for rank, lv in enumerate(items):
            mapped[int(lv["index"])] = _new_state_id(conf, two_j, rank)
    return mapped


def _super_id_for_conf(conf: str) -> str:
    m = re.fullmatch(r"3p5(\d+)([spd])1", conf)
    if not m:
        raise ValueError(f"not a s/p/d config: {conf}")
    n, l = int(m.group(1)), m.group(2)
    band = "11_15" if 11 <= n <= 15 else "16_20"
    return SUPER_IDS[f"{band}_{l}"]


def _superlevel_bands(super_id: str) -> str | None:
    for key, sid in SUPER_IDS.items():
        if sid == super_id:
            return key
    return None


def _assemble_payload(base: AtomicKineticDataset, levels: list[AtomicLevel], transitions: list[Transition], processes: list[KineticProcess], snapshot_id: str, new_source: SourceRecord) -> AtomicKineticDataset:
    payload = base.model_dump(mode="json")
    payload["snapshot"]["snapshot_id"] = snapshot_id
    payload["snapshot"]["levels"] = [lv.model_dump(mode="json") for lv in levels]
    payload["snapshot"]["transitions"] = [t.model_dump(mode="json") for t in transitions]
    payload["processes"] = [p.model_dump(mode="json") for p in processes]
    sources = [s for s in payload["snapshot"]["sources"] if s["source_id"] != new_source.source_id]
    sources.append(new_source.model_dump(mode="json"))
    payload["snapshot"]["sources"] = sources
    return AtomicKineticDataset.model_validate(payload)


def _rr_rates_by_state(rr_lev_path: Path, rr_path: Path, state_map: dict[int, str]) -> dict[tuple[str, str], np.ndarray]:
    rr_lev = parse_fac_levels(rr_lev_path)
    rr_by_idx = {int(lv["index"]): lv for lv in rr_lev}
    blocks = parse_fac_rr_table(rr_path)
    rates: dict[tuple[str, str], np.ndarray] = defaultdict(lambda: np.zeros(len(T_RR), dtype=np.float64))
    for block in blocks:
        lower_idx, upper_idx = int(block["lower_index"]), int(block["upper_index"])
        if lower_idx not in state_map or upper_idx not in rr_by_idx:
            continue
        upper = rr_by_idx[upper_idx]
        if _norm(upper["configuration"]) != "3p5":
            continue
        parent = PARENT_BY_TWO_J.get(int(upper["two_j"]))
        if parent is None:
            continue
        rows = np.asarray(block["rows"], dtype=np.float64)
        if rows.size == 0:
            continue
        cs = CrossSectionData(
            source_id="fac_rr",
            process_id=f"rr:{lower_idx}->{upper_idx}",
            species="ArI",
            charge=0,
            process="radiative_recombination",
            target="ArI bound level",
            threshold_eV=float(block["threshold_eV"]),
            energy_grid_eV=tuple(float(v) for v in rows[:, 0]),
            cross_section_m2=tuple(float(v) * 1e-24 for v in rows[:, 1]),
            source_unit="eV; printed RR cross section (10^-24 m^2)",
            canonical_unit="eV; m^2",
            conversion_factor_to_si=1e-24,
            mapping_status="FAC RR block indices",
        )
        vals = np.asarray([maxwellian_rate_from_cross_section(cs, t) for t in T_RR], dtype=np.float64)
        rates[(parent, state_map[lower_idx])] += vals
    return rates


def _build_explicit(base: AtomicKineticDataset, bands: tuple[str, ...], fac: dict[str, Any]) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    fast_lev = fac["fast_lev"]
    fast_by_idx = {int(lv["index"]): lv for lv in fast_lev}
    new_map = _map_new_levels(fast_lev, bands)
    base_map = _map_base_levels(fast_lev, list(base.snapshot.levels))
    if len(set(new_map.values())) < 1:
        raise ValueError("no new levels mapped")
    new_state_ids = set(new_map.values())
    ion_levels = [lv for lv in fast_lev if _norm(lv["configuration"]) == "3p5"]
    shift = NIST_IP_EV - min(float(lv["energy_eV"]) for lv in ion_levels)
    removed_sup = {SUPER_IDS[f"{band}_{l}"] for band in bands for l in ("s", "p", "d")}
    existing_energy = {lv.level_id: float(lv.energy_eV) for lv in base.snapshot.levels if lv.level_id not in removed_sup}
    existing_deg = {lv.level_id: int(lv.degeneracy) for lv in base.snapshot.levels if lv.level_id not in removed_sup}
    new_levels: list[AtomicLevel] = []
    new_energy: dict[str, float] = {}
    new_deg: dict[str, int] = {}
    for lv in fast_lev:
        idx = int(lv["index"])
        if idx not in new_map:
            continue
        sid = new_map[idx]
        conf = _norm(lv["configuration"])
        m = re.fullmatch(r"3p5(\d+)([spd])1", conf)
        assert m is not None
        label = f"{m.group(1)}{m.group(2)}"
        e_new = float(lv["energy_eV"]) + shift
        tj = int(lv["two_j"])
        new_energy[sid] = e_new
        new_deg[sid] = tj + 1
        new_levels.append(AtomicLevel(
            level_id=sid, species="ArI", display_name=f"ArI 3p5.{label}1 CRV13 explicit J={_jstr(tj)}",
            energy_eV=e_new, degeneracy=tj + 1, source_id=NEW_SOURCE_ID, configuration=f"3p5.{label}1",
            term=f"CRV13 FAC {label}", j_value=_jstr(tj),
        ))
    all_energy = existing_energy | new_energy
    existing_deg | new_deg
    fast_to_state = {**base_map, **new_map}
    # Radiative transitions from FAC TR (upper = new states).
    tr_rows = parse_fac_transition_table(fac["fast_tr"])
    new_transitions: list[Transition] = []
    seen_tid: set[str] = set()
    skipped_lower: Counter[str] = Counter()
    for row in tr_rows:
        up_idx, lo_idx = int(row["upper_index"]), int(row["lower_index"])
        if up_idx not in new_map:
            continue
        up_sid = new_map[up_idx]
        if lo_idx not in fast_to_state:
            skipped_lower[_norm(fast_by_idx[lo_idx]["configuration"])] += 1
            continue
        lo_sid = fast_to_state[lo_idx]
        if lo_sid == up_sid or row["a_s"] <= 0:
            continue
        gap = all_energy[up_sid] - all_energy[lo_sid]
        if gap <= 0:
            continue
        tid = f"crv13_fac_rad:{up_sid}->{lo_sid}"
        if tid in seen_tid:
            continue
        seen_tid.add(tid)
        new_transitions.append(Transition(
            transition_id=tid, upper_level_id=up_sid, lower_level_id=lo_sid,
            wavelength_nm=1239.841984 / gap, wavelength_medium=WavelengthMedium.VACUUM,
            wavelength_kind=WavelengthKind.RITZ, einstein_a_s=float(row["a_s"]), source_id=NEW_SOURCE_ID,
        ))
    applicability = KineticApplicability(
        temperature_min_eV=float(TE_GRID[0]), temperature_max_eV=float(TE_GRID[-1]),
        electron_distribution="Maxwellian",
        note="CR v1.3 targeted explicit s/p/d n=11-20 FAC fast+CE+RR research candidate; theoretical only",
    )
    new_procs: list[KineticProcess] = []
    seen_pid: set[str] = set()

    def add_proc(pid: str, frm: str, to: str, kind: str, values: list[float] | tuple[float, ...], *, mechanism: str | None = None, quantity: str = "maxwellian_rate", unit: str = "m3/s") -> None:
        if pid in seen_pid or not any(float(v) > 0 for v in values):
            return
        seen_pid.add(pid)
        new_procs.append(KineticProcess(
            process_id=pid, from_level_id=frm, to_level_id=to, kind=kind, recombination_mechanism=mechanism,
            quantity=quantity, unit=unit, axis="electron_temperature_eV", grid_eV=TE_GRID,
            values=tuple(float(v) for v in values), source_id=NEW_SOURCE_ID,
            applicability=applicability.model_copy(update={"note": applicability.note[:240]}),
        ))

    # CI and paired TBR from FAC fast.
    ci_blocks = parse_fac_rate_table(fac["fast_ci"])
    ci_pairs = 0
    tbr_pairs = 0
    for idx in sorted(new_map):
        sid = new_map[idx]
        for target_tj, target_sid in ((3, "ArII:T01"), (1, "ArII:T02")):
            blocks = [b for b in ci_blocks if int(b["lower_index"]) == idx and int(b["upper_index"]) in fast_by_idx and _norm(fast_by_idx[int(b["upper_index"])]["configuration"]) == "3p5" and int(fast_by_idx[int(b["upper_index"])]["two_j"]) == target_tj]
            if not blocks:
                continue
            ci_vals = _curve(blocks)
            if not any(v > 0 for v in ci_vals):
                continue
            add_proc(f"crv13_fac_ion:{sid}->{target_sid}", sid, target_sid, "ionization", ci_vals)
            ci_pairs += 1
            threshold = max(NIST_IP_EV + float(existing_energy.get(target_sid, 0.0)) - new_energy[sid], 0.0)
            target_deg = int(existing_deg.get(target_sid, 2))
            tbr_vals = [float(three_body_from_ionization(k, t, ionization_energy_eV=threshold, neutral_statistical_weight=new_deg[sid], ion_statistical_weight=target_deg)) for k, t in zip(ci_vals, TE_GRID, strict=True)]
            add_proc(f"crv13_fac_tbr:{target_sid}->{sid}", target_sid, sid, "recombination", tbr_vals, mechanism="three_body", quantity="maxwellian_three_body_rate", unit="m6/s")
            tbr_pairs += 1
    # CE from one or more FAC CE tables (full/fallback/parallel chunks).
    ce_sources = fac.get("ce_sources") or [{"lev": fac["ce_lev"], "ce": fac["ce"]}]
    ce_pairs = 0
    ce_skipped: Counter[str] = Counter()
    seen_ce_pairs: set[tuple[str, str]] = set()
    for ce_src in ce_sources:
        ce_lev = ce_src["lev"] if isinstance(ce_src["lev"], list) else parse_fac_levels(Path(ce_src["lev"]))
        ce_new_map = _map_new_levels(ce_lev, bands)
        ce_base_map = _map_base_levels(ce_lev, list(base.snapshot.levels))
        ce_to_state = {**ce_base_map, **ce_new_map}
        ce_by_idx = {int(lv["index"]): lv for lv in ce_lev}
        ce_blocks = parse_fac_rate_table(Path(ce_src["ce"]))
        for block in ce_blocks:
            lo_idx, up_idx = int(block["lower_index"]), int(block["upper_index"])
            if up_idx not in ce_new_map:
                ce_skipped["upper_not_new"] += 1
                continue
            up_sid = ce_new_map[up_idx]
            if up_sid not in new_state_ids:
                ce_skipped["upper_not_in_explicit"] += 1
                continue
            if lo_idx not in ce_to_state:
                ce_skipped[_norm(ce_by_idx[lo_idx]["configuration"])] += 1
                continue
            lo_sid = ce_to_state[lo_idx]
            if (lo_sid, up_sid) in seen_ce_pairs:
                continue
            seen_ce_pairs.add((lo_sid, up_sid))
            gap = new_energy[up_sid] - float(existing_energy[lo_sid])
            if gap <= 0:
                ce_skipped["energy_order"] += 1
                continue
            k_exc = np.asarray(_curve([block]), dtype=np.float64)
            if not np.any(k_exc > 0):
                ce_skipped["zero_rate"] += 1
                continue
            k_deexc = _detailed_balance(k_exc, gap, int(existing_deg[lo_sid]), new_deg[up_sid])
            add_proc(f"crv13_fac_exc:{lo_sid}->{up_sid}", lo_sid, up_sid, "excitation", [float(v) for v in k_exc])
            add_proc(f"crv13_fac_deexc:{up_sid}->{lo_sid}", up_sid, lo_sid, "deexcitation", [float(v) for v in k_deexc])
            ce_pairs += 1
    # RR from the dedicated spd_rr FAC run; map by explicit config/J/energy-rank.
    rr_lev = parse_fac_levels(fac["rr_lev"])
    rr_new_map = _map_new_levels(rr_lev, bands)
    if set(rr_new_map.values()) != new_state_ids:
        raise ValueError("RR new-state mapping mismatch")
    rr_rates = _rr_rates_by_state(fac["rr_lev"], fac["rr"], {**rr_new_map})
    rr_added = 0
    for (parent, sid), vals_native in sorted(rr_rates.items()):
        if not np.any(vals_native > 0):
            continue
        grid_vals = interpolate_rate_curve_loglog(T_RR, vals_native, TE_GRID)
        add_proc(f"crv13_rr:{parent}->{sid}", parent, sid, "recombination", [float(v) for v in grid_vals], mechanism="radiative")
        rr_added += 1
    # Merge with base minus removed superlevels and their channels.
    keep_levels = [lv for lv in base.snapshot.levels if lv.level_id not in removed_sup]
    keep_transitions = [t for t in base.snapshot.transitions if t.upper_level_id not in removed_sup and t.lower_level_id not in removed_sup]
    keep_procs = [p for p in base.processes if p.from_level_id not in removed_sup and p.to_level_id not in removed_sup]
    all_level_ids = {lv.level_id for lv in keep_levels} | new_state_ids
    if not new_state_ids <= all_level_ids:
        raise ValueError("new state missing")
    src = SourceRecord(source_id=NEW_SOURCE_ID, source_version="crv13-spd-fac-2026-12-25", access_date=date(2026, 12, 25), source_hash=f"sha256:{sha256_file(FAC_DIR / 'spd.lev')}", license_status=LicenseStatus.UNKNOWN)
    ds = _assemble_payload(base, keep_levels + new_levels, keep_transitions + new_transitions, keep_procs + new_procs, f"crv13-explicit-{'all' if len(bands) == 2 else bands[0]}-v1.0.0", src)
    meta = {
        "bands": list(bands), "removed_superlevels": sorted(removed_sup), "new_states": len(new_state_ids),
        "new_levels": len(new_levels), "new_transitions": len(new_transitions), "ci_pairs": ci_pairs, "tbr_pairs": tbr_pairs,
        "ce_pairs": ce_pairs, "ce_skipped": dict(ce_skipped), "rr_processes": rr_added,
        "skipped_lower_configs": dict(skipped_lower), "fac_energy_shift_eV": shift,
        "dataset_sha256": sha256_file_from_json(ds),
        "level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions), "process_count": len(ds.processes),
    }
    return ds, meta


def sha256_file_from_json(ds: AtomicKineticDataset) -> str:
    payload = json.dumps(ds.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _aggregate_to_superlevels(explicit: AtomicKineticDataset, base: AtomicKineticDataset, bands: tuple[str, ...], super_ids: set[str]) -> dict[str, Any]:
    """Collapse explicit CRV13 n-band states to original superlevel states using degeneracy-weighted loss and summed gain."""
    new_states = [lv for lv in explicit.snapshot.levels if lv.level_id.startswith("ArI:CRV13_")]
    if not new_states:
        raise ValueError("no new explicit states")
    group_of: dict[str, str] = {}
    group_deg: dict[str, int] = defaultdict(int)
    for lv in new_states:
        m = re.fullmatch(r"3p5(\d+)([spd])1", _norm(lv.configuration))
        if not m:
            raise ValueError(f"unexpected new state config: {lv.configuration}")
        sup = _super_id_for_conf(_norm(lv.configuration))
        if sup not in super_ids:
            raise ValueError(f"superlevel {sup} not in selected set")
        group_of[lv.level_id] = sup
        group_deg[sup] += int(lv.degeneracy)
    deg_new = {lv.level_id: int(lv.degeneracy) for lv in new_states}
    # Aggregate transitions (radiative) with degeneracy-weighted source state.
    rad_by_key: dict[tuple[str, str], float] = defaultdict(float)
    internal_rad = 0
    for tr in explicit.snapshot.transitions:
        up, lo = tr.upper_level_id, tr.lower_level_id
        if up not in group_of and lo not in group_of:
            continue
        m_up = group_of.get(up, up)
        m_lo = group_of.get(lo, lo)
        if m_up == m_lo:
            internal_rad += 1
            continue
        weight = (deg_new[up] / group_deg[group_of[up]]) if up in group_of else 1.0
        rad_by_key[(m_up, m_lo)] += weight * float(tr.einstein_a_s)
    new_transitions: list[Transition] = []
    base_energy = {lv.level_id: float(lv.energy_eV) for lv in base.snapshot.levels}
    for (up, lo), a_val in sorted(rad_by_key.items()):
        if a_val <= 0:
            continue
        if up in base_energy and lo in base_energy:
            gap = base_energy[up] - base_energy[lo]
        else:
            raise ValueError(f"missing superlevel energy for {up}->{lo}")
        if gap <= 0:
            continue
        new_transitions.append(Transition(
            transition_id=f"crv13_reduced_rad:{up}->{lo}", upper_level_id=up, lower_level_id=lo,
            wavelength_nm=1239.841984 / gap, wavelength_medium=WavelengthMedium.VACUUM,
            wavelength_kind=WavelengthKind.RITZ, einstein_a_s=float(a_val), source_id=FAC_SOURCE_ID,
        ))
    # Aggregate kinetic processes by mapped endpoints + kind + mechanism.
    agg_values: dict[tuple[str, str, str, str], np.ndarray] = {}
    process_meta: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    internal_procs = 0
    for p in explicit.processes:
        frm, to = p.from_level_id, p.to_level_id
        if frm not in group_of and to not in group_of:
            continue
        m_from = group_of.get(frm, frm)
        m_to = group_of.get(to, to)
        if m_from == m_to:
            internal_procs += 1
            continue
        weight = deg_new[frm] / group_deg[group_of[frm]] if frm in group_of else 1.0
        vals = np.asarray(p.values_si(), dtype=np.float64)
        if p.unit in ("cm3/s", "cm6/s"):
            raise ValueError("explicit process values expected in SI units before aggregation")
        key = (m_from, m_to, p.kind, str(p.recombination_mechanism or "none"))
        if key not in agg_values:
            agg_values[key] = np.zeros(len(TE_GRID), dtype=np.float64)
            process_meta[key] = {"quantity": p.quantity, "unit": p.unit}
        agg_values[key] += weight * vals
    new_procs: list[KineticProcess] = []
    applicability = KineticApplicability(
        temperature_min_eV=float(TE_GRID[0]), temperature_max_eV=float(TE_GRID[-1]),
        electron_distribution="Maxwellian",
        note="CR v1.3 reduced superlevel aggregated from explicit FAC s/p/d channels; research only",
    )
    for (m_from, m_to, kind, mech), vals in sorted(agg_values.items()):
        if not np.any(vals > 0):
            continue
        meta = process_meta[(m_from, m_to, kind, mech)]
        pid = f"crv13_reduced_{kind}_{mech}:{m_from}->{m_to}"
        if pid in {p.process_id for p in new_procs}:
            continue
        new_procs.append(KineticProcess(
            process_id=pid, from_level_id=m_from, to_level_id=m_to, kind=kind,
            recombination_mechanism=None if mech == "none" else mech,
            quantity=meta["quantity"], unit=meta["unit"], axis="electron_temperature_eV",
            grid_eV=TE_GRID, values=tuple(float(v) for v in vals),
            source_id=FAC_SOURCE_ID, applicability=applicability.model_copy(update={"note": applicability.note[:240]}),
        ))
    base_procs = [p for p in base.processes if not (p.from_level_id in super_ids or p.to_level_id in super_ids)]
    base_trans = [t for t in base.snapshot.transitions if not (t.upper_level_id in super_ids or t.lower_level_id in super_ids)]
    src = SourceRecord(source_id=FAC_SOURCE_ID, source_version="crv13-spd-reduced-2026-12-25", access_date=date(2026, 12, 25), source_hash=f"sha256:{sha256_file(FAC_DIR / 'spd.lev')}", license_status=LicenseStatus.UNKNOWN)
    ds = _assemble_payload(base, list(base.snapshot.levels), base_trans + new_transitions, base_procs + new_procs, "crv13-reduced-spd-v1.0.0", src)
    return {
        "dataset": ds, "group_of": group_of, "group_deg": dict(group_deg),
        "transitions": new_transitions, "processes": new_procs,
        "transitions_by_category": {"radiative": new_transitions},
        "processes_by_category": {
            "rr": [p for p in new_procs if p.kind == "recombination" and p.recombination_mechanism == "radiative"],
            "ion_tbr": [p for p in new_procs if p.kind == "ionization" or (p.kind == "recombination" and p.recombination_mechanism == "three_body")],
            "collisional": [p for p in new_procs if p.kind in ("excitation", "deexcitation")],
        },
        "internal_transitions_dropped": internal_rad, "internal_processes_dropped": internal_procs,
    }


def _channel_subset_model(base: AtomicKineticDataset, aggregated: dict[str, Any], super_ids: set[str], categories: tuple[str, ...], snapshot_id: str) -> AtomicKineticDataset:
    """Build 306-state base with only selected superlevel channel categories replaced by explicit-derived aggregates."""
    new_trans = aggregated["transitions_by_category"]["radiative"] if "radiative" in categories else []
    new_procs: list[KineticProcess] = []
    if "rr" in categories:
        new_procs.extend(aggregated["processes_by_category"]["rr"])
    if "ion_tbr" in categories:
        new_procs.extend(aggregated["processes_by_category"]["ion_tbr"])
    if "collisional" in categories:
        new_procs.extend(aggregated["processes_by_category"]["collisional"])

    def touches_super(p: KineticProcess) -> bool:
        return p.from_level_id in super_ids or p.to_level_id in super_ids

    def keep_proc(p: KineticProcess) -> bool:
        if not touches_super(p):
            return True
        if "rr" in categories and p.kind == "recombination" and p.recombination_mechanism == "radiative":
            return False
        if "ion_tbr" in categories and (p.kind == "ionization" or (p.kind == "recombination" and p.recombination_mechanism == "three_body")):
            return False
        return not ("collisional" in categories and p.kind in ("excitation", "deexcitation"))

    def keep_trans(t: Transition) -> bool:
        if not (t.upper_level_id in super_ids or t.lower_level_id in super_ids):
            return True
        return "radiative" not in categories

    src = SourceRecord(source_id=FAC_SOURCE_ID, source_version="crv13-spd-factor-2026-12-25", access_date=date(2026, 12, 25), source_hash=f"sha256:{sha256_file(FAC_DIR / 'spd.lev')}", license_status=LicenseStatus.UNKNOWN)
    procs = [p for p in base.processes if keep_proc(p)] + new_procs
    trans = [t for t in base.snapshot.transitions if keep_trans(t)] + new_trans
    return _assemble_payload(base, list(base.snapshot.levels), trans, procs, snapshot_id, src)


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_spd_assembly", run_id)
    for required in ("spd.lev", "spd.tr.txt", "spd.cir", "crv13_spd_rr.lev", "crv13_spd_rr.rr"):
        path = FAC_DIR / required
        if not path.is_file() or path.stat().st_size == 0:
            raise FileNotFoundError(f"CR v1.3 FAC output missing/empty: {path}")
    ce_scope_path = FAC_DIR / "ce_scope.json"
    ce_scope: dict[str, Any]
    if ce_scope_path.is_file():
        ce_scope = json.loads(ce_scope_path.read_text(encoding="utf-8"))
    else:
        chunk_dir = ROOT / "outputs/akd01-akd07/runs/crv13_spd_chunks"
        chunk_sources = []
        for i in range(5):
            old_lev = chunk_dir / f"c{i}/oldce.lev"
            old_cer = chunk_dir / f"c{i}/spdc{i}_old.cer"
            if old_lev.is_file() and old_cer.is_file():
                chunk_sources.append({"lev": old_lev, "ce": old_cer})
            else:
                chunk_sources.append({"lev": chunk_dir / f"c{i}/spdc{i}.lev", "ce": chunk_dir / f"c{i}/spdc{i}.cer"})
        if (FAC_DIR / "spdce.cer").is_file() and (FAC_DIR / "spdce.cer").stat().st_size > 0:
            ce_scope = {"mode": "full_planned_lower_groups", "lower_groups": ["g", "s", "p", "d3", "s5", "p5", "d4", "d5", "d6", "f4", "f5"], "sources": [{"lev": "outputs/akd01-akd07/runs/crv13_spd_fac/spdce.lev", "ce": "outputs/akd01-akd07/runs/crv13_spd_fac/spd.cer"}]}
        elif all(Path(src["ce"]).is_file() and Path(src["ce"]).stat().st_size > 0 for src in chunk_sources):
            ce_scope = {"mode": "parallel_chunk_dominant_lower_groups", "lower_groups": ["g", "s", "p", "s5", "d4"], "sources": [{"lev": s["lev"].relative_to(ROOT).as_posix(), "ce": s["ce"].relative_to(ROOT).as_posix()} for s in chunk_sources]}
        else:
            fb_cer = ROOT / "outputs/akd01-akd07/runs/crv13_spd_fallback/spdfb.cer"
            fb_lev = ROOT / "outputs/akd01-akd07/runs/crv13_spd_fallback/spdfb.lev"
            if fb_cer.is_file() and fb_cer.stat().st_size > 0:
                ce_scope = {"mode": "fallback_dominant_lower_groups", "lower_groups": ["g", "s", "p", "s5", "d4"], "sources": [{"lev": fb_lev.relative_to(ROOT).as_posix(), "ce": fb_cer.relative_to(ROOT).as_posix()}]}
            else:
                raise FileNotFoundError("CR v1.3 CE output missing: full/parallel-chunk/fallback all unavailable")
    ce_sources = []
    for src in ce_scope["sources"]:
        lev_path = ROOT / src["lev"]
        cer_path = ROOT / src["ce"]
        if not lev_path.is_file() or not cer_path.is_file() or cer_path.stat().st_size == 0:
            raise FileNotFoundError(f"CR v1.3 CE source missing/empty: {lev_path} / {cer_path}")
        ce_sources.append({"lev": parse_fac_levels(lev_path), "lev_path": lev_path, "ce": cer_path})
    registry = load_registry()
    entry = get_model_entry(registry, BASE_MODEL_ID)
    base = verify_model_dataset(entry)
    fac = {
        "fast_lev": parse_fac_levels(FAC_DIR / "spd.lev"),
        "fast_tr": FAC_DIR / "spd.tr.txt",
        "fast_ci": FAC_DIR / "spd.cir",
        "ce_sources": ce_sources,
        "rr_lev": FAC_DIR / "crv13_spd_rr.lev",
        "rr": FAC_DIR / "crv13_spd_rr.rr",
    }
    models: dict[str, AtomicKineticDataset] = {}
    meta: dict[str, Any] = {}
    e15, m15 = _build_explicit(base, ("11_15",), fac)
    e20, m20 = _build_explicit(base, ("11_15", "16_20"), fac)
    models["E15_explicit_n11_15"] = e15
    models["E20_explicit_n11_20"] = e20
    meta["E15_explicit_n11_15"] = m15
    meta["E20_explicit_n11_20"] = m20
    # Reduced models from the same explicit data, retaining original 306 superlevel level identities.
    sup15 = {SUPER_IDS[f"11_15_{l}"] for l in ("s", "p", "d")}
    sup20 = {SUPER_IDS[f"{b}_{l}"] for b in ("11_15", "16_20") for l in ("s", "p", "d")}
    agg15 = _aggregate_to_superlevels(e15, base, ("11_15",), sup15)
    agg20 = _aggregate_to_superlevels(e20, base, ("11_15", "16_20"), sup20)
    r15 = _channel_subset_model(base, agg15, sup15, ("radiative", "rr", "ion_tbr", "collisional"), "crv13-reduced-n11-15-v1.0.0")
    r20 = _channel_subset_model(base, agg20, sup20, ("radiative", "rr", "ion_tbr", "collisional"), "crv13-reduced-n11-20-v1.0.0")
    models["R15_reduced_n11_15"] = r15
    models["R20_reduced_n11_20"] = r20
    meta["R15_reduced_n11_15"] = {"internal_transitions_dropped": agg15["internal_transitions_dropped"], "internal_processes_dropped": agg15["internal_processes_dropped"], "super_groups": agg15["group_deg"]}
    meta["R20_reduced_n11_20"] = {"internal_transitions_dropped": agg20["internal_transitions_dropped"], "internal_processes_dropped": agg20["internal_processes_dropped"], "super_groups": agg20["group_deg"]}
    # One-factor substitutions on 306 base for the all-band n=11-20 data.
    for name, cats in (
        ("F_RR", ("rr",)),
        ("F_radiative_cascade", ("radiative",)),
        ("F_ion_TBR", ("ion_tbr",)),
        ("F_collisional", ("collisional",)),
    ):
        ds = _channel_subset_model(base, agg20, sup20, cats, f"crv13-factor-{name}-v1.0.0")
        models[name] = ds
        meta[name] = {"categories": list(cats), "level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions), "process_count": len(ds.processes)}
    files: dict[str, Any] = {}
    for name, ds in models.items():
        path = out_dir / f"{name}_dataset.json"
        write_json(path, ds.model_dump(mode="json"))
        files[name] = {
            "dataset_path": path.relative_to(ROOT).as_posix(),
            "dataset_sha256": sha256_file(path),
            "level_count": len(ds.snapshot.levels),
            "transition_count": len(ds.snapshot.transitions),
            "process_count": len(ds.processes),
            "metadata": meta[name],
        }
        print(f"CRV13 assembled {name}: levels={len(ds.snapshot.levels)} procs={len(ds.processes)}", flush=True)
    ce_source_hashes = [{"lev": src["lev_path"].relative_to(ROOT).as_posix(), "lev_sha256": sha256_file(src["lev_path"]), "cer": Path(src["ce"]).relative_to(ROOT).as_posix(), "cer_sha256": sha256_file(Path(src["ce"]))} for src in ce_sources]
    combined_ce_hash = hashlib.sha256("".join(item["cer_sha256"] for item in ce_source_hashes).encode("utf-8")).hexdigest()
    fac_inputs = {
        "fac_dir": FAC_DIR.relative_to(ROOT).as_posix(),
        "ce_lower_groups": ce_scope.get("lower_groups", []),
        "ce_scope_mode": ce_scope.get("mode", "full_planned_lower_groups"),
        "ce_sources": ce_source_hashes,
        "fast_lev_sha256": sha256_file(FAC_DIR / "spd.lev"),
        "fast_tr_sha256": sha256_file(FAC_DIR / "spd.tr.txt"),
        "fast_cir_sha256": sha256_file(FAC_DIR / "spd.cir"),
        "ce_lev_sha256": ce_source_hashes[0]["lev_sha256"] if len(ce_source_hashes) == 1 else None,
        "ce_cer_sha256": ce_source_hashes[0]["cer_sha256"] if len(ce_source_hashes) == 1 else None,
        "ce_combined_sha256": combined_ce_hash,
        "rr_lev_sha256": sha256_file(FAC_DIR / "crv13_spd_rr.lev"),
        "rr_rr_sha256": sha256_file(FAC_DIR / "crv13_spd_rr.rr"),
        "fac_scripts": {
            "fast": "scripts/fac_inputs/crv13_spd_fast.py",
            "ce": "scripts/fac_inputs/crv13_spd_ce.py",
            "rr": "scripts/fac_inputs/crv13_spd_rr.py",
        },
        "fac_version": "1.1.5",
        "environment": "WSL2 $HOME/akd-fac pfac Python 3.12",
        "energy_grid_rr_eV": [0.0001, 200.0],
        "temperature_grid_ce_eV": list(T_CE),
        "temperature_grid_rr_eV": list(T_RR),
        "energy_shift_eV": m20["fac_energy_shift_eV"],
        "nist_ip_eV": NIST_IP_EV,
    }
    checks = {
        "all_required_fac_outputs_present": True,
        "explicit_n11_15_state_count_matches": len(e15.snapshot.levels) == 306 - 3 + (m15["new_states"]),
        "explicit_n11_20_state_count_matches": len(e20.snapshot.levels) == 306 - 6 + (m20["new_states"]),
        "new_states_cover_20d": any(lv.configuration == "3p5.20d1" for lv in e20.snapshot.levels),
        "reduced_models_keep_306_levels": len(r15.snapshot.levels) == 306 and len(r20.snapshot.levels) == 306,
        "factor_models_keep_306_levels": all(len(models[n].snapshot.levels) == 306 for n in ("F_RR", "F_radiative_cascade", "F_ion_TBR", "F_collisional")),
        "no_effective_rate_or_duplicate_ids": all(all(p.quantity != "effective_cr_rate" for p in ds.processes) and len({p.process_id for p in ds.processes}) == len(ds.processes) and len({t.transition_id for t in ds.snapshot.transitions}) == len(ds.snapshot.transitions) for ds in models.values()),
        "rr_20d_mapping_present": sum(1 for (parent, sid) in _rr_rates_by_state(fac["rr_lev"], fac["rr"], {**_map_new_levels(parse_fac_levels(fac["rr_lev"]), ("11_15", "16_20"))}) if sid.startswith("ArI:CRV13_20d")) > 0,
    }
    summary = {
        "milestone": "CR v1.3 targeted high-n s/p/d assembly: explicit FAC n=11-20 model, reduced same-data model and one-factor channel substitutions",
        "date": "2026-12-25", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(), "elapsed_s": time.perf_counter() - started,
        "research_only": True, "production_admission": False,
        "base_model_id": BASE_MODEL_ID, "base_dataset_sha256": entry["dataset_sha256"],
        "fac_inputs": fac_inputs,
        "mapping_reliability": "Deterministic FAC config + 2J + energy-rank mapping; base explicit states matched FAC counts exactly; no nearest-energy remapping; 20d included explicitly and in dedicated CRV13 SPD RR run; theoretical FAC candidate only, not experimental validation.",
        "models": files,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "FAC fast/CE/RR outputs are theoretical research candidates; no experimental validation.",
            "Reduced superlevels use original AKD98 superlevel level metadata with rates aggregated from explicit FAC states; internal explicit transitions within the same superlevel are dropped in reduced models (counts recorded).",
            "CE lower groups in this run are recorded in fac_inputs.ce_lower_groups (planned full set: g/4s/4p/3d/5s/5p/4d/5d/6d/4f/5f; if a fallback subset is recorded, missing lower-state CE channels are an explicit open boundary); CE of explicit f_g lower states is not newly computed in this stage.",
            "DR fine-structure state-resolved branches remain constrained by Arnold total rate; no resolved DR final-state branches claimed.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    s = run_study(args.run_id)
    print(json.dumps({"run_id": s["run_id"], "status": s["status"], "checks": s["checks"], "models": {k: {kk: vv for kk, vv in v.items() if kk != "metadata"} for k, v in s["models"].items()}, "mapping": {k: s["models"][k]["metadata"] for k in ("E15_explicit_n11_15", "E20_explicit_n11_20")}}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
