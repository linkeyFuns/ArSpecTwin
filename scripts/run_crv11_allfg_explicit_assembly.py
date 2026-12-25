# ruff: noqa: E501, E741
"""CR v1.1 next-step: integrate all 12 f_g configurations (5g,6f-9f,6g-9g,6h,7h,7i) explicitly and remove f_g superlevels; recheck reference and two blocked conditions."""

from __future__ import annotations

import argparse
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
from scripts.run_akd71_state_resolved_rr_cr import _interp_loglog
from scripts.run_akd82_high_rydberg_network import _parse_ce, _parse_ci, _parse_tr
from scripts.run_crv1_assembly import _norm_conf
from scripts.run_crv1_convergence import _compare, _solve_condition
from scripts.run_crv11_fg_explicit_assembly import (
    _curve,
    _jstr,
    _map_existing_high,
    _map_low,
    _temp_rows,
)

TRACKED_SUMMARY = ROOT / "docs/CRV11_ALLFG_EXPLICIT_CANDIDATE_SUMMARY.json"
CRV1_ASSEMBLY = ROOT / "docs/CRV1_MODEL_ASSEMBLY_SUMMARY.json"
CRV1_CONVERGENCE = ROOT / "docs/CRV1_CONVERGENCE_SUMMARY.json"
AKD89_SUMMARY = ROOT / "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json"
AKD98_SUMMARY = ROOT / "docs/AKD_98_HIGH_RYDBERG_SUPERLEVEL_SUMMARY.json"
FAC_DIR = ROOT / "outputs/akd01-akd07/runs/crv11_p2_allfg_fac"
NEW_SOURCE_ID = "crv11-fac-allfg-explicit"
NIST_IP_EV = 15.7596119
NEW_CONF = {
    "3p55g1": ("5g", "G5"), "3p56f1": ("6f", "F6"), "3p56g1": ("6g", "G6"), "3p56h1": ("6h", "H6"),
    "3p57f1": ("7f", "F7"), "3p57g1": ("7g", "G7"), "3p57h1": ("7h", "H7"), "3p57i1": ("7i", "I7"),
    "3p58f1": ("8f", "F8"), "3p58g1": ("8g", "G8"), "3p59f1": ("9f", "F9"), "3p59g1": ("9g", "G9"),
}
NEW_CONFIGS = set(NEW_CONF)
T_RR = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)
T_CE = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
PARENT_BY_TWO_J = {3: "ArII:T01", 1: "ArII:T02"}
FG_SUPER_IDS = {"ArI:AKD98_S5_6_f_g", "ArI:AKD98_S7_10_f_g"}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sid_for_new(conf: str, two_j: int, rank: int) -> str:
    return f"ArI:CRV11_{NEW_CONF[conf][1]}_tj{two_j}_r{rank}"


def _map_new(levels: list[dict[str, Any]]) -> dict[int, str]:
    groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for l in levels:
        c = _norm_conf(l["configuration"])
        if c in NEW_CONFIGS:
            groups[(c, int(l["two_j"]))].append(l)
    out = {}
    for (c, tj), items in groups.items():
        items.sort(key=lambda l: float(l["energy_eV"]))
        for rank, l in enumerate(items):
            out[int(l["index"])] = _sid_for_new(c, tj, rank)
    return out


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv11_allfg", run_id)
    wb = DataWorkbench(ROOT)
    s_asm = _load(CRV1_ASSEMBLY)
    s89 = _load(AKD89_SUMMARY)
    s98 = _load(AKD98_SUMMARY)
    crv1_ds = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s_asm["dataset"]["dataset_path"]).read_text(encoding="utf-8"))
    from scripts.run_crv11_fg_explicit_assembly import _prov as prov_reader
    base_prov = prov_reader(ROOT / s_asm["dataset"]["provenance_csv"])
    a_ds = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s89["datasets"]["A_baseline"]["dataset_path"]).read_text(encoding="utf-8"))
    a_levels = [l.model_dump() for l in a_ds.snapshot.levels]
    afg_lev = parse_fac_levels(FAC_DIR / "afg.lev")
    afg_byidx = {int(l["index"]): l for l in afg_lev}
    afgce_lev = parse_fac_levels(FAC_DIR / "afgce.lev")
    afgce_byidx = {int(l["index"]): l for l in afgce_lev}
    new_map = _map_new(afg_lev)
    new_map_ce = _map_new(afgce_lev)
    low_map = _map_low(afg_lev, a_levels)
    low_map_ce = _map_low(afgce_lev, a_levels)
    high_map = _map_existing_high(afg_lev, list(crv1_ds.snapshot.levels))
    fast_to_state = {**low_map, **high_map, **new_map}
    new_state_ids = set(new_map.values())
    if len(new_state_ids) != 144 or len(new_map_ce) != 144:
        raise ValueError(f"expected 144 new explicit f_g states, got {len(new_state_ids)} / ce {len(new_map_ce)}")
    ion_levels = [l for l in afg_lev if _norm_conf(l["configuration"]) == "3p5"]
    shift = NIST_IP_EV - min(float(l["energy_eV"]) for l in ion_levels)
    existing_by_id = {lv.level_id: lv for lv in crv1_ds.snapshot.levels}
    new_levels = []
    new_energy = {}
    new_deg = {}
    for l in afg_lev:
        idx = int(l["index"])
        if idx not in new_map:
            continue
        sid = new_map[idx]
        conf = _norm_conf(l["configuration"])
        label = NEW_CONF[conf][0]
        e_new = float(l["energy_eV"]) + shift
        tj = int(l["two_j"])
        new_energy[sid] = e_new
        new_deg[sid] = tj + 1
        new_levels.append(AtomicLevel(
            level_id=sid, species="ArI", display_name=f"ArI 3p5.{label}1 CRV11 explicit J={_jstr(tj)}", energy_eV=e_new,
            degeneracy=tj + 1, source_id=NEW_SOURCE_ID, configuration=f"3p5.{label}1", term=f"CRV11 FAC {label}", j_value=_jstr(tj),
        ))
    all_energy = {lv.level_id: float(lv.energy_eV) for lv in crv1_ds.snapshot.levels} | new_energy
    tr_rows = _parse_tr(FAC_DIR / "afg.tr.txt")
    new_transitions = []
    seen_tids = set()
    skipped_lower = Counter()
    for row in tr_rows:
        up_idx, lo_idx = int(row["upper_index"]), int(row["lower_index"])
        if up_idx not in new_map:
            continue
        up_sid = new_map[up_idx]
        if lo_idx not in fast_to_state:
            skipped_lower[_norm_conf(afg_byidx[lo_idx]["configuration"])] += 1
            continue
        lo_sid = fast_to_state[lo_idx]
        if lo_sid == up_sid or row["a_s"] <= 0:
            continue
        gap = all_energy[up_sid] - all_energy[lo_sid]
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
    applicability = KineticApplicability(temperature_min_eV=TE_GRID[0], temperature_max_eV=TE_GRID[-1], electron_distribution="Maxwellian", note="CR v1.1 all-fg explicit FAC candidate; 5g/6f-9f/6g-9g/6h/7h/7i from afg fast+CE; research only")
    def add_proc(pid: str, frm: str, to: str, kind: str, values: list[float], group: str, *, mechanism: str | None = None, quantity: str = "maxwellian_rate", unit: str = "m3/s", note: str = "") -> None:
        if not any(v > 0 for v in values):
            return
        if pid in {p.process_id for p in new_procs}:
            return
        new_procs.append(KineticProcess(
            process_id=pid, from_level_id=frm, to_level_id=to, kind=kind, recombination_mechanism=mechanism, quantity=quantity, unit=unit,
            axis="electron_temperature_eV", grid_eV=TE_GRID, values=tuple(float(v) for v in values), source_id=NEW_SOURCE_ID,
            applicability=applicability.model_copy(update={"note": (applicability.note + "; " + note)[:240]}),
        ))
        new_prov.append({"process_id": pid, "source_id": NEW_SOURCE_ID, "source_asset_id": "crv11_fac_allfg_explicit", "process_group": group, "grade": "C", "conversion_method": "FAC fast TR/CI + reduced CEMaxwell all f_g explicit states; printed units x1e-16; log-log interpolation", "quality_state": "research_candidate_crv11_allfg_explicit_pending_review", "included": True, "note": note})
    # CI/TBR
    ci_blocks = _parse_ci(FAC_DIR / "afg.cir")
    ion_by_two_j = {3: "ArII:T01", 1: "ArII:T02"}
    ci_added = tbr_added = 0
    for sid in sorted(new_state_ids):
        fac_idx = next(i for i, s in new_map.items() if s == sid)
        for target_j, target_sid in ion_by_two_j.items():
            blocks = [b for b in ci_blocks if int(b["lower_index"]) == fac_idx and int(b["upper_index"]) in afg_byidx and _norm_conf(afg_byidx[int(b["upper_index"])]["configuration"]) == "3p5" and int(afg_byidx[int(b["upper_index"])]["two_j"]) == target_j]
            if not blocks:
                continue
            ci_vals = _curve(blocks, T_CE)
            if not any(v > 0 for v in ci_vals):
                continue
            add_proc(f"crv11_fac_ion:{sid}->{target_sid}", sid, target_sid, "ionization", ci_vals, "CRV11_allfg_ionization", note=f"FAC CI to {target_sid}")
            ci_added += 1
            target_lv = existing_by_id[target_sid]
            threshold = max(NIST_IP_EV + float(target_lv.energy_eV) - new_energy[sid], 0.0)
            tbr_vals = [float(three_body_from_ionization(k, t, ionization_energy_eV=threshold, neutral_statistical_weight=int(new_deg[sid]), ion_statistical_weight=int(target_lv.degeneracy))) for k, t in zip(ci_vals, TE_GRID, strict=True)]
            add_proc(f"crv11_fac_tbr:{target_sid}->{sid}", target_sid, sid, "recombination", tbr_vals, "CRV11_allfg_TBR", mechanism="three_body", quantity="maxwellian_three_body_rate", unit="m6/s", note=f"TBR paired to explicit CI; threshold={threshold:.6f} eV")
            tbr_added += 1 if any(v > 0 for v in tbr_vals) else 0
    # CE
    ce_path = FAC_DIR / "afg.cer"
    if not ce_path.is_file() or ce_path.stat().st_size == 0:
        raise FileNotFoundError(f"all-fg CE output missing/empty: {ce_path}")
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
            ce_skipped[_norm_conf(afgce_byidx[low_idx]["configuration"])] += 1
            continue
        low_sid = low_map_ce[low_idx]
        e_low = float(existing_by_id[low_sid].energy_eV)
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
        g_low, g_up = int(existing_by_id[low_sid].degeneracy), int(new_deg[up_sid])
        k_deexc = detailed_balance_deexcitation_rate(k_exc, np.asarray(TE_GRID, dtype=np.float64), gap_eV=gap, lower_degeneracy=g_low, upper_degeneracy=g_up)
        add_proc(f"crv11_fac_exc:{low_sid}->{up_sid}", low_sid, up_sid, "excitation", [float(v) for v in k_exc], "CRV11_allfg_CE", note=f"FAC CE low->explicit f_g; gap={gap:.6f} eV")
        add_proc(f"crv11_fac_deexc:{up_sid}->{low_sid}", up_sid, low_sid, "deexcitation", [float(v) for v in k_deexc], "CRV11_allfg_CE", note=f"detailed balance inverse; gap={gap:.6f} eV")
        ce_added += 1
    # RR: all 12 f_g configs -> explicit states; remove f_g superlevels entirely
    tier_work = ROOT / s98["source_rr"]["work_directory"]
    rr_csv = ROOT / s98["source_rr"]["rr_csv"]
    tier_lev = parse_fac_levels(tier_work / "akd57_tier15_high_l.lev")
    tier_byidx = {int(l["index"]): l for l in tier_lev}
    tier_new_map = _map_new(tier_lev)
    if len(tier_new_map) != 144:
        raise ValueError(f"tier15 raw all-fg mapping mismatch: {len(tier_new_map)}")
    native_new: dict[tuple[str, str], np.ndarray] = defaultdict(lambda: np.zeros(len(T_RR)))
    rr_rows = prov_reader(rr_csv)
    for row in rr_rows:
        low_idx, up_idx = int(row["lower_index"]), int(row["upper_index"])
        up = tier_byidx[up_idx]
        parent = PARENT_BY_TWO_J.get(int(up["two_j"]))
        if parent is None or _norm_conf(up["configuration"]) != "3p5":
            continue
        if low_idx not in tier_new_map:
            continue
        rates = np.asarray([float(row[f"rr_rate_T{t:.2f}_m3_s"]) for t in T_RR], dtype=np.float64)
        native_new[(parent, tier_new_map[low_idx])] += rates
    rr_procs_new = []
    for (parent, sid), vals_native in sorted(native_new.items()):
        if not np.any(vals_native > 0):
            continue
        vals_grid = [float(v) for v in _interp_loglog(np.asarray(T_RR, dtype=np.float64), vals_native, np.asarray(TE_GRID, dtype=np.float64))]
        pid = f"crv1_rr:{parent}->{sid}"
        rr_procs_new.append(KineticProcess(
            process_id=pid, from_level_id=parent, to_level_id=sid, kind="recombination", recombination_mechanism="radiative",
            quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV", grid_eV=TE_GRID, values=tuple(vals_grid), source_id="crv1-rr-tier15-full",
            applicability=KineticApplicability(temperature_min_eV=TE_GRID[0], temperature_max_eV=TE_GRID[-1], electron_distribution="Maxwellian", note="CR v1.1 all-fg explicit tier15 RR channel; no f_g superlevel remains; no old RR added"),
        ))
        new_prov.append({"process_id": pid, "source_id": "crv1-rr-tier15-full", "source_asset_id": "akd97_tier15_rr_full_mapping", "process_group": "CRV1_RR_tier15_explicit_allfg", "grade": "C", "conversion_method": "tier15 FAC RR channel mapped to explicit f_g state by config+2J+energy rank; log-log interpolation", "quality_state": "research_candidate_crv1_coherent_rr", "included": True, "note": f"parent={parent}; explicit target={sid}"})
    # Remove f_g superlevels and their transitions/processes from CR v1 base
    keep_levels = [lv for lv in crv1_ds.snapshot.levels if lv.level_id not in FG_SUPER_IDS]
    keep_transitions = [t for t in crv1_ds.snapshot.transitions if t.upper_level_id not in FG_SUPER_IDS and t.lower_level_id not in FG_SUPER_IDS]
    keep_procs = [p for p in crv1_ds.processes if p.from_level_id not in FG_SUPER_IDS and p.to_level_id not in FG_SUPER_IDS]
    procs = keep_procs + new_procs + rr_procs_new
    transitions = keep_transitions + new_transitions
    levels = keep_levels + new_levels
    if len({p.process_id for p in procs}) != len(procs) or len({t.transition_id for t in transitions}) != len(transitions):
        raise ValueError("duplicate IDs after all-fg integration")
    # RR parent sum check at 2 eV vs CR v1
    def _rr_sum2(processes: list[Any], include_prefix: str = "crv1_rr:") -> dict[str, float]:
        out = {"ArII:T01": 0.0, "ArII:T02": 0.0}
        for p in processes:
            if p.process_id.startswith(include_prefix):
                vals = p.values_si()
                out[p.from_level_id] += float(vals[list(TE_GRID).index(2.0)])
        return out
    rr_old = _rr_sum2(list(crv1_ds.processes))
    rr_new = _rr_sum2(procs)
    rr_rr_rel = {parent: abs(rr_new[parent] - rr_old[parent]) / max(rr_old[parent], 1e-300) for parent in rr_old}
    # Build dataset
    src_map = {s.source_id: s for s in crv1_ds.snapshot.sources}
    src_map[NEW_SOURCE_ID] = SourceRecord(source_id=NEW_SOURCE_ID, source_version="crv11-allfg-fast-ce-2026-12-25", access_date=date(2026, 12, 25), source_hash=f"sha256:{sha256_file(FAC_DIR / 'afg.lev')}", license_status=LicenseStatus.UNKNOWN)
    removed_ids = {p.process_id for p in crv1_ds.processes if p.from_level_id in FG_SUPER_IDS or p.to_level_id in FG_SUPER_IDS} | {t.transition_id for t in crv1_ds.snapshot.transitions if t.upper_level_id in FG_SUPER_IDS or t.lower_level_id in FG_SUPER_IDS}
    prov_rows = [r for r in base_prov if r.get("process_id") not in removed_ids]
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
            prov_rows.append({"process_id": tr.transition_id, "source_id": NEW_SOURCE_ID, "source_asset_id": "crv11_fac_allfg_explicit", "process_group": "CRV11_allfg_radiative", "grade": "C", "conversion_method": "FAC fast E1 transition A from afg.tr.txt; vacuum Ritz wavelength from calibrated energies", "quality_state": "research_candidate_crv11_allfg_explicit_pending_review", "included": True, "note": "explicit all-fg transition"})
            have.add(tr.transition_id)
    for p in procs:
        if p.from_level_id not in final_level_ids or p.to_level_id not in final_level_ids or p.source_id not in src_map:
            raise ValueError(f"process invalid: {p.process_id}")
    ds, _val = wb.builder.assemble_atomic_dataset(
        snapshot_id="crv11-306state-allfg-explicit-v1.0.0", sources=tuple(src_map.values()), species=crv1_ds.species,
        levels=tuple(levels), transitions=tuple(transitions), kinetic_processes=tuple(procs),
    )
    ds_path = out_dir / "crv11_allfg_explicit_306state_dataset.json"
    prov_path = out_dir / "crv11_allfg_explicit_306state_provenance.csv"
    write_json(ds_path, ds.model_dump(mode="json"))
    write_csv(prov_path, prov_rows)
    q_res = wb.gate.evaluate_cr_dataset(ds, policy="research_scenario", provenance_rows=prov_rows)
    q_str = wb.gate.evaluate_cr_dataset(ds, policy="strict", provenance_rows=prov_rows)
    # Recheck reference and two blocked conditions old CR v1 vs all-fg candidate
    check_conditions = [
        {"mode": "fixed_ne", "te_eV": 2.0, "ne_m3": 1e17, "total_ar_m3": 1e18, "label": "reference_fixed_Te2_ne1e17"},
        {"mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e18, "total_ar_m3": 1e18, "label": "fixed_Te1.5_ne1e+18"},
        {"mode": "quasineutral", "te_eV": 1.5, "ne_m3": None, "total_ar_m3": 1e18, "label": "quasineutral_Te1.5"},
    ]
    comparisons = []
    for cond in check_conditions:
        old_m = _solve_condition(crv1_ds, cond)
        new_m = _solve_condition(ds, cond)
        cmp = _compare(old_m, new_m)
        comparisons.append({"condition": cond["label"], "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3_new": new_m["ne_m3"], "old_fractions": old_m["fractions"], "new_fractions": new_m["fractions"], "delta_fractions": cmp["fraction_delta"], "visible_rel_change": cmp["visible_NIR_relative_change"], "main_line_max_rel_change": cmp["main_nonweak_line_max_relative_change"], "key_ratio_rel_changes": cmp["key_line_ratio_relative_changes"], "tagged_cascade_k_old_new_rel": cmp["tagged_cascade_effective_rate_relative_change"], "net_high_k_old_new_rel": cmp["net_high_effective_rate_relative_change"], "criteria": cmp["criteria"], "all_criteria_met": cmp["all_criteria_met"], "old_tagged_cascade_k": cmp["tagged_cascade_effective_rate_prev"], "new_tagged_cascade_k": cmp["tagged_cascade_effective_rate_next"], "old_net_high_k": cmp["net_high_effective_rate_prev"], "new_net_high_k": cmp["net_high_effective_rate_next"]})
    checks = {
        "state_count_306_all_fg_explicit": len(ds.snapshot.levels) == 306 and len(new_levels) == 144,
        "fg_superlevels_removed": all(lv.level_id not in final_level_ids for lv in crv1_ds.snapshot.levels if lv.level_id in FG_SUPER_IDS),
        "rr_parent_total_preserved_at_2eV": all(v < 1e-9 for v in rr_rr_rel.values()),
        "new_states_have_radiation_ionization_tbr_collision": all(any(t.upper_level_id == sid for t in new_transitions) and any(p.process_id.startswith(f"crv11_fac_ion:{sid}->") for p in new_procs) and any(p.process_id.startswith("crv11_fac_exc:") and p.to_level_id == sid for p in new_procs) for sid in sorted(new_state_ids)),
        "ce_output_used": ce_added > 0,
        "no_duplicate_ids": len({p.process_id for p in procs}) == len(procs) and len({t.transition_id for t in transitions}) == len(transitions),
        "research_accepted_strict_rejected": q_res.accepted and not q_str.accepted,
        "old_rr_dr_not_restored": not any(p.process_id.startswith(("fac82_rr:", "akd98_rr:")) for p in ds.processes) and not any(p.process_id in ("dr:ArII:T01->ArI:T02", "dr:ArII:T02->ArI:T04") for p in ds.processes),
    }
    summary = {
        "milestone": "CR v1.1 next-step: all-fg (5g,6f-9f,6g-9g,6h,7h,7i) explicit FAC states difference-whitelist candidate; f_g superlevels removed; failed-condition recheck",
        "date": "2026-12-25", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(), "elapsed_s": time.perf_counter() - started,
        "research_only": True, "production_admission": False,
        "dataset": {"dataset_path": ds_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(ds_path), "provenance_csv": prov_path.relative_to(ROOT).as_posix(), "level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions), "process_count": len(ds.processes), "species_counts": dict(Counter(l.species for l in ds.snapshot.levels)), "quality_research_state": q_res.state, "quality_research_accepted": q_res.accepted, "quality_strict_state": q_str.state, "quality_strict_accepted": q_str.accepted},
        "fac_inputs": {"fac_dir": FAC_DIR.relative_to(ROOT).as_posix(), "afg_lev_sha256": sha256_file(FAC_DIR / "afg.lev"), "afg_tr_sha256": sha256_file(FAC_DIR / "afg.tr.txt"), "afg_cir_sha256": sha256_file(FAC_DIR / "afg.cir"), "afg_cer_sha256": sha256_file(FAC_DIR / "afg.cer"), "energy_shift_eV": shift},
        "mapping": {"new_states": len(new_state_ids), "new_transitions": len(new_transitions), "new_ci_processes": ci_added, "new_tbr_processes": tbr_added, "new_ce_pairs": ce_added, "rr_new_processes": len(rr_procs_new), "rr_parent_total_rel_change_at_2eV": rr_rr_rel, "skipped_lower_configs": dict(skipped_lower), "ce_skipped": dict(ce_skipped)},
        "old_vs_new_conditions": comparisons,
        "old_vs_new_all_criteria_met": all(c["all_criteria_met"] for c in comparisons),
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"scope": "all_fg_explicit_306", "run_id": summary["run_id"], "output_root": summary["output_root"], "status": summary["status"], "checks": summary["checks"], "dataset": summary["dataset"], "mapping": summary["mapping"], "comparisons": summary["old_vs_new_conditions"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
