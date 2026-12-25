# ruff: noqa: E501
"""AKD-89: assemble A-E unified research CR datasets across Hub with isolated single factors and combined candidate."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import time
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.ar1_4s_classification import classify_ar1_4s_levels
from scripts.run_adh13_dataset_binding import _build_dataset_from_processes
from scripts.run_akd19_23_cr_full_research import (
    LOS_M,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
)
from scripts.run_akd31_38_science_convergence import _load_model_context

TRACKED_SUMMARY = ROOT / "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json"
AKD78_SUMMARY = ROOT / "docs/AKD_78_UNIFIED_DATASETS_SUMMARY.json"
AKD82_SUMMARY = ROOT / "docs/AKD_82_HIGH_RYDBERG_NETWORK_SUMMARY.json"
AKD87_SUMMARY = ROOT / "docs/AKD_87_AR2_KEY_LEVEL_NETWORK_SUMMARY.json"
AKD88_SUMMARY = ROOT / "docs/AKD_88_NETWORK_GAP_REPAIR_SUMMARY.json"


def _prov_rows(path: Path) -> list[dict[str, Any]]:
    return list(csv.DictReader(path.open(encoding="utf-8", newline="")))


def _load_dataset(summary: dict[str, Any]) -> AtomicKineticDataset:
    return AtomicKineticDataset.model_validate_json(ROOT.joinpath(summary["dataset_path"]).read_text(encoding="utf-8"))


def _compare_dataset(old: AtomicKineticDataset, new: AtomicKineticDataset) -> dict[str, Any]:
    old_l = {level.level_id: level for level in old.snapshot.levels}
    new_l = {level.level_id: level for level in new.snapshot.levels}
    level_conflicts = []
    for lid in sorted(set(old_l) & set(new_l)):
        a, b = old_l[lid], new_l[lid]
        if abs(a.energy_eV - b.energy_eV) > 1e-12 or a.degeneracy != b.degeneracy or a.species != b.species:
            level_conflicts.append({"level_id": lid, "old_energy_eV": a.energy_eV, "new_energy_eV": b.energy_eV, "old_degeneracy": a.degeneracy, "new_degeneracy": b.degeneracy})
    old_t = {t.transition_id: t for t in old.snapshot.transitions}
    new_t = {t.transition_id: t for t in new.snapshot.transitions}
    transition_conflicts = []
    for tid in sorted(set(old_t) & set(new_t)):
        a, b = old_t[tid], new_t[tid]
        if abs(a.einstein_a_s - b.einstein_a_s) > 1e-9 * max(abs(a.einstein_a_s), 1.0) or a.upper_level_id != b.upper_level_id or a.lower_level_id != b.lower_level_id:
            transition_conflicts.append({"transition_id": tid, "old_A": a.einstein_a_s, "new_A": b.einstein_a_s})
    return {"level_conflicts": level_conflicts, "transition_conflicts": transition_conflicts}


def _metrics(dataset: AtomicKineticDataset, te: float, ne: float, total: float) -> dict[str, Any]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    solved = solve_atomic_kinetic_dataset(dataset, te_eV=te, ne_m3=ne, total_ar_m3=total)
    pops = solved["population_m3"]
    ar1_4s_classes = classify_ar1_4s_levels(levels.values())
    ar1_4s = ar1_4s_classes["all_4s"]
    metastable = ar1_4s_classes["metastable"]
    resonance = ar1_4s_classes["resonance"]
    high = [lid for lid in levels if lid.startswith("ArI:AKD82_F") or lid == "ArI:AKD82_HRES"]
    new_ar2 = [lid for lid in levels if lid == "ArII:T34" or lid.startswith("ArII:AKD87_")]
    rad_sum = 0.0
    visible_sum = 0.0
    for tr in dataset.snapshot.transitions:
        photon_j = 6.62607015e-34 * 299792458.0 / (float(tr.wavelength_nm) * 1e-9)
        rad = float(pops[tr.upper_level_id]) * float(tr.einstein_a_s) * photon_j * LOS_M / (4.0 * 3.141592653589793)
        rad_sum += rad
        if 300.0 <= float(tr.wavelength_nm) <= 900.0:
            visible_sum += rad
    return {
        "te_eV": te, "ne_m3": ne, "total_ar_m3": total, "fractions": solved["fractions"],
        "relative_residual": solved["relative_residual"], "finite_nonnegative": solved["finite_nonnegative"],
        "all_populations_finite_nonnegative": bool(all(np.isfinite(v) and v >= 0.0 for v in pops.values())),
        "total_density_relative_error": abs(sum(pops.values()) - total) / total,
        "fraction_high_rydberg_total": float(sum(pops[lid] for lid in high) / total),
        "fraction_new_ArII_key_total": float(sum(pops[lid] for lid in new_ar2) / total),
        "all_ArI_4s_state_ids": sorted(ar1_4s),
        "metastable_ArI_4s_state_ids": sorted(metastable),
        "resonance_ArI_4s_state_ids": sorted(resonance),
        "metastable_ArI_4s_fraction": float(sum(pops[lid] for lid in metastable) / total),
        "resonance_ArI_4s_fraction": float(sum(pops[lid] for lid in resonance) / total),
        "all_ArI_4s_fraction": float(sum(pops[lid] for lid in ar1_4s) / total),
        "full_band_line_sum_W_m2_sr": rad_sum,
        "visible_NIR_300_900_line_sum_W_m2_sr": visible_sum,
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd89", run_id)
    workbench = DataWorkbench(ROOT)
    _old, _old_root, _line_rows, states, target_by_id, state_ids, baseline_processes, _meta, _ref = _load_model_context()
    s78 = json.loads(AKD78_SUMMARY.read_text(encoding="utf-8"))
    s82 = json.loads(AKD82_SUMMARY.read_text(encoding="utf-8"))
    s87 = json.loads(AKD87_SUMMARY.read_text(encoding="utf-8"))
    s88 = json.loads(AKD88_SUMMARY.read_text(encoding="utf-8"))
    extra_sources = {"akd89-baseline-reexport": {"restricted": True, "sha256": sha256_file(Path(__file__))}}
    # A: baseline 53-state Hub dataset.
    a_path = output_dir / "akd89_A_baseline_dataset.json"
    a_prov_path = output_dir / "akd89_A_provenance.csv"
    a_ds, a_prov, a_val = _build_dataset_from_processes(
        workbench=workbench, states=states, target_by_id=target_by_id, processes=baseline_processes,
        snapshot_id="akd89-A-baseline-53state-v1.0.0", output_path=a_path, extra_sources=extra_sources, provenance_tag="A_baseline",
    )
    write_csv(a_prov_path, a_prov)
    # C: no new DR admitted; same baseline process network, explicit negative DR decision.
    c_path = output_dir / "akd89_C_no_new_dr_dataset.json"
    c_prov_path = output_dir / "akd89_C_provenance.csv"
    c_ds, c_prov, c_val = _build_dataset_from_processes(
        workbench=workbench, states=states, target_by_id=target_by_id, processes=baseline_processes,
        snapshot_id="akd89-C-new-DR-not-admitted-53state-v1.0.0", output_path=c_path, extra_sources=extra_sources, provenance_tag="C_no_new_DR_admitted",
    )
    write_csv(c_prov_path, c_prov)
    # B: high-Rydberg network from AKD-82 (Hub-built) copied into AKD-89 run.
    b_src = ROOT.joinpath(s82["dataset_path"])
    b_path = output_dir / "akd89_B_high_rydberg_dataset.json"
    shutil.copyfile(b_src, b_path)
    b_prov_path = output_dir / "akd89_B_provenance.csv"
    shutil.copyfile(ROOT.joinpath(s82["provenance_csv"]), b_prov_path)
    b_ds = AtomicKineticDataset.model_validate_json(b_path.read_text(encoding="utf-8"))
    b_prov = _prov_rows(b_prov_path)
    b_q = workbench.gate.evaluate_cr_dataset(b_ds, policy="research_scenario", provenance_rows=b_prov)
    b_qs = workbench.gate.evaluate_cr_dataset(b_ds, policy="strict", provenance_rows=b_prov)
    # D: extended Ar II key-state network from AKD-87 (Hub-built) copied into AKD-89 run.
    d_src = ROOT.joinpath(s87["dataset_path"])
    d_path = output_dir / "akd89_D_extended_ar2_dataset.json"
    shutil.copyfile(d_src, d_path)
    d_prov_path = output_dir / "akd89_D_provenance.csv"
    shutil.copyfile(ROOT.joinpath(s87["provenance_csv"]), d_prov_path)
    d_ds = AtomicKineticDataset.model_validate_json(d_path.read_text(encoding="utf-8"))
    d_prov = _prov_rows(d_prov_path)
    d_q = workbench.gate.evaluate_cr_dataset(d_ds, policy="research_scenario", provenance_rows=d_prov)
    d_qs = workbench.gate.evaluate_cr_dataset(d_ds, policy="strict", provenance_rows=d_prov)
    # E: merge B + D new Ar II states/processes + dense ionization overrides + AKD-88 repaired channels.
    dense_ds = _load_dataset(s78["datasets"]["B_dense_ionization"])
    dense_prov = _prov_rows(ROOT.joinpath(s78["datasets"]["B_dense_ionization"]["provenance_csv"]))
    dense_ids = {r["process_id"] for r in dense_prov if "FAC_dense" in r["process_group"]}
    a88_ds = _load_dataset(s88)
    a88_prov = _prov_rows(ROOT.joinpath(s88["provenance_csv"]))
    # levels
    levels_by_id: dict[str, Any] = {level.level_id: level for level in b_ds.snapshot.levels}
    d_new_levels = {level.level_id: level for level in d_ds.snapshot.levels if level.level_id not in levels_by_id}
    for lid, level in d_new_levels.items():
        levels_by_id[lid] = level
    level_conflicts = _compare_dataset(b_ds, d_ds)["level_conflicts"]
    # transitions
    trans_by_id: dict[str, Any] = {t.transition_id: t for t in b_ds.snapshot.transitions}
    transition_conflicts = []
    for tr in d_ds.snapshot.transitions:
        if tr.transition_id in trans_by_id:
            a = trans_by_id[tr.transition_id]
            if abs(a.einstein_a_s - tr.einstein_a_s) > 1e-9 * max(abs(a.einstein_a_s), 1.0) or a.upper_level_id != tr.upper_level_id or a.lower_level_id != tr.lower_level_id:
                transition_conflicts.append({"transition_id": tr.transition_id, "source": "D"})
        else:
            trans_by_id[tr.transition_id] = tr
    for tr in a88_ds.snapshot.transitions:
        if tr.transition_id in trans_by_id:
            a = trans_by_id[tr.transition_id]
            if abs(a.einstein_a_s - tr.einstein_a_s) > 1e-9 * max(abs(a.einstein_a_s), 1.0) or a.upper_level_id != tr.upper_level_id or a.lower_level_id != tr.lower_level_id:
                transition_conflicts.append({"transition_id": tr.transition_id, "source": "AKD88"})
        else:
            trans_by_id[tr.transition_id] = tr
    # processes
    proc_by_id: dict[str, Any] = {p.process_id: p for p in b_ds.processes}
    added_d = added_a88 = replaced_dense = 0
    for p in d_ds.processes:
        if p.process_id in proc_by_id:
            continue
        if p.process_id.startswith("akd87_") or p.from_level_id in d_new_levels or p.to_level_id in d_new_levels:
            proc_by_id[p.process_id] = p
            added_d += 1
    for p in a88_ds.processes:
        if p.process_id.startswith("akd88_"):
            proc_by_id[p.process_id] = p
            added_a88 += 1
    dense_ds_by_id = {p.process_id: p for p in dense_ds.processes}
    for pid in sorted(dense_ids):
        if pid in dense_ds_by_id:
            proc_by_id[pid] = dense_ds_by_id[pid]
            replaced_dense += 1
    # Sources union
    sources_by_id = {}
    for ds in (b_ds, d_ds, dense_ds, a88_ds):
        for src in ds.snapshot.sources:
            if src.source_id not in sources_by_id:
                sources_by_id[src.source_id] = src
            elif sources_by_id[src.source_id].source_hash != src.source_hash:
                raise ValueError(f"source hash conflict for {src.source_id}")
    species_by_id = {}
    for ds in (b_ds, d_ds):
        for sp in ds.species:
            species_by_id.setdefault(sp.species_id, sp)
    e_path = output_dir / "akd89_E_all_research_combined_dataset.json"
    e_ds, e_val = workbench.builder.assemble_atomic_dataset(
        snapshot_id="akd89-E-all-research-combined-v1.0.0",
        sources=tuple(sources_by_id.values()),
        species=tuple(species_by_id.values()),
        levels=tuple(levels_by_id.values()),
        transitions=tuple(trans_by_id.values()),
        kinetic_processes=tuple(proc_by_id.values()),
    )
    write_json(e_path, e_ds.model_dump(mode="json"))
    # E provenance: B default, D for added_akd87, AKD88 for akd88, dense for dense overrides.
    prov_by_id = {}
    for r in b_prov:
        prov_by_id[r["process_id"]] = r
    for r in d_prov:
        if r["process_id"].startswith("akd87_"):
            prov_by_id[r["process_id"]] = r
    for r in a88_prov:
        if r["process_id"].startswith("akd88_"):
            prov_by_id[r["process_id"]] = r
    dense_prov_by_id = {r["process_id"]: r for r in dense_prov}
    for pid in sorted(dense_ids):
        if pid in dense_prov_by_id:
            prov_by_id[pid] = dense_prov_by_id[pid]
    missing_prov = [pid for pid in proc_by_id if pid not in prov_by_id]
    e_prov_rows = []
    for pid in proc_by_id:
        row = dict(prov_by_id.get(pid, {}))
        if not row:
            row = {
                "process_id": pid, "source_id": "akd89-baseline-reexport", "source_asset_id": "akd89_unknown_provenance",
                "process_group": "akd89_unclassified", "grade": "C", "conversion_method": "merged model-level dataset; provenance missing",
                "quality_state": "research_candidate_merge_pending_review", "included": True, "note": "",
            }
        row["scenario"] = "E_all_research_combined"
        e_prov_rows.append({k: row.get(k) for k in ("process_id", "source_id", "source_asset_id", "process_group", "grade", "conversion_method", "quality_state", "included", "note", "scenario")})
    e_prov_path = output_dir / "akd89_E_provenance.csv"
    write_csv(e_prov_path, e_prov_rows)
    e_q = workbench.gate.evaluate_cr_dataset(e_ds, policy="research_scenario", provenance_rows=e_prov_rows)
    e_qs = workbench.gate.evaluate_cr_dataset(e_ds, policy="strict", provenance_rows=e_prov_rows)
    # Metrics at reference condition.
    metrics = {}
    datasets = {"A": a_ds, "B": b_ds, "C": c_ds, "D": d_ds, "E": e_ds}
    for key, ds in datasets.items():
        metrics[key] = _metrics(ds, REFERENCE_TE, REFERENCE_NE, REFERENCE_TOTAL_AR)
    # Single-factor / interaction separation on charge fractions and visible radiance.
    def delta(k: str, field: str, sub: str | None = None) -> float:
        va = metrics["A"]["fractions"][sub] if sub else metrics["A"][field]
        vk = metrics[k]["fractions"][sub] if sub else metrics[k][field]
        return float(vk - va)
    separation = {}
    for sp in ("ArI", "ArII", "ArIII"):
        bd = delta("B", "", sp)
        dd = delta("D", "", sp)
        ed = delta("E", "", sp)
        separation[sp] = {"B_minus_A": bd, "D_minus_A": dd, "E_minus_A": ed, "interaction_E_minus_B_minus_D_plus_A": ed - bd - dd}
    vis_b = delta("B", "visible_NIR_300_900_line_sum_W_m2_sr")
    vis_d = delta("D", "visible_NIR_300_900_line_sum_W_m2_sr")
    vis_e = delta("E", "visible_NIR_300_900_line_sum_W_m2_sr")
    separation["visible_radiance"] = {"B_minus_A": vis_b, "D_minus_A": vis_d, "E_minus_A": vis_e, "interaction": vis_e - vis_b - vis_d}
    datasets_info = {
        "A_baseline": {"dataset_path": a_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(a_path), "provenance_csv": a_prov_path.relative_to(ROOT).as_posix(), "level_count": a_val["level_count"], "transition_count": a_val["transition_count"], "kinetic_process_count": a_val["kinetic_process_count"], "corresponds_to_AKD78": "A_baseline_53state", "quality_research_state": workbench.gate.evaluate_cr_dataset(a_ds, policy="research_scenario", provenance_rows=a_prov).state, "quality_strict_accepted": workbench.gate.evaluate_cr_dataset(a_ds, policy="strict", provenance_rows=a_prov).accepted, "metrics_at_2eV": metrics["A"]},
        "B_high_rydberg": {"dataset_path": b_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(b_path), "provenance_csv": b_prov_path.relative_to(ROOT).as_posix(), "level_count": len(b_ds.snapshot.levels), "transition_count": len(b_ds.snapshot.transitions), "kinetic_process_count": len(b_ds.processes), "corresponds_to_AKD78": "extends AKD78 C/D high-Rydberg boundary with AKD-82 cascade/reionization network", "source_run_id": s82["run_id"], "quality_research_state": b_q.state, "quality_strict_accepted": b_qs.accepted, "metrics_at_2eV": metrics["B"]},
        "C_no_new_DR_admitted": {"dataset_path": c_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(c_path), "provenance_csv": c_prov_path.relative_to(ROOT).as_posix(), "level_count": c_val["level_count"], "transition_count": c_val["transition_count"], "kinetic_process_count": c_val["kinetic_process_count"], "corresponds_to_AKD78": "A/C baseline DR retained; no new DR admitted because AKD-85 low-energy DR remains OPEN", "new_DR_processes": 0, "quality_research_state": workbench.gate.evaluate_cr_dataset(c_ds, policy="research_scenario", provenance_rows=c_prov).state, "quality_strict_accepted": workbench.gate.evaluate_cr_dataset(c_ds, policy="strict", provenance_rows=c_prov).accepted, "metrics_at_2eV": metrics["C"]},
        "D_extended_ar2_network": {"dataset_path": d_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(d_path), "provenance_csv": d_prov_path.relative_to(ROOT).as_posix(), "level_count": len(d_ds.snapshot.levels), "transition_count": len(d_ds.snapshot.transitions), "kinetic_process_count": len(d_ds.processes), "corresponds_to_AKD78": "new AKD-87 4p 2D*/2P*, T34 and 8 high Ar II states network (A/C baseline plus Ar II extension)", "source_run_id": s87["run_id"], "quality_research_state": d_q.state, "quality_strict_accepted": d_qs.accepted, "metrics_at_2eV": metrics["D"]},
        "E_all_research_combined": {"dataset_path": e_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(e_path), "provenance_csv": e_prov_path.relative_to(ROOT).as_posix(), "level_count": len(levels_by_id), "transition_count": len(trans_by_id), "kinetic_process_count": len(proc_by_id), "corresponds_to_AKD78": "combined A/B high-Rydberg + D extended Ar II + dense ionization overrides + AKD-88 repaired channels; explicit research-only combined candidate", "merge_counts": {"D_processes_added": added_d, "AKD88_processes_added": added_a88, "dense_ionization_replaced": replaced_dense, "sources": len(sources_by_id), "missing_provenance_rows": len(missing_prov)}, "quality_research_state": e_q.state, "quality_strict_accepted": e_qs.accepted, "metrics_at_2eV": metrics["E"]},
    }
    checks = {
        "A_matches_AKD78_baseline_fraction": abs(metrics["A"]["fractions"]["ArIII"] - float(s78["baseline_fractions"]["ArIII"])) < 1e-8,
        "C_has_no_new_DR_processes": len(c_ds.processes) == len(a_ds.processes) and abs(metrics["C"]["fractions"]["ArIII"] - metrics["A"]["fractions"]["ArIII"]) < 1e-10,
        "B_has_high_rydberg_levels": any(lid.startswith("ArI:AKD82_F") for lid in levels_by_id) and len(b_ds.snapshot.levels) > 53,
        "D_has_extended_ar2_levels": len(d_ds.snapshot.levels) == 65,
        "E_has_combined_levels": len(levels_by_id) == len(b_ds.snapshot.levels) + len(d_new_levels) and len(levels_by_id) > 100,
        "E_inherits_new_RR_not_old_ArII_RR": not any(p.process_id.startswith("rr:ArII:") for p in proc_by_id.values()) and any(p.process_id.startswith("fac82_rr:") for p in proc_by_id.values()),
        "merge_conflicts_absent": not level_conflicts and not transition_conflicts,
        "E_provenance_complete": len(missing_prov) == 0,
        "all_research_accepted_strict_rejected": all(info["quality_research_state"].startswith("research") or "usable" in info["quality_research_state"] for info in datasets_info.values()) and all(info["quality_strict_accepted"] is False for info in datasets_info.values()),
        "all_metrics_nonnegative_finite": all(metrics[k]["all_populations_finite_nonnegative"] and metrics[k]["relative_residual"] < 1e-6 for k in metrics),
    }
    summary = {
        "milestone": "AKD-89 A-E unified Hub research CR datasets with isolated high-Rydberg, no-new-DR, extended Ar II and combined factors",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "reference_conditions": {"te_eV": REFERENCE_TE, "ne_m3": REFERENCE_NE, "total_ar_m3": REFERENCE_TOTAL_AR},
        "datasets": datasets_info,
        "factor_separation_at_2eV": separation,
        "akd78_correspondence": {
            "AKD78_A_baseline_53state": "AKD-89 A (baseline, Hub rebuilt)",
            "AKD78_B_dense_ionization": "dense ionization overrides included as single-factor override in AKD-89 E only, not in B",
            "AKD78_C_FAC_state_resolved_RR": "upgraded to AKD-89 B high-Rydberg explicit cascade/reionization network (AKD-82)",
            "AKD78_D_RR_plus_dense_ionization_combined": "factor decomposition retained; AKD-89 E combines AKD-82 B + AKD-87 D + dense + AKD-88 repairs",
            "AKD78_E_missing_DR_high_rydberg_source_bound": "high-rate DR bound is not admitted as data; AKD-89 C explicitly contains zero new DR processes and AKD-85 leaves low-energy DR OPEN",
        },
        "merge_diagnostics": {"level_conflicts": level_conflicts[:20], "transition_conflicts": transition_conflicts[:20], "missing_provenance_rows": missing_prov[:20], "added_D_processes": added_d, "added_AKD88_processes": added_a88, "replaced_dense_processes": replaced_dense},
        "limitations": [
            "B is a research-candidate extended high-Rydberg network with a scenario-level reservoir; D is a research-candidate extended Ar II network; E is their combination plus dense ionization and repaired gap scenarios. None are production-admitted.",
            "C contains no new DR because AKD-85 found no low-energy resonance below 4.5 eV in the bounded probe; zero new DR is not a claim that physical DR is zero.",
            "E merges model-level AtomicKineticDataset objects from Hub-built B/D/dense/AKD-88 and assembles through the same Hub builder; provenance is inherited by process ID with priority dense override > AKD-88 > D > B.",
        ],
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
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
        "status": summary["status"], "checks": summary["checks"],
        "datasets": {k: {"levels": v["level_count"], "transitions": v["transition_count"], "kinetic": v["kinetic_process_count"], "fractions": v["metrics_at_2eV"]["fractions"], "visible": v["metrics_at_2eV"]["visible_NIR_300_900_line_sum_W_m2_sr"], "quality": v["quality_research_state"], "strict": v["quality_strict_accepted"]} for k, v in summary["datasets"].items()},
        "factor_separation_at_2eV": summary["factor_separation_at_2eV"],
        "merge_diagnostics": summary["merge_diagnostics"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
