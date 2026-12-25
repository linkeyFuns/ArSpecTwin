# ruff: noqa: E501, E741
"""CR v1 phase 1: assemble the fixed 164-state research dataset with one coherent tier15 RR set, whitelisted AKD87/88/dense/Arnold inputs and AKD99 ambiguity audit."""

from __future__ import annotations

import argparse
import csv
import glob
import json
import math
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import linear_sum_assignment

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticProcess,
)
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from arspectwin.schemas import LicenseStatus, SourceRecord
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import TE_GRID
from scripts.run_akd61_ar1_4s4p_ionization import _map_levels, _target_ar1_levels
from scripts.run_akd71_state_resolved_rr_cr import _interp_loglog

TRACKED_SUMMARY = ROOT / "docs/CRV1_MODEL_ASSEMBLY_SUMMARY.json"
AKD78_SUMMARY = ROOT / "docs/AKD_78_UNIFIED_DATASETS_SUMMARY.json"
AKD87_SUMMARY = ROOT / "docs/AKD_87_AR2_KEY_LEVEL_NETWORK_SUMMARY.json"
AKD88_SUMMARY = ROOT / "docs/AKD_88_NETWORK_GAP_REPAIR_SUMMARY.json"
AKD89_SUMMARY = ROOT / "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json"
AKD96_SUMMARY = ROOT / "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json"
AKD98_SUMMARY = ROOT / "docs/AKD_98_HIGH_RYDBERG_SUPERLEVEL_SUMMARY.json"
AKD99_SUMMARY = ROOT / "docs/AKD_99_AR2_KEY_STATE_FAC_VERIFICATION_SUMMARY.json"
T_RR = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)
PARENT_BY_TWO_J = {3: "ArII:T01", 1: "ArII:T02"}
LOW_CONFIGS = {"3p6", "3p54s1", "3p54p1"}
EXPLICIT_HIGH_CONFIGS = {"3p53d1", "3p54d1", "3p55d1", "3p56d1", "3p54f1", "3p55f1", "3p55s1", "3p55p1"}
BANDS = ((5, 6), (7, 10), (11, 15), (16, 20))
RR_SOURCE_ID = "crv1-rr-tier15-full"
AKD99_SOURCE_ID = "akd99-fac-ar2-repair-candidates"
OLD_DR_IDS = ("dr:ArII:T01->ArI:T02", "dr:ArII:T02->ArI:T04")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _prov(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _norm_conf(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _fs(path: Path) -> AtomicKineticDataset:
    return AtomicKineticDataset.model_validate_json(path.read_text(encoding="utf-8"))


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


def _rr_mapping_and_processes(base_levels: list[dict[str, Any]], a_levels: list[dict[str, Any]], tier_work: Path, rr_csv: Path) -> dict[str, Any]:
    rr_rows = _prov(rr_csv)
    # tier15 raw levels
    lev_file = tier_work / "akd57_tier15_high_l.lev"
    raw = parse_fac_levels(lev_file)
    raw_by_index = {int(l["index"]): l for l in raw}
    # low target mapping (baseline 15 ArI states)
    states = []
    for l in a_levels:
        if l["species"] != "ArI":
            continue
        try:
            jv = float(l.get("j_value"))
        except (TypeError, ValueError):
            jv = None
        states.append({"target_state_id": l["level_id"], "nist_conf": str(l.get("configuration", "")), "nist_j": jv, "energy_eV": float(l["energy_eV"]), "species": "ArI"})
    low_map, _low_rows = _map_levels(raw, _target_ar1_levels(states))
    mapping: dict[int, str] = {int(k): v for k, v in low_map.items()}
    ground = [l for l in raw if _norm_conf(l["configuration"]) == "3p6" and int(l["two_j"]) == 0]
    if len(ground) != 1:
        raise ValueError("tier15 raw lev must contain a unique 3p6 ground level")
    mapping[int(ground[0]["index"])] = "ArI:T01"
    # explicit high states mapping by (config, 2J) with one-to-one assignment
    hi = [l for l in base_levels if l["level_id"].startswith("ArI:AKD82_F")]
    hi_groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for l in hi:
        hi_groups[(_norm_conf(l["configuration"]), int(l["degeneracy"]) - 1)].append(l)
    for k in hi_groups:
        hi_groups[k].sort(key=lambda l: float(l["energy_eV"]))
    raw_groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for l in raw:
        conf = _norm_conf(l["configuration"])
        if conf in EXPLICIT_HIGH_CONFIGS:
            raw_groups[(conf, int(l["two_j"]))].append(l)
    unmatched_explicit = []
    for key, tlist in hi_groups.items():
        rlist = sorted(raw_groups.get(key, []), key=lambda l: float(l["energy_eV"]))
        if not rlist:
            raise ValueError(f"no tier15 raw levels for explicit high group {key}")
        cost = np.asarray([[abs((float(r["energy_eV"]) + 1.0926302) - float(t["energy_eV"])) for r in rlist] for t in tlist])
        rows, cols = linear_sum_assignment(cost)
        used = set()
        for ri, ci in zip(rows, cols, strict=True):
            mapping[int(rlist[ci]["index"])] = str(tlist[ri]["level_id"])
            used.add(int(rlist[ci]["index"]))
        for r in rlist:
            if int(r["index"]) not in used:
                unmatched_explicit.append(r)
    # Map any unmatched raw 5p level into the S5_6_p superlevel; other unmatched are errors.
    for l in unmatched_explicit:
        conf = _norm_conf(l["configuration"])
        if conf == "3p55p1":
            mapping[int(l["index"])] = "ArI:AKD98_S5_6_p"
        else:
            raise ValueError(f"unmatched explicit high raw level {l['index']} {conf}")
    # remaining raw levels -> superlevels
    super_ids = {l["level_id"] for l in base_levels if l["level_id"].startswith("ArI:AKD98_S")}
    for l in raw:
        idx = int(l["index"])
        if idx in mapping:
            continue
        conf = _norm_conf(l["configuration"])
        if conf == "3p5":
            continue  # upper ArII target levels
        if conf in LOW_CONFIGS or conf in EXPLICIT_HIGH_CONFIGS:
            raise ValueError(f"unmapped low/explicit raw level {idx} {conf}")
        sid = _band_l(conf)
        if sid is None or sid not in super_ids:
            raise ValueError(f"unmapped raw level {idx} config {conf} -> {sid}")
        mapping[idx] = sid
    # aggregate RR rates by (parent, target) on native T grid
    temps = np.asarray(T_RR, dtype=np.float64)
    native: dict[tuple[str, str], np.ndarray] = defaultdict(lambda: np.zeros(len(T_RR)))
    raw_total: dict[str, np.ndarray] = defaultdict(lambda: np.zeros(len(T_RR)))
    for row in rr_rows:
        lower_idx = int(row["lower_index"])
        upper_idx = int(row["upper_index"])
        up = raw_by_index[upper_idx]
        parent = PARENT_BY_TWO_J.get(int(up["two_j"]))
        if parent is None or _norm_conf(up["configuration"]) != "3p5":
            continue
        target = mapping.get(lower_idx)
        if target is None:
            raise ValueError(f"tier15 RR row lower_index={lower_idx} has no mapped state")
        vals = np.asarray([float(row[f"rr_rate_T{t:.2f}_m3_s"]) for t in T_RR], dtype=np.float64)
        native[(parent, target)] += vals
        raw_total[parent] += vals
    # verify native parent sums exactly
    native_summary = {}
    for parent in ("ArII:T01", "ArII:T02"):
        mapped_sum = np.zeros(len(T_RR))
        for (p, _t), vals in native.items():
            if p == parent:
                mapped_sum += vals
        max_rel = float(np.max(np.abs(mapped_sum - raw_total[parent]) / np.maximum(np.abs(raw_total[parent]), 1e-300)))
        native_summary[parent] = {
            "raw_native_total_by_T": [float(v) for v in raw_total[parent]],
            "mapped_native_total_by_T": [float(v) for v in mapped_sum],
            "max_relative_difference": max_rel,
            "rate_at_2eV_m3_s": float(raw_total[parent][T_RR.index(2.0)]),
        }
        if max_rel > 1e-12:
            raise ValueError(f"RR parent channel sum mismatch for {parent}: {max_rel}")
    # interpolate to TE_GRID and build KineticProcess objects
    te = np.asarray(TE_GRID, dtype=np.float64)
    category_by_target: dict[str, str] = {}
    base_level_map = {l["level_id"]: l for l in base_levels}
    for target in {t for _p, t in native}:
        if target.startswith("ArI:AKD98_S"):
            category_by_target[target] = "superlevel"
        elif target.startswith("ArI:AKD82_F"):
            category_by_target[target] = "explicit_high"
        else:
            category_by_target[target] = "low"
    processes = []
    prov_rows = []
    grid_total: dict[str, np.ndarray] = defaultdict(lambda: np.zeros(len(TE_GRID)))
    for (parent, target), vals_native in sorted(native.items()):
        if not np.any(vals_native > 0.0):
            continue
        vals_grid = _interp_loglog(temps, vals_native, te)
        if target not in base_level_map:
            raise ValueError(f"RR target {target} missing from base levels")
        pid = f"crv1_rr:{parent}->{target}"
        group = f"CRV1_RR_tier15_{category_by_target[target]}"
        processes.append(KineticProcess(
            process_id=pid, from_level_id=parent, to_level_id=target, kind="recombination", recombination_mechanism="radiative",
            quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV", grid_eV=TE_GRID,
            values=tuple(float(v) for v in vals_grid), source_id=RR_SOURCE_ID,
            applicability=KineticApplicability(temperature_min_eV=TE_GRID[0], temperature_max_eV=TE_GRID[-1], electron_distribution="Maxwellian", note="CR v1 tier15 full RR channel; one coherent RR set mapped to low/explicit/superlevel ArI states; no old tier12 RR stacked"),
        ))
        grid_total[parent] += vals_grid
        prov_rows.append({
            "process_id": pid, "source_id": RR_SOURCE_ID, "source_asset_id": "akd97_tier15_rr_full_mapping",
            "process_group": group, "grade": "C", "conversion_method": "tier15 FAC RR channel rate mapped by low/explicit/superlevel state bijection; log-log interpolation to TE_GRID",
            "quality_state": "research_candidate_crv1_coherent_rr", "included": True,
            "note": f"parent={parent}; target={target}; category={category_by_target[target]}",
        })
    # grid-parent sum vs raw-to-grid interpolated total diagnostic
    grid_checks = {}
    for parent in ("ArII:T01", "ArII:T02"):
        raw_grid = _interp_loglog(temps, raw_total[parent], te)
        rel = float(np.max(np.abs(grid_total[parent] - raw_grid) / np.maximum(np.abs(raw_grid), 1e-300)))
        grid_checks[parent] = {"raw_interpolated_total_at_TE_GRID": [float(v) for v in raw_grid], "sum_of_channel_interpolations_at_TE_GRID": [float(v) for v in grid_total[parent]], "max_relative_difference": rel, "rate_at_2eV_m3_s": float(grid_total[parent][list(TE_GRID).index(2.0)])}
    return {"processes": processes, "prov_rows": prov_rows, "native_summary": native_summary, "grid_checks": grid_checks, "mapping_count": len(mapping), "unmatched_explicit_mapped_to_superlevel": [int(l["index"]) for l in unmatched_explicit], "category_counts": dict(Counter(category_by_target.values()))}


def _akd99_global_matching_audit() -> dict[str, Any]:
    s87 = _load(AKD87_SUMMARY)
    identity = _prov(ROOT / s87["new_states"]["local_identity_csv"])
    levs = sorted(glob.glob(str(ROOT / "outputs/akd01-akd07/runs/akd99-*/fac/akd99_ar2.lev")), key=lambda p: Path(p).stat().st_mtime, reverse=True)
    if not levs:
        return {"available": False, "reason": "AKD99 FAC lev not found locally", "decision": "no FAC data forced; retain AKD87 traceable candidates"}
    lev_path = Path(levs[0])
    raw = parse_fac_levels(lev_path)
    nele: dict[int, int] = {}
    cur = None
    for line in lev_path.read_text(encoding="utf-8", errors="replace").splitlines():
        st = line.strip()
        if st.startswith("NELE") and "=" in st:
            cur = int(st.split("=", 1)[1])
        parts = st.split()
        if cur is not None and len(parts) >= 7 and parts[0].isdigit() and parts[1] == "-1":
            nele[int(parts[0])] = cur
    fac_bound = [l for l in raw if nele.get(int(l["index"])) == 17]

    def _outer(conf: str) -> str:
        c = _norm_conf(conf)
        if c.endswith("4d"):
            return "3p44d1"
        if c.endswith("4p"):
            return "3p44p1"
        if c.endswith("5s"):
            return "3p45s1"
        return c

    def _jf(text: str) -> float:
        if "/" in text:
            a, b = text.split("/", 1)
            return float(a) / float(b)
        return float(text)

    states = []
    for row in identity:
        occ = _outer(row["nist_conf"])
        j2 = int(round(2.0 * _jf(row["nist_j"])))
        states.append({"state_id": row["state_id"], "fac_config": occ, "two_j": j2, "nist_energy_eV": float(row["nist_energy_eV"]), "nist_term": row["nist_term"]})
    groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for st in states:
        groups[(st["fac_config"], st["two_j"])].append(st)
    rows = []
    for key, slist in sorted(groups.items()):
        cands = sorted([l for l in fac_bound if _norm_conf(l["configuration"]) == key[0] and int(l["two_j"]) == key[1]], key=lambda l: float(l["energy_eV"]))
        if not cands:
            continue
        cost = np.asarray([[abs(float(c["energy_eV"]) - st["nist_energy_eV"]) for c in cands] for st in slist])
        rr_idx, cc_idx = linear_sum_assignment(cost)
        selected = {int(cc_idx[i]): int(rr_idx[i]) for i in range(len(rr_idx))}
        for i, st in enumerate(slist):
            assigned_col = int(cc_idx[list(rr_idx).index(i)])
            assigned = cands[assigned_col]
            # best alternative swap using an unused FAC candidate or swapping with another state in same group
            alternatives = []
            for ci, cand in enumerate(cands):
                if ci == assigned_col:
                    continue
                if ci in selected:
                    other_row = selected[ci]
                    alt_cost = cost[i, ci] + cost[other_row, assigned_col] - cost[i, assigned_col] - cost[other_row, ci]
                else:
                    alt_cost = cost[i, ci] - cost[i, assigned_col]
                alternatives.append((float(alt_cost), int(cand["index"]), float(cand["energy_eV"])))
            alternatives.sort()
            min_margin = alternatives[0][0] if alternatives else None
            ambiguous = len(cands) > 1 and (min_margin is not None and min_margin < 0.20)
            rows.append({
                "state_id": st["state_id"], "fac_config": key[0], "two_j": key[1], "nist_term": st["nist_term"],
                "nist_energy_eV": st["nist_energy_eV"], "candidate_count_same_config_2J_parity": len(cands),
                "global_assigned_fac_index": int(assigned["index"]), "global_assigned_fac_energy_eV": float(assigned["energy_eV"]),
                "assigned_minus_nist_eV": float(assigned["energy_eV"]) - st["nist_energy_eV"],
                "alternative_swap_margin_eV": min_margin, "ambiguous": bool(ambiguous),
                "decision": "ambiguous_keep_AKD87_traceable_candidate_no_FAC_data_injected" if ambiguous else "unique_global_candidate_recorded_research_only",
            })
    ambiguous_count = sum(1 for r in rows if r["ambiguous"])
    return {
        "available": True, "fac_lev": Path(levs[0]).relative_to(ROOT).as_posix(), "state_count": len(rows),
        "ambiguous_count": ambiguous_count, "rows": rows,
        "criterion": "one-to-one global assignment per (configuration, 2J, parity) minimizing |E_FAC-E_NIST|; ambiguous if multiple candidates and best alternative swap margin < 0.20 eV; no core-term/LS label is resolved from FAC .lev, so ambiguous states are not assigned FAC rates",
        "decision": "Do not inject AKD99 FAC ionization/TBR/collision/repair-transition values into CR v1; keep AKD87 original traceable research-candidate channels. AKD99 remains a diagnostic audit.",
    }


def _process_physical_key(p: Any) -> tuple[str, str, str, str | None]:
    return (str(p.from_level_id), str(p.to_level_id), str(p.kind), str(p.recombination_mechanism) if p.recombination_mechanism is not None else None)


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("crv1_assembly", run_id)
    wb = DataWorkbench(ROOT)
    s78 = _load(AKD78_SUMMARY)
    s87 = _load(AKD87_SUMMARY)
    s88 = _load(AKD88_SUMMARY)
    s89 = _load(AKD89_SUMMARY)
    s96 = _load(AKD96_SUMMARY)
    s98 = _load(AKD98_SUMMARY)
    base_ds = _fs(ROOT / s98["dataset"]["dataset_path"])
    base_prov = _prov(ROOT / s98["dataset"]["provenance_csv"])
    a_ds = _fs(ROOT / s89["datasets"]["A_baseline"]["dataset_path"])
    d87 = _fs(ROOT / s87["dataset_path"])
    d88 = _fs(ROOT / s88["dataset_path"])
    dense = _fs(ROOT / s78["datasets"]["B_dense_ionization"]["dataset_path"])
    # RR rebuild from tier15 coherent full mapping.
    tier_work = ROOT / s98["source_rr"]["work_directory"]
    rr_csv = ROOT / s98["source_rr"]["rr_csv"]
    rr_build = _rr_mapping_and_processes([l.model_dump() for l in base_ds.snapshot.levels], [l.model_dump() for l in a_ds.snapshot.levels], tier_work, rr_csv)
    rr_source = SourceRecord(source_id=RR_SOURCE_ID, source_version="tier15-high-l-2026-12-25", access_date=date(2026, 12, 25), source_hash=f"sha256:{sha256_file(rr_csv)}", license_status=LicenseStatus.UNKNOWN)
    # Remove old ArII RR and old ArII DR.
    old_rr_ids = {p.process_id for p in base_ds.processes if p.kind == "recombination" and p.recombination_mechanism == "radiative" and p.from_level_id in ("ArII:T01", "ArII:T02")}
    old_rr_ids |= {p.process_id for p in base_ds.processes if p.process_id.startswith(("fac82_rr:", "akd98_rr:"))}
    old_dr_ids = set(OLD_DR_IDS)
    procs = [p for p in base_ds.processes if p.process_id not in old_rr_ids and p.process_id not in old_dr_ids]
    # Arnold DR from AKD96 B.
    b_name = next(k for k in s96["datasets"] if k.startswith("B_Arnold_total_ground"))
    dr_ds = _fs(ROOT / s96["datasets"][b_name]["dataset_path"])
    dr_procs = [p for p in dr_ds.processes if p.process_id.startswith("arnold_dr:")]
    procs.extend(dr_procs)
    dr_prov = [r for r in _prov(ROOT / s96["datasets"][b_name]["provenance_csv"]) if str(r.get("process_id", "")).startswith("arnold_dr:")]
    # AKD87 12 new ArII states: only new levels, transitions and processes involving new levels.
    base_level_ids = {l.level_id for l in base_ds.snapshot.levels}
    new_levels = [l for l in d87.snapshot.levels if l.level_id not in base_level_ids]
    new_level_ids = {l.level_id for l in new_levels}
    base_trans_ids = {t.transition_id for t in base_ds.snapshot.transitions}
    new_trans_87 = [t for t in d87.snapshot.transitions if t.transition_id not in base_trans_ids and (t.upper_level_id in new_level_ids or t.lower_level_id in new_level_ids)]
    base_proc_ids = {p.process_id for p in procs}
    new_procs_87 = [p for p in d87.processes if p.process_id not in base_proc_ids and (p.from_level_id in new_level_ids or p.to_level_id in new_level_ids)]
    # Dense ionization/TBR overrides by explicit whitelist of changed process IDs vs baseline A.
    a_proc_map = {p.process_id: p for p in a_ds.processes}
    dense_changed = {}
    for p in dense.processes:
        old = a_proc_map.get(p.process_id)
        if old is None or old.values != p.values or old.source_id != p.source_id or old.grid_eV != p.grid_eV:
            dense_changed[p.process_id] = p
    dense_prov_by_id = {r["process_id"]: r for r in _prov(ROOT / s78["datasets"]["B_dense_ionization"]["provenance_csv"])}
    replaced_dense = 0
    new_proc_list = []
    for p in procs:
        if p.process_id in dense_changed:
            new_proc_list.append(dense_changed[p.process_id])
            replaced_dense += 1
        else:
            new_proc_list.append(p)
    procs = new_proc_list
    # AKD88 explicit whitelist: new transitions/processes relative to baseline A only.
    a_trans_ids = {t.transition_id for t in a_ds.snapshot.transitions}
    a_proc_ids = {p.process_id for p in a_ds.processes}
    wl_trans_88 = [t for t in d88.snapshot.transitions if t.transition_id not in a_trans_ids]
    wl_procs_88 = [p for p in d88.processes if p.process_id not in a_proc_ids]
    # add AKD87 components
    transitions = list(base_ds.snapshot.transitions) + new_trans_87 + wl_trans_88
    procs = procs + rr_build["processes"] + new_procs_87 + wl_procs_88
    # check IDs/physical duplicates
    if len({p.process_id for p in procs}) != len(procs):
        raise ValueError("duplicate process IDs in CR v1 assembly")
    if len({t.transition_id for t in transitions}) != len(transitions):
        raise ValueError("duplicate transition IDs in CR v1 assembly")
    phys_counts = Counter(_process_physical_key(p) for p in procs)
    phys_dups = {str(k): v for k, v in phys_counts.items() if v > 1}
    if phys_dups:
        raise ValueError(f"duplicate physical processes in CR v1 assembly: {list(phys_dups.items())[:3]}")
    # levels and sources
    levels = list(base_ds.snapshot.levels) + new_levels
    src_map = {s.source_id: s for s in base_ds.snapshot.sources}
    for ds_extra in (d87, d88, dense, dr_ds):
        for src in ds_extra.snapshot.sources:
            src_map.setdefault(src.source_id, src)
    src_map[RR_SOURCE_ID] = rr_source
    final_level_ids = {l.level_id for l in levels}
    for t in transitions:
        if t.upper_level_id not in final_level_ids or t.lower_level_id not in final_level_ids:
            raise ValueError(f"transition endpoint missing: {t.transition_id}")
    for p in procs:
        if p.from_level_id not in final_level_ids or p.to_level_id not in final_level_ids or p.source_id not in src_map:
            raise ValueError(f"process endpoint/source missing: {p.process_id}")
    # build provenance
    removed_ids = old_rr_ids | old_dr_ids
    prov_rows = [r for r in base_prov if r.get("process_id") not in removed_ids]
    added_rows = list(rr_build["prov_rows"]) + list(dr_prov)
    for ds_extra, ids in ((d87, {t.transition_id for t in new_trans_87} | {p.process_id for p in new_procs_87}),
                          (d88, {t.transition_id for t in wl_trans_88} | {p.process_id for p in wl_procs_88}),):
        # find provenance csv path for D87/D88
        if ds_extra is d87:
            extra_prov_path = ROOT / s87["provenance_csv"]
        else:
            extra_prov_path = ROOT / s88["provenance_csv"]
        added_rows.extend([r for r in _prov(extra_prov_path) if r.get("process_id") in ids])
    for pid in dense_changed:
        if pid in dense_prov_by_id:
            # replace existing provenance row for this process id
            prov_rows = [r for r in prov_rows if r.get("process_id") != pid]
            added_rows.append(dense_prov_by_id[pid])
    seen_prov = {r.get("process_id") for r in prov_rows}
    for r in added_rows:
        if r.get("process_id") not in seen_prov:
            prov_rows.append(r)
            seen_prov.add(r.get("process_id"))
    all_ids = {p.process_id for p in procs} | {t.transition_id for t in transitions}
    missing_prov = sorted(all_ids - {r.get("process_id") for r in prov_rows})
    # assemble
    ds, _val = wb.builder.assemble_atomic_dataset(
        snapshot_id="crv1-164state-v1.0.0", sources=tuple(src_map.values()), species=base_ds.species,
        levels=tuple(levels), transitions=tuple(transitions), kinetic_processes=tuple(procs),
    )
    ds_path = output_dir / "crv1_164state_dataset.json"
    prov_path = output_dir / "crv1_164state_provenance.csv"
    write_json(ds_path, ds.model_dump(mode="json"))
    write_csv(prov_path, prov_rows)
    q_res = wb.gate.evaluate_cr_dataset(ds, policy="research_scenario", provenance_rows=prov_rows)
    q_str = wb.gate.evaluate_cr_dataset(ds, policy="strict", provenance_rows=prov_rows)
    solved = solve_atomic_kinetic_dataset(ds, te_eV=2.0, ne_m3=1e17, total_ar_m3=1e18)
    pops = solved["population_m3"]
    # checks
    ar2_new_present = all(lid in final_level_ids for lid in new_level_ids)
    old_rr_absent = not any(p.process_id.startswith(("fac82_rr:", "akd98_rr:")) or p.source_id == "fac_akd81_rr_tier12" for p in ds.processes)
    old_dr_absent = all(not any(p.process_id == pid for p in ds.processes) for pid in old_dr_ids)
    # RR channel sum per parent on final dataset at TE grid native check already exact; verify final RR process count and ids
    rr_final = [p for p in ds.processes if p.process_id.startswith("crv1_rr:")]
    rr_final_grid = defaultdict(lambda: {"ArII:T01": 0.0, "ArII:T02": 0.0})
    for p in rr_final:
        vals = p.values_si()
        for i, _te in enumerate(TE_GRID):
            rr_final_grid[i][p.from_level_id] += float(vals[i])
    # expected final RR processes vs rr_build
    rr_channel_sum_check = all(abs(rr_final_grid[i][parent] - rr_build["grid_checks"][parent]["sum_of_channel_interpolations_at_TE_GRID"][i]) / max(abs(rr_final_grid[i][parent]), 1e-300) < 1e-12 for i in range(len(TE_GRID)) for parent in ("ArII:T01", "ArII:T02"))
    akd99_audit = _akd99_global_matching_audit()
    # Missing-A target-line priority audit (AKD-88 open 19 / AKD-99 repair sensitivity rows).
    s99 = _load(AKD99_SUMMARY)
    repair_rows = s99.get("missing_A_repair", {}).get("repair_rows", [])
    missing_rows = []
    for row in repair_rows:
        wl = float(row.get("nist_wavelength_nm") or 0.0)
        upper = row.get("upper_state_id")
        in_target_band = 300.0 <= wl <= 900.0
        remaining = not bool(row.get("high_impact_repair"))
        fac_a = float(row.get("FAC_A_s-1") or 0.0)
        n_up = float(pops[upper]) if upper in pops else 0.0
        photon_j = 6.62607015e-34 * 299792458.0 / (wl * 1e-9) if wl > 0 else 0.0
        proxy = n_up * fac_a * photon_j * 0.05 / (4.0 * math.pi) if wl > 0 else 0.0
        missing_rows.append({
            "transition_id": row.get("transition_id"), "upper_state_id": upper, "lower_state_id": row.get("lower_state_id"),
            "nist_wavelength_nm": wl, "in_target_300_900nm": in_target_band,
            "high_impact_repair_removed_from_crv1": bool(row.get("high_impact_repair")),
            "fac_a_candidate_s-1": fac_a, "upper_population_reference_2eV_m3": n_up,
            "unresolved_target_line_radiance_proxy_W_m2_sr": proxy,
            "priority_for_target_line": bool(in_target_band and remaining),
            "decision": "not_injected_ambiguous_global_identity_keep_as_explicit_target_line_gap",
        })
    missing_rows.sort(key=lambda r: -float(r["unresolved_target_line_radiance_proxy_W_m2_sr"]))
    missing_audit = {
        "open_missing_A_count": len(missing_rows),
        "remaining_after_removed_high_impact_count": sum(1 for r in missing_rows if not r["high_impact_repair_removed_from_crv1"]),
        "target_band_300_900_open_count": sum(1 for r in missing_rows if r["in_target_300_900nm"]),
        "target_band_priority_remaining_count": sum(1 for r in missing_rows if r["priority_for_target_line"]),
        "rows": missing_rows,
        "removed_akd104_fac_repairs": [r for r in missing_rows if r["high_impact_repair_removed_from_crv1"]],
        "note": "AKD99 global matching is ambiguous for 11/12 new states; open missing-A FAC candidates are not injected into CR v1. Target-band 300-900 nm remaining transitions are explicitly prioritized for future unique identity/A adjudication and bounded by the proxy/error ranges; AKD104 3 FAC repairs were removed from CR v1 for the same ambiguity reason.",
    }
    checks = {
        "state_count_is_164": len(ds.snapshot.levels) == 164,
        "akd87_12_new_ar2_states_present": len(new_levels) == 12 and ar2_new_present,
        "akd87_new_state_channels_complete": len(new_procs_87) >= 900 and len(new_trans_87) > 0,
        "dense_ionization_tbr_48_overrides_applied": replaced_dense == 48,
        "akd88_whitelist_only_21_trans_80_procs": len(wl_trans_88) == 21 and len(wl_procs_88) == 80,
        "old_rr_absent_and_single_tier15_rr_set": old_rr_absent and len(rr_final) > 0 and rr_channel_sum_check,
        "rr_parent_channel_sums_match_tier15_native_grid": all(rr_build["native_summary"][p]["max_relative_difference"] < 1e-12 for p in ("ArII:T01", "ArII:T02")),
        "old_dr_absent_and_arnold_dr_present": old_dr_absent and all(any(p.process_id.startswith("arnold_dr:") for p in ds.processes) for _ in [0]),
        "no_duplicate_physical_processes": len(phys_dups) == 0,
        "provenance_complete": len(missing_prov) == 0,
        "akd99_global_matching_audit_recorded_no_forced_fac": akd99_audit.get("available") is True and "Do not inject AKD99 FAC" in str(akd99_audit.get("decision", "")),
        "missing_A_target_line_priority_audited": missing_audit["open_missing_A_count"] == 19 and missing_audit["remaining_after_removed_high_impact_count"] == 16 and "priority_for_target_line" in missing_audit["rows"][0],
        "research_accepted_strict_rejected": q_res.accepted and not q_str.accepted,
        "nonnegative_and_conserved_at_2eV": bool(solved["finite_nonnegative"]) and abs(sum(pops.values()) - 1e18) / 1e18 < 1e-10,
    }
    summary = {
        "milestone": "CR v1 phase 1: fixed 164-state unified research dataset assembly with coherent tier15 RR and whitelisted legacy data",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "dataset": {
            "dataset_path": ds_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(ds_path),
            "provenance_csv": prov_path.relative_to(ROOT).as_posix(), "provenance_sha256": sha256_file(prov_path),
            "level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions), "process_count": len(ds.processes),
            "species_counts": dict(Counter(l.species for l in ds.snapshot.levels)),
            "quality_research_state": q_res.state, "quality_research_accepted": q_res.accepted,
            "quality_strict_state": q_str.state, "quality_strict_accepted": q_str.accepted,
            "reference_solution_2eV": {"fractions": {k: float(v) for k, v in solved["fractions"].items()}, "relative_residual": float(solved["relative_residual"]), "finite_nonnegative": bool(solved["finite_nonnegative"]), "total_density_relative_error": abs(sum(pops.values()) - 1e18) / 1e18},
        },
        "assembly_audit": {
            "old_rr_removed_count": len(old_rr_ids), "new_rr_process_count": len(rr_final),
            "rr_mapping_target_counts": rr_build["category_counts"],
            "rr_native_parent_channel_sums": rr_build["native_summary"],
            "rr_grid_channel_sum_diagnostic": rr_build["grid_checks"],
            "unmatched_explicit_raw_mapped_to_superlevel": rr_build["unmatched_explicit_mapped_to_superlevel"],
            "unmatched_explicit_raw_mapped_to_superlevel_target": "ArI:AKD98_S5_6_p",
            "akd87_new_level_count": len(new_levels), "akd87_new_transition_count": len(new_trans_87), "akd87_new_process_count": len(new_procs_87),
            "dense_override_count": replaced_dense, "akd88_whitelist_transition_count": len(wl_trans_88), "akd88_whitelist_process_count": len(wl_procs_88),
            "old_dr_removed_ids": sorted(old_dr_ids), "arnold_dr_process_count": sum(1 for p in ds.processes if p.process_id.startswith("arnold_dr:")),
            "physical_duplicate_count": len(phys_dups), "missing_provenance_count": len(missing_prov),
        },
        "akd99_global_matching_audit": akd99_audit,
        "missing_A_target_line_audit": missing_audit,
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
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "checks": summary["checks"], "dataset": summary["dataset"],
        "assembly_audit": {k: v for k, v in summary["assembly_audit"].items() if k not in ("rr_native_parent_channel_sums", "rr_grid_channel_sum_diagnostic")},
        "akd99_ambiguity": {k: summary["akd99_global_matching_audit"].get(k) for k in ("available", "ambiguous_count", "state_count", "decision")},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
