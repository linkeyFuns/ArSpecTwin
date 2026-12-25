# ruff: noqa: E501, E741
"""CR v1.1 next-step candidate: integrate explicit 6f/7f/6g/7g FAC states with whitelisted diff, split tier15 RR share and re-check failed conditions."""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticProcess,
)
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import (
    AtomicLevel,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.ar_cr_rate_conversion import detailed_balance_deexcitation_rate
from scripts.run_akd19_23_cr_full_research import TE_GRID
from scripts.run_akd61_ar1_4s4p_ionization import _map_levels, _target_ar1_levels
from scripts.run_akd71_state_resolved_rr_cr import _interp_loglog
from scripts.run_akd82_high_rydberg_network import _parse_ce, _parse_ci, _parse_tr
from scripts.run_crv1_convergence import _compare, _solve_condition

TRACKED_SUMMARY = ROOT / "docs/CRV11_FG_EXPLICIT_CANDIDATE_SUMMARY.json"
CRV1_ASSEMBLY = ROOT / "docs/CRV1_MODEL_ASSEMBLY_SUMMARY.json"
CRV1_CONVERGENCE = ROOT / "docs/CRV1_CONVERGENCE_SUMMARY.json"
AKD89_SUMMARY = ROOT / "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json"
AKD96_SUMMARY = ROOT / "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json"
AKD98_SUMMARY = ROOT / "docs/AKD_98_HIGH_RYDBERG_SUPERLEVEL_SUMMARY.json"
FAC_DIR = ROOT / "outputs/akd01-akd07/runs/crv11_p2_fg_fac"
NEW_SOURCE_ID = "crv11-fac-fg-explicit"
NIST_IP_EV = 15.7596119
NEW_CONF = {"3p56f1": ("6f", "F6"), "3p57f1": ("7f", "F7"), "3p56g1": ("6g", "G6"), "3p57g1": ("7g", "G7")}
NEW_CONFIGS = set(NEW_CONF)
T_RR = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)
T_CE = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
PARENT_BY_TWO_J = {3: "ArII:T01", 1: "ArII:T02"}
BANDS = ((5, 6), (7, 10), (11, 15), (16, 20))


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _prov(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _jstr(two_j: int) -> str:
    return str(two_j // 2) if two_j % 2 == 0 else f"{two_j}/2"


def _sid_for_new(conf: str, two_j: int, rank: int) -> str:
    label = NEW_CONF[conf][1]
    return f"ArI:CRV11_{label}_tj{two_j}_r{rank}"


def _map_new(levels: list[dict[str, Any]]) -> dict[int, str]:
    groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for l in levels:
        c = _norm(l["configuration"])
        if c in NEW_CONFIGS:
            groups[(c, int(l["two_j"]))].append(l)
    out = {}
    for (c, tj), items in groups.items():
        items.sort(key=lambda l: float(l["energy_eV"]))
        for rank, l in enumerate(items):
            out[int(l["index"])] = _sid_for_new(c, tj, rank)
    return out


def _map_low(levels: list[dict[str, Any]], a_levels: list[dict[str, Any]]) -> dict[int, str]:
    states = []
    for l in a_levels:
        if l["species"] != "ArI":
            continue
        try:
            jv = float(l.get("j_value"))
        except (TypeError, ValueError):
            jv = None
        states.append({"target_state_id": l["level_id"], "nist_conf": str(l.get("configuration", "")), "nist_j": jv, "energy_eV": float(l["energy_eV"]), "species": "ArI"})
    low, _ = _map_levels(levels, _target_ar1_levels(states))
    out = {int(k): v for k, v in low.items()}
    ground = [l for l in levels if _norm(l["configuration"]) == "3p6"]
    if len(ground) != 1:
        raise ValueError("expected unique 3p6 ground")
    out[int(ground[0]["index"])] = "ArI:T01"
    return out


def _map_existing_high(levels: list[dict[str, Any]], crv1_levels: list[Any]) -> dict[int, str]:
    high = [l for l in crv1_levels if l.level_id.startswith("ArI:AKD82_F")]
    hi_groups: dict[tuple[str, int], list[Any]] = defaultdict(list)
    for l in high:
        hi_groups[(_norm(l.configuration), int(l.degeneracy) - 1)].append(l)
    for k in hi_groups:
        hi_groups[k].sort(key=lambda l: float(l.energy_eV))
    raw_groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for l in levels:
        c = _norm(l["configuration"])
        if c in {k[0] for k in hi_groups}:
            raw_groups[(c, int(l["two_j"]))].append(l)
    out = {}
    for (c, tj), items in raw_groups.items():
        items.sort(key=lambda l: float(l["energy_eV"]))
        targets = hi_groups.get((c, tj), [])
        if len(items) != len(targets):
            raise ValueError(f"existing high mapping count mismatch {c} J2={tj}: {len(items)} vs {len(targets)}")
        for rank, l in enumerate(items):
            out[int(l["index"])] = targets[rank].level_id
    return out


def _band_l(conf: str) -> str | None:
    if not conf.startswith("3p5") or not conf.endswith("1"):
        return None
    rest = conf[3:-1]
    if len(rest) < 2 or not rest[:-1].isdigit() or rest[-1] not in "spdfghik":
        return None
    n = int(rest[:-1])
    cls = rest[-1] if rest[-1] in "spd" else "f_g"
    band = next((b for b in BANDS if b[0] <= n <= b[1]), None)
    return None if band is None else f"ArI:AKD98_S{band[0]}_{band[1]}_{cls}"


def _temp_rows(block: dict[str, Any], column: int = 2, factor: float = 1e-16) -> dict[float, float]:
    out = {}
    for row in block["rows"]:
        if len(row) > column:
            out[float(row[0])] = float(row[column]) * factor
    return out


def _curve(rows: list[dict[str, Any]], temps: tuple[float, ...], column: int = 2, factor: float = 1e-16) -> list[float]:
    merged = defaultdict(float)
    for block in rows:
        for t, v in _temp_rows(block, column, factor).items():
            merged[t] += v
    vals = np.asarray([max(merged.get(t, 0.0), 0.0) for t in temps], dtype=np.float64)
    if not np.any(vals > 0):
        return [0.0] * len(TE_GRID)
    return [float(v) for v in _interp_loglog(np.asarray(temps, dtype=np.float64), vals, np.asarray(TE_GRID, dtype=np.float64))]


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("crv11_fg", run_id)
    wb = DataWorkbench(ROOT)
    s_asm = _load(CRV1_ASSEMBLY)
    s_conv = _load(CRV1_CONVERGENCE)
    s89 = _load(AKD89_SUMMARY)
    s98 = _load(AKD98_SUMMARY)
    crv1_ds = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s_asm["dataset"]["dataset_path"]).read_text(encoding="utf-8"))
    base_prov = _prov(ROOT / s_asm["dataset"]["provenance_csv"])
    a_ds = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s89["datasets"]["A_baseline"]["dataset_path"]).read_text(encoding="utf-8"))
    a_levels = [l.model_dump() for l in a_ds.snapshot.levels]
    fg_lev = parse_fac_levels(FAC_DIR / "fg.lev")
    fg_byidx = {int(l["index"]): l for l in fg_lev}
    ce_lev = parse_fac_levels(FAC_DIR / "fgce.lev")
    ce_byidx = {int(l["index"]): l for l in ce_lev}
    new_map = _map_new(fg_lev)
    new_map_ce = _map_new(ce_lev)
    low_map = _map_low(fg_lev, a_levels)
    low_map_ce = _map_low(ce_lev, a_levels)
    high_map = _map_existing_high(fg_lev, list(crv1_ds.snapshot.levels))
    fast_to_state = {**low_map, **high_map, **new_map}
    ion_levels = [l for l in fg_lev if _norm(l["configuration"]) == "3p5"]
    if not ion_levels:
        raise ValueError("FAC fg.lev missing ArII 3p5 target levels")
    shift = NIST_IP_EV - min(float(l["energy_eV"]) for l in ion_levels)
    new_state_ids = set(new_map.values())
    if len(new_state_ids) != 48:
        raise ValueError(f"expected 48 new explicit f_g states, got {len(new_state_ids)}")
    # New levels
    existing_ids = {lv.level_id: lv for lv in crv1_ds.snapshot.levels}
    new_levels = []
    new_energy = {}
    new_deg = {}
    for l in fg_lev:
        idx = int(l["index"])
        if idx not in new_map:
            continue
        sid = new_map[idx]
        conf = _norm(l["configuration"])
        label = NEW_CONF[conf][0]
        e_new = float(l["energy_eV"]) + shift
        tj = int(l["two_j"])
        new_energy[sid] = e_new
        new_deg[sid] = tj + 1
        new_levels.append(AtomicLevel(
            level_id=sid, species="ArI", display_name=f"ArI 3p5.{label}1 CRV11 explicit J={_jstr(tj)}", energy_eV=e_new,
            degeneracy=tj + 1, source_id=NEW_SOURCE_ID, configuration=f"3p5.{label}1", term=f"CRV11 FAC {label}", j_value=_jstr(tj),
        ))
    # New transitions from fast TR table
    tr_rows = _parse_tr(FAC_DIR / "fg.tr.txt")
    new_transitions = []
    seen_tids = set()
    skipped_lower_configs = Counter()
    all_level_energy = {lv.level_id: float(lv.energy_eV) for lv in crv1_ds.snapshot.levels} | new_energy
    for row in tr_rows:
        up_idx, lo_idx = int(row["upper_index"]), int(row["lower_index"])
        if up_idx not in new_map:
            continue
        up_sid = new_map[up_idx]
        if lo_idx in fast_to_state:
            lo_sid = fast_to_state[lo_idx]
        else:
            skipped_lower_configs[_norm(fg_byidx[lo_idx]["configuration"])] += 1
            continue
        if lo_sid == up_sid or row["a_s"] <= 0:
            continue
        gap = all_level_energy[up_sid] - all_level_energy[lo_sid]
        if gap <= 0:
            continue
        tid = f"crv11_fac_rad:{up_sid}->{lo_sid}"
        if tid in seen_tids:
            continue
        seen_tids.add(tid)
        new_transitions.append(Transition(
            transition_id=tid, upper_level_id=up_sid, lower_level_id=lo_sid, wavelength_nm=1239.841984 / gap,
            wavelength_medium=WavelengthMedium.VACUUM, wavelength_kind=WavelengthKind.RITZ, einstein_a_s=float(row["a_s"]), source_id=NEW_SOURCE_ID,
        ))
    new_procs: list[KineticProcess] = []
    new_prov: list[dict[str, Any]] = []
    applicability = KineticApplicability(temperature_min_eV=TE_GRID[0], temperature_max_eV=TE_GRID[-1], electron_distribution="Maxwellian", note="CR v1.1 explicit f_g FAC candidate from 6f/7f/6g/7g fast+CE calculation; research only")
    def add_proc(pid: str, frm: str, to: str, kind: str, values: list[float], group: str, *, mechanism: str | None = None, quantity: str = "maxwellian_rate", unit: str = "m3/s", note: str = "") -> None:
        if not any(v > 0 for v in values):
            return
        new_procs.append(KineticProcess(
            process_id=pid, from_level_id=frm, to_level_id=to, kind=kind, recombination_mechanism=mechanism, quantity=quantity, unit=unit,
            axis="electron_temperature_eV", grid_eV=TE_GRID, values=tuple(float(v) for v in values), source_id=NEW_SOURCE_ID,
            applicability=applicability.model_copy(update={"note": (applicability.note + "; " + note)[:240]}),
        ))
        new_prov.append({"process_id": pid, "source_id": NEW_SOURCE_ID, "source_asset_id": "crv11_fac_fg_explicit", "process_group": group, "grade": "C", "conversion_method": "FAC fast TR/CI + reduced CEMaxwell 6f/7f/6g/7g explicit states; printed units converted x1e-16 rates; log-log interpolation to TE_GRID", "quality_state": "research_candidate_crv11_explicit_fg_pending_review", "included": True, "note": note})
    # CI + TBR for new states
    ci_blocks = _parse_ci(FAC_DIR / "fg.cir")
    ion_by_two_j = {3: "ArII:T01", 1: "ArII:T02"}
    ci_added = tbr_added = 0
    for sid in sorted(new_state_ids):
        fac_idx = next(i for i, s in new_map.items() if s == sid)
        for target_j, target_sid in ion_by_two_j.items():
            blocks = [b for b in ci_blocks if int(b["lower_index"]) == fac_idx and int(byidx_up := int(b["upper_index"])) in fg_byidx and _norm(fg_byidx[byidx_up]["configuration"]) == "3p5" and int(fg_byidx[byidx_up]["two_j"]) == target_j]
            if not blocks:
                continue
            ci_vals = _curve(blocks, T_CE)
            add_proc(f"crv11_fac_ion:{sid}->{target_sid}", sid, target_sid, "ionization", ci_vals, "CRV11_explicit_fg_ionization", note=f"FAC CI to {target_sid}")
            ci_added += 1
            target_lv = existing_ids[target_sid]
            threshold = max(NIST_IP_EV + float(target_lv.energy_eV) - new_energy[sid], 0.0)
            tbr_vals = [float(three_body_from_ionization(k, t, ionization_energy_eV=threshold, neutral_statistical_weight=int(new_deg[sid]), ion_statistical_weight=int(target_lv.degeneracy))) for k, t in zip(ci_vals, TE_GRID, strict=True)]
            add_proc(f"crv11_fac_tbr:{target_sid}->{sid}", target_sid, sid, "recombination", tbr_vals, "CRV11_explicit_fg_TBR", mechanism="three_body", quantity="maxwellian_three_body_rate", unit="m6/s", note=f"TBR paired to explicit CI; threshold={threshold:.6f} eV")
            tbr_added += 1 if any(v > 0 for v in tbr_vals) else 0
    # CE excitation/deexcitation
    ce_path = FAC_DIR / "fg.cer"
    if not ce_path.is_file() or ce_path.stat().st_size == 0:
        raise FileNotFoundError(f"CE output missing/empty: {ce_path}")
    ce_blocks = _parse_ce(ce_path)
    ce_added = 0
    ce_skipped = Counter()
    for block in ce_blocks:
        low_idx, up_idx = int(block["lower_index"]), int(block["upper_index"])
        if up_idx not in new_map_ce:
            ce_skipped["upper_not_new"] += 1
            continue
        up_sid = new_map_ce[up_idx]
        if low_idx not in low_map_ce:
            ce_skipped[_norm(ce_byidx[low_idx]["configuration"])] += 1
            continue
        low_sid = low_map_ce[low_idx]
        if low_sid == up_sid:
            continue
        e_low = float(existing_ids[low_sid].energy_eV)
        e_up = new_energy[up_sid]
        if e_up <= e_low:
            ce_skipped["energy_order"] += 1
            continue
        gap = e_up - e_low
        vals_map = _temp_rows(block)
        k_printed = np.asarray([max(vals_map.get(t, 0.0), 0.0) for t in T_CE], dtype=np.float64)
        if not np.any(k_printed > 0):
            ce_skipped["zero_rate"] += 1
            continue
        k_exc = np.asarray(_interp_loglog(np.asarray(T_CE, dtype=np.float64), k_printed, np.asarray(TE_GRID, dtype=np.float64)), dtype=np.float64)
        if not np.any(k_exc > 0):
            ce_skipped["zero_interp"] += 1
            continue
        g_low, g_up = int(existing_ids[low_sid].degeneracy), int(new_deg[up_sid])
        k_deexc = detailed_balance_deexcitation_rate(k_exc, np.asarray(TE_GRID, dtype=np.float64), gap_eV=gap, lower_degeneracy=g_low, upper_degeneracy=g_up)
        add_proc(f"crv11_fac_exc:{low_sid}->{up_sid}", low_sid, up_sid, "excitation", [float(v) for v in k_exc], "CRV11_explicit_fg_CE", note=f"FAC CE low->explicit f_g; gap={gap:.6f} eV")
        add_proc(f"crv11_fac_deexc:{up_sid}->{low_sid}", up_sid, low_sid, "deexcitation", [float(v) for v in k_deexc], "CRV11_explicit_fg_CE", note=f"detailed balance inverse of CRV11 explicit f_g CE; gap={gap:.6f} eV")
        ce_added += 1
    # RR split: reassign tier15 raw 6f/7f/6g/7g channels to new states and subtract from f_g superlevels.
    tier_work = ROOT / s98["source_rr"]["work_directory"]
    rr_csv = ROOT / s98["source_rr"]["rr_csv"]
    tier_lev = parse_fac_levels(tier_work / "akd57_tier15_high_l.lev")
    tier_byidx = {int(l["index"]): l for l in tier_lev}
    tier_new_map = _map_new(tier_lev)
    if len(set(tier_new_map.values())) != 48:
        raise ValueError("tier15 raw new f_g mapping count mismatch")
    rr_rows = _prov(rr_csv)
    native_totals = {p: np.zeros(len(T_RR)) for p in ("ArII:T01", "ArII:T02")}
    native_new: dict[tuple[str, str], np.ndarray] = defaultdict(lambda: np.zeros(len(T_RR)))
    native_super_g: dict[tuple[str, str], np.ndarray] = defaultdict(lambda: np.zeros(len(T_RR)))
    fg_super_ids = {"ArI:AKD98_S5_6_f_g", "ArI:AKD98_S7_10_f_g"}
    for row in rr_rows:
        low_idx, up_idx = int(row["lower_index"]), int(row["upper_index"])
        up = tier_byidx[up_idx]
        parent = PARENT_BY_TWO_J.get(int(up["two_j"]))
        if parent is None or _norm(up["configuration"]) != "3p5":
            continue
        rates = np.asarray([float(row[f"rr_rate_T{t:.2f}_m3_s"]) for t in T_RR], dtype=np.float64)
        native_totals[parent] += rates
        if low_idx in tier_new_map:
            native_new[(parent, tier_new_map[low_idx])] += rates
        else:
            conf = _norm(tier_byidx[low_idx]["configuration"])
            explicit_or_low = {"3p6", "3p54s1", "3p54p1", "3p53d1", "3p54d1", "3p55d1", "3p56d1", "3p54f1", "3p55f1", "3p55s1", "3p55p1"}
            sid = None if conf in explicit_or_low else _band_l(conf)
            if sid in fg_super_ids:
                native_super_g[(parent, sid)] += rates
    # statistical remaining fraction per f_g superlevel from tier15 raw levels
    super_total_deg = defaultdict(int)
    super_rem_deg = defaultdict(int)
    for l in tier_lev:
        conf = _norm(l["configuration"])
        sid = _band_l(conf)
        if sid in fg_super_ids:
            w = int(l["two_j"]) + 1
            super_total_deg[sid] += w
            if int(l["index"]) not in tier_new_map:
                super_rem_deg[sid] += w
    super_frac = {sid: super_rem_deg[sid] / max(super_total_deg[sid], 1) for sid in fg_super_ids}
    # modify existing processes: replace superlevel RR values, scale calibrated superlevel non-RR rates/transitions
    procs = []
    rr_counts = Counter()
    for p in crv1_ds.processes:
        updated = p
        if p.process_id.startswith("crv1_rr:") and p.to_level_id in fg_super_ids:
            sid = p.to_level_id
            vals_native = native_super_g.get((p.from_level_id, sid), np.zeros(len(T_RR)))
            vals_grid = [float(v) for v in _interp_loglog(np.asarray(T_RR, dtype=np.float64), vals_native, np.asarray(TE_GRID, dtype=np.float64))]
            updated = p.model_copy(update={"values": tuple(vals_grid), "applicability": p.applicability.model_copy(update={"note": "CR v1.1 explicit f_g split: remaining f_g superlevel tier15 RR channels (6f/7f/6g/7g removed to explicit states); no old RR added"})})
            rr_counts["super_rr_updated"] += 1
        elif p.source_id == "akd98-superlevel-calibrated" and (p.from_level_id in fg_super_ids or p.to_level_id in fg_super_ids):
            sid = p.from_level_id if p.from_level_id in fg_super_ids else p.to_level_id
            factor = super_frac[sid]
            vals = tuple(float(v) * factor for v in p.values_si())
            updated = p.model_copy(update={"values": vals})
            rr_counts["super_calibrated_scaled"] += 1
        elif p.kind == "recombination" and p.recombination_mechanism == "radiative" and p.from_level_id in ("ArII:T01", "ArII:T02") and p.source_id == "crv1-rr-tier15-full" and p.to_level_id in fg_super_ids:
            sid = p.to_level_id
            vals_native = native_super_g.get((p.from_level_id, sid), np.zeros(len(T_RR)))
            vals_grid = _interp_loglog(np.asarray(T_RR, dtype=np.float64), vals_native, np.asarray(TE_GRID, dtype=np.float64))
            updated = p.model_copy(update={"values": tuple(float(v) for v in vals_grid)})
        procs.append(updated)
    # scale superlevel radiative transitions
    transitions = []
    for tr in crv1_ds.snapshot.transitions:
        if tr.source_id == "akd98-superlevel-calibrated" and tr.upper_level_id in fg_super_ids:
            factor = super_frac[tr.upper_level_id]
            transitions.append(tr.model_copy(update={"einstein_a_s": float(tr.einstein_a_s) * factor}))
        else:
            transitions.append(tr)
    # add new explicit RR processes
    for (parent, sid), vals_native in sorted(native_new.items()):
        if not np.any(vals_native > 0):
            continue
        vals_grid = [float(v) for v in _interp_loglog(np.asarray(T_RR, dtype=np.float64), vals_native, np.asarray(TE_GRID, dtype=np.float64))]
        pid = f"crv1_rr:{parent}->{sid}"
        new_procs.append(KineticProcess(
            process_id=pid, from_level_id=parent, to_level_id=sid, kind="recombination", recombination_mechanism="radiative",
            quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV", grid_eV=TE_GRID, values=tuple(vals_grid), source_id="crv1-rr-tier15-full",
            applicability=KineticApplicability(temperature_min_eV=TE_GRID[0], temperature_max_eV=TE_GRID[-1], electron_distribution="Maxwellian", note="CR v1.1 explicit f_g state RR channel split from tier15 raw config 6f/7f/6g/7g; no old RR added"),
        ))
        new_prov.append({"process_id": pid, "source_id": "crv1-rr-tier15-full", "source_asset_id": "akd97_tier15_rr_full_mapping", "process_group": "CRV1_RR_tier15_explicit_fg", "grade": "C", "conversion_method": "tier15 FAC RR channel mapped to explicit 6f/7f/6g/7g state by config+2J+energy rank; log-log interpolation", "quality_state": "research_candidate_crv1_coherent_rr", "included": True, "note": f"split share from {sid}; parent={parent}"})
        rr_counts["explicit_new_rr"] += 1
    procs = procs + new_procs
    transitions = transitions + new_transitions
    # Validate RR parent totals at native grid and at TE_GRID 2 eV vs CR v1
    rr_parent_at2_old = defaultdict(float)
    for p in crv1_ds.processes:
        if p.process_id.startswith("crv1_rr:"):
            vals = p.values_si()
            for i, t in enumerate(TE_GRID):
                if abs(t - 2.0) < 1e-9:
                    rr_parent_at2_old[p.from_level_id] += float(vals[i])
    rr_parent_at2_new = defaultdict(float)
    for p in procs:
        if p.process_id.startswith("crv1_rr:"):
            vals = p.values_si()
            for i, t in enumerate(TE_GRID):
                if abs(t - 2.0) < 1e-9:
                    rr_parent_at2_new[p.from_level_id] += float(vals[i])
    rr_total_rel = {parent: abs(rr_parent_at2_new[parent] - rr_parent_at2_old[parent]) / max(rr_parent_at2_old[parent], 1e-300) for parent in rr_parent_at2_old}
    if len({p.process_id for p in procs}) != len(procs) or len({t.transition_id for t in transitions}) != len(transitions):
        raise ValueError("duplicate process or transition IDs after CR v1.1 explicit f_g integration")
    # Build sources/levels/provenance
    src_map = {s.source_id: s for s in crv1_ds.snapshot.sources}
    src_map[NEW_SOURCE_ID] = SourceRecord(source_id=NEW_SOURCE_ID, source_version="crv11-fg-fast-ce-2026-12-25", access_date=date(2026, 12, 25), source_hash=f"sha256:{sha256_file(FAC_DIR / 'fg.lev')}", license_status=LicenseStatus.UNKNOWN)
    levels = list(crv1_ds.snapshot.levels) + new_levels
    prov_rows = list(base_prov)
    have = {r.get("process_id") for r in prov_rows}
    for r in new_prov:
        if r["process_id"] in have:
            raise ValueError(f"duplicate provenance id {r['process_id']}")
        prov_rows.append(r)
        have.add(r["process_id"])
    final_level_ids = {lv.level_id for lv in levels}
    for tr in transitions:
        if tr.upper_level_id not in final_level_ids or tr.lower_level_id not in final_level_ids:
            raise ValueError(f"transition endpoint missing: {tr.transition_id}")
        if tr.transition_id not in have:
            prov_rows.append({"process_id": tr.transition_id, "source_id": NEW_SOURCE_ID, "source_asset_id": "crv11_fac_fg_explicit", "process_group": "CRV11_explicit_fg_radiative", "grade": "C", "conversion_method": "FAC fast E1 transition A from fg.tr.txt; vacuum Ritz wavelength from calibrated energies", "quality_state": "research_candidate_crv11_explicit_fg_pending_review", "included": True, "note": "explicit 6f/7f/6g/7g transition"})
            have.add(tr.transition_id)
    for p in procs:
        if p.from_level_id not in final_level_ids or p.to_level_id not in final_level_ids:
            raise ValueError(f"process endpoint missing: {p.process_id}")
        if p.source_id not in src_map:
            raise ValueError(f"source missing: {p.source_id}")
    ds, _val = wb.builder.assemble_atomic_dataset(
        snapshot_id="crv11-212state-fg-explicit-v1.0.0", sources=tuple(src_map.values()), species=crv1_ds.species,
        levels=tuple(levels), transitions=tuple(transitions), kinetic_processes=tuple(procs),
    )
    ds_path = output_dir / "crv11_fg_explicit_212state_dataset.json"
    prov_path = output_dir / "crv11_fg_explicit_212state_provenance.csv"
    write_json(ds_path, ds.model_dump(mode="json"))
    write_csv(prov_path, prov_rows)
    q_res = wb.gate.evaluate_cr_dataset(ds, policy="research_scenario", provenance_rows=prov_rows)
    q_str = wb.gate.evaluate_cr_dataset(ds, policy="strict", provenance_rows=prov_rows)
    # Re-check reference and two previously failed conditions against CR v1
    check_conditions = [
        {"mode": "fixed_ne", "te_eV": 2.0, "ne_m3": 1e17, "total_ar_m3": 1e18, "label": "reference_fixed_Te2_ne1e17"},
        {"mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e18, "total_ar_m3": 1e18, "label": "fixed_Te1.5_ne1e+18"},
        {"mode": "quasineutral", "te_eV": 1.5, "ne_m3": None, "total_ar_m3": 1e18, "label": "quasineutral_Te1.5"},
    ]
    comparisons = []
    conv_full = _load(Path(s_conv["output_root"]) / "crv1_convergence_metrics_full.json")
    for cond in check_conditions:
        old_m = _solve_condition(crv1_ds, cond)
        new_m = _solve_condition(ds, cond)
        cmp = _compare(old_m, new_m)
        label_for_conv = "fixed_Te2_ne1e+17" if cond["label"].startswith("reference") else cond["label"]
        ci_conv = next(i for i, r in enumerate(s_conv["convergence_rows"]) if r["condition"] == label_for_conv)
        m0_m = conv_full["results"]["M0_reduced"][ci_conv]
        cmp_m0 = _compare(m0_m, new_m)
        comparisons.append({"condition": cond["label"], "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3_new": new_m["ne_m3"], "old_fractions": old_m["fractions"], "new_fractions": new_m["fractions"], "delta_fractions": cmp["fraction_delta"], "visible_rel_change": cmp["visible_NIR_relative_change"], "main_line_max_rel_change": cmp["main_nonweak_line_max_relative_change"], "key_ratio_rel_changes": cmp["key_line_ratio_relative_changes"], "tagged_cascade_k_old_new_rel": cmp["tagged_cascade_effective_rate_relative_change"], "net_high_k_old_new_rel": cmp["net_high_effective_rate_relative_change"], "criteria": cmp["criteria"], "all_criteria_met": cmp["all_criteria_met"], "old_tagged_cascade_k": cmp["tagged_cascade_effective_rate_prev"], "new_tagged_cascade_k": cmp["tagged_cascade_effective_rate_next"], "old_net_high_k": cmp["net_high_effective_rate_prev"], "new_net_high_k": cmp["net_high_effective_rate_next"], "m0_vs_new": {"fraction_delta": cmp_m0["fraction_delta"], "charge_fraction_max_change_pp": cmp_m0["charge_fraction_max_change_pp"], "visible_NIR_relative_change": cmp_m0["visible_NIR_relative_change"], "main_nonweak_line_max_relative_change": cmp_m0["main_nonweak_line_max_relative_change"], "tagged_cascade_effective_rate_relative_change": cmp_m0["tagged_cascade_effective_rate_relative_change"], "net_high_effective_rate_relative_change": cmp_m0["net_high_effective_rate_relative_change"], "criteria": cmp_m0["criteria"], "all_criteria_met": cmp_m0["all_criteria_met"]}})
    checks = {
        "state_count_212_48_explicit_fg_added": len(ds.snapshot.levels) == 212 and len(new_levels) == 48,
        "fg_superlevels_retained_as_remaining_and_scaled": all(super_frac[s] > 0 for s in fg_super_ids) and all(any(p.process_id == f"crv1_rr:{parent}->{s}" for p in ds.processes) for s in fg_super_ids for parent in ("ArII:T01", "ArII:T02")),
        "rr_parent_total_preserved_at_2eV": all(v < 1e-9 for v in rr_total_rel.values()),
        "new_states_have_radiative_ionization_tbr_collision": all(any(t.upper_level_id == sid for t in new_transitions) and any(p.process_id.startswith(f"crv11_fac_ion:{sid}->") for p in new_procs) and any(p.process_id.startswith("crv11_fac_exc:") and p.to_level_id == sid for p in new_procs) for sid in sorted(new_state_ids)),
        "ce_output_used": ce_added > 0,
        "no_duplicate_ids_or_endpoints": len({p.process_id for p in procs}) == len(procs) and len({t.transition_id for t in transitions}) == len(transitions),
        "research_accepted_strict_rejected": q_res.accepted and not q_str.accepted,
        "old_rr_dr_not_restored": not any(p.process_id.startswith(("fac82_rr:", "akd98_rr:")) for p in ds.processes) and not any(p.process_id in ("dr:ArII:T01->ArI:T02", "dr:ArII:T02->ArI:T04") for p in ds.processes),
    }
    summary = {
        "milestone": "CR v1.1 next-step: explicit 6f/7f/6g/7g FAC states difference-whitelist candidate with RR split and failed-condition recheck",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "dataset": {"dataset_path": ds_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(ds_path), "provenance_csv": prov_path.relative_to(ROOT).as_posix(), "level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions), "process_count": len(ds.processes), "species_counts": dict(Counter(l.species for l in ds.snapshot.levels)), "quality_research_state": q_res.state, "quality_research_accepted": q_res.accepted, "quality_strict_state": q_str.state, "quality_strict_accepted": q_str.accepted},
        "fac_inputs": {"fac_dir": FAC_DIR.relative_to(ROOT).as_posix(), "fg_lev_sha256": sha256_file(FAC_DIR / "fg.lev"), "fg_tr_sha256": sha256_file(FAC_DIR / "fg.tr.txt"), "fg_cir_sha256": sha256_file(FAC_DIR / "fg.cir"), "fg_cer_sha256": sha256_file(FAC_DIR / "fg.cer"), "energy_shift_eV": shift},
        "mapping": {"new_states": len(new_state_ids), "new_transitions": len(new_transitions), "new_ci_processes": ci_added, "new_tbr_processes": tbr_added, "new_ce_pairs": ce_added, "skipped_lower_configs": dict(skipped_lower_configs), "ce_skipped": dict(ce_skipped), "superlevel_remaining_fraction": super_frac, "rr_counts": dict(rr_counts), "rr_parent_total_rel_change_at_2eV": rr_total_rel},
        "old_vs_new_conditions": comparisons,
        "old_vs_new_all_criteria_met": all(c["all_criteria_met"] for c in comparisons),
        "m0_vs_new_all_criteria_met": all(c["m0_vs_new"]["all_criteria_met"] for c in comparisons),
        "m0_vs_new_note": "Comparison against the reduced M0 state set tests whether the original f_g truncation blocker is removed; the full-model replacement (CR v1 -> explicit candidate) can pass while M0 -> candidate still exceeds budget because f_g states themselves are physically required.",
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"run_id": summary["run_id"], "output_root": summary["output_root"], "status": summary["status"], "checks": summary["checks"], "dataset": summary["dataset"], "mapping": summary["mapping"], "comparisons": summary["old_vs_new_conditions"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
