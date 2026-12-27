# ruff: noqa: E501
"""CR v1.3 M6-04 ArII/ArIII detailed-balance deviation audit and high-flux repair.

Audits the 498 pre-existing ArII/ArIII excitation-deexcitation pairs of the M5 corrected models
whose tabulated rates deviate from node detailed balance, ranks them by actual collisional flux,
and builds M6A repaired models where deexcitation tables of all 498 deviating pairs are
reconstructed from their excitation tables by detailed balance on the temperature grid
(explicitly labelled theoretical consistency repair; source ids preserved, snapshot ids suffixed).
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.kinetics.detailed_balance_evaluation import find_detailed_balance_pairs
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.simulate.cr_metrics import compare_cr_metrics, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M6_DEVIATION_REPAIR_SUMMARY.json"
M5_ASSEMBLY = ROOT / "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json"
KEY_CONDITIONS = (("fixed_ne", 1.5, 1e17, "fixed_Te1.5_ne1e+17"), ("fixed_ne", 1.5, 1e18, "fixed_Te1.5_ne1e+18"), ("quasineutral", 1.5, None, "quasineutral_Te1.5"))
TOTAL = 1e18


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _excluded_pairs(dataset: AtomicKineticDataset) -> list[dict[str, Any]]:
    pairs, _info = find_detailed_balance_pairs(dataset)
    valid_deexc = {pair.deexcitation_process_id for pair in pairs}
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    exc = {p.process_id: p for p in dataset.processes if p.kind == "excitation"}
    deexc = {p.process_id: p for p in dataset.processes if p.kind == "deexcitation"}
    deexc_by_pair = {(p.from_level_id, p.to_level_id): p for p in deexc.values()}
    rows = []
    for proc in exc.values():
        low, high = proc.from_level_id, proc.to_level_id
        dproc = deexc_by_pair.get((high, low))
        if dproc is None or dproc.process_id in valid_deexc:
            continue
        if dproc.process_id.startswith("crv13_super_reduced"):
            continue
        gap = float(levels[high].energy_eV) - float(levels[low].energy_eV)
        g_low, g_up = int(levels[low].degeneracy), int(levels[high].degeneracy)
        grid = np.asarray(proc.grid_eV, dtype=np.float64)
        de_grid = np.asarray(dproc.grid_eV, dtype=np.float64)
        if grid.shape != de_grid.shape or not np.allclose(grid, de_grid, rtol=0.0, atol=1e-12):
            raise ValueError(f"grid mismatch for {proc.process_id}")
        k_exc = np.asarray(proc.values, dtype=np.float64)
        k_deexc = np.asarray(dproc.values, dtype=np.float64)
        expected = (g_low / g_up) * np.exp(gap / grid) * k_exc
        mask = expected > 0
        rel = float(np.max(np.abs(k_deexc[mask] - expected[mask]) / expected[mask])) if np.any(mask) else 0.0
        rows.append({
            "low": low, "high": high, "low_species": str(levels[low].species), "high_species": str(levels[high].species),
            "excitation_process_id": proc.process_id, "deexcitation_process_id": dproc.process_id,
            "gap_eV": gap, "low_degeneracy": g_low, "high_degeneracy": g_up,
            "node_max_relative_error": rel, "excitation_source": proc.source_id, "deexcitation_source": dproc.source_id,
            "excitation_unit": proc.unit, "deexcitation_unit": dproc.unit,
        })
    return rows


def _repair_model(dataset: AtomicKineticDataset, rows: list[dict[str, Any]]) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    payload = dataset.model_dump(mode="json")
    by_id = {proc["process_id"]: proc for proc in payload["processes"]}
    for row in rows:
        exc = by_id[row["excitation_process_id"]]
        de = by_id[row["deexcitation_process_id"]]
        grid = np.asarray(exc["grid_eV"], dtype=np.float64)
        values = (row["low_degeneracy"] / row["high_degeneracy"]) * np.exp(row["gap_eV"] / grid) * np.asarray(exc["values"], dtype=np.float64)
        de["values"] = [float(v) for v in values]
    payload["snapshot"]["snapshot_id"] = str(payload["snapshot"]["snapshot_id"]) + "-m6-db-repaired-v1.0.0"
    repaired = AtomicKineticDataset.model_validate(payload)
    pairs, info = find_detailed_balance_pairs(repaired)
    meta = {
        "repaired_pair_count": len(rows),
        "consistent_pair_count_after": len(pairs),
        "excluded_pair_count_after": info["excluded_pair_count"],
        "excluded_by_category_after": info["excluded_by_category"],
        "max_grid_relative_error_after": info["max_grid_relative_error_of_consistent_pairs"],
    }
    return repaired, meta


def _flux_ranking(dataset: AtomicKineticDataset, rows: list[dict[str, Any]], mode: str, te: float, ne: float | None) -> dict[str, Any]:
    solved = solve_cr_condition(dataset, mode=mode, te_eV=te, total_ar_m3=TOTAL, ne_m3=ne)
    pops = {sid: float(solved["population_array_m3"][idx]) for idx, sid in enumerate(solved["state_ids"])}
    te_val, ne_val = float(solved["te_eV"]), float(solved["ne_m3"])
    by_id = {p.process_id: p for p in dataset.processes}
    flux_rows = []
    for row in rows:
        de = by_id[row["deexcitation_process_id"]]
        ex = by_id[row["excitation_process_id"]]
        de_flux = evaluate_kinetic_process(de, te_val).per_second(ne_val) * pops.get(row["high"], 0.0)
        ex_flux = evaluate_kinetic_process(ex, te_val).per_second(ne_val) * pops.get(row["low"], 0.0)
        flux_rows.append({**row, "deexcitation_flux_m-3_s-1": de_flux, "excitation_flux_m-3_s-1": ex_flux, "pair_flux_sum": de_flux + ex_flux})
    flux_rows.sort(key=lambda item: -item["pair_flux_sum"])
    total_flux = sum(item["pair_flux_sum"] for item in flux_rows)
    cumulative = 0.0
    for rank, item in enumerate(flux_rows, start=1):
        cumulative += item["pair_flux_sum"]
        item["flux_rank"] = rank
        item["cumulative_flux_share"] = cumulative / max(total_flux, 1e-300)
    return {
        "mode": mode, "te_eV": te, "ne_m3": ne_val, "excluded_pair_count": len(rows),
        "total_excluded_pair_flux_m-3_s-1": total_flux,
        "top_15": flux_rows[:15],
        "top_1_flux_share": flux_rows[0]["cumulative_flux_share"] if flux_rows else None,
        "top_5_flux_share": flux_rows[4]["cumulative_flux_share"] if len(flux_rows) >= 5 else None,
        "top_10_flux_share": flux_rows[9]["cumulative_flux_share"] if len(flux_rows) >= 10 else None,
        "top_20_flux_share": flux_rows[19]["cumulative_flux_share"] if len(flux_rows) >= 20 else None,
    }


def _condition_compare(base: AtomicKineticDataset, repaired: AtomicKineticDataset, base_entry: dict[str, Any], mode: str, te: float, ne: float | None) -> dict[str, Any]:
    roles_base = state_roles_for_derived_dataset(base_entry, base)
    roles_rep = state_roles_for_derived_dataset(base_entry, repaired)
    m_base = solve_and_measure(base, roles=roles_base, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=TOTAL)
    m_rep = solve_and_measure(repaired, roles=roles_rep, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=TOTAL)
    cmp = compare_cr_metrics(m_base, m_rep)
    return {
        "mode": mode, "te_eV": te,
        "charge_fraction_max_abs_change_pp": cmp["charge_fraction_max_change_pp"],
        "fraction_delta_signed_pp": {sp: cmp["fraction_delta"][sp] * 100.0 for sp in ("ArI", "ArII", "ArIII")},
        "visible_NIR_abs_relative_change": cmp["visible_NIR_relative_change"],
        "main_nonweak_line_max_abs_relative_change": cmp["main_nonweak_line_max_relative_change"],
        "net_high_effective_rate_abs_relative_change": cmp["net_high_effective_rate_relative_change"],
        "tagged_cascade_abs_relative_change": cmp["tagged_cascade_effective_rate_relative_change"],
        "criteria": cmp["criteria"], "all_criteria_met": cmp["all_criteria_met"],
        "ne_base_m3": float(m_base["ne_m3"]), "ne_repaired_m3": float(m_rep["ne_m3"]),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m6_deviation_repair", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    assembly = _load(M5_ASSEMBLY)
    models = {
        "M5E20_hh_explicit": AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["M5E20_hh_explicit"]["dataset_path"]).read_text(encoding="utf-8")),
        "M5E15_hh_explicit": AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["M5E15_hh_explicit"]["dataset_path"]).read_text(encoding="utf-8")),
        "M5R20_hh_reduced": AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["M5R20_hh_reduced"]["dataset_path"]).read_text(encoding="utf-8")),
        "M5R15_hh_reduced": AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["M5R15_hh_reduced"]["dataset_path"]).read_text(encoding="utf-8")),
    }
    audit_by_model = {}
    repaired_models: dict[str, AtomicKineticDataset] = {}
    repaired_meta = {}
    for name, ds in models.items():
        rows = _excluded_pairs(ds)
        audit_by_model[name] = {
            "excluded_pair_count": len(rows),
            "species_pair_counts": dict(Counter(f"{r['low_species']}->{r['high_species']}" for r in rows)),
            "source_combinations": dict(Counter(f"{r['excitation_source']}|{r['deexcitation_source']}" for r in rows)),
            "node_max_relative_error_quantiles": [sorted(r["node_max_relative_error"] for r in rows)[int(q * (len(rows) - 1))] for q in (0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0)] if rows else [],
            "max_node_relative_error": max((r["node_max_relative_error"] for r in rows), default=0.0),
        }
        rep_ds, meta = _repair_model(ds, rows)
        repaired_models[name] = rep_ds
        repaired_meta[name] = meta
    out_paths = {}
    for name, ds in repaired_models.items():
        out_name = "M6A_" + name.replace("M5", "")
        path = out_dir / f"{out_name}_dataset.json"
        write_json(path, ds.model_dump(mode="json"))
        out_paths[out_name] = {"dataset_path": path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path), "level_count": len(ds.snapshot.levels), "process_count": len(ds.processes)}
    m5e20 = models["M5E20_hh_explicit"]
    flux_rankings = {}
    for mode, te, ne, label in KEY_CONDITIONS:
        flux_rankings[label] = _flux_ranking(m5e20, _excluded_pairs(m5e20), mode, te, ne)
    impact = {}
    for label_model, base_name in (("explicit", "M5E20_hh_explicit"), ("reduced", "M5R20_hh_reduced")):
        impact[label_model] = {}
        for mode, te, ne, label in KEY_CONDITIONS:
            impact[label_model][label] = _condition_compare(models[base_name], repaired_models[base_name], base_entry, mode, te, ne)
    checks = {
        "498_deviating_pairs_audited_in_m5e20": audit_by_model["M5E20_hh_explicit"]["excluded_pair_count"] == 498,
        "all_deviating_pairs_ar2_ar3_same_source": audit_by_model["M5E20_hh_explicit"]["species_pair_counts"] == {"ArII->ArII": 488, "ArIII->ArIII": 10} and set(audit_by_model["M5E20_hh_explicit"]["source_combinations"]) == {"openadas-adf04-ssh42|openadas-adf04-ssh42"},
        "repair_makes_all_498_node_consistent": all(meta["consistent_pair_count_after"] == base_consistent + 498 and meta["max_grid_relative_error_after"] < 1e-12 for base_consistent, meta in ((len(find_detailed_balance_pairs(models[name])[0]), repaired_meta[name]) for name in models)),
        "reduced_model_only_aggregated_excluded_after_repair": repaired_meta["M5R20_hh_reduced"]["excluded_pair_count_after"] == 606 and repaired_meta["M5R20_hh_reduced"]["excluded_by_category_after"] == {"aggregated_superlevel_effective": 606},
        "top_pair_dominates_excluded_flux": flux_rankings["fixed_Te1.5_ne1e+18"]["top_1_flux_share"] > 0.999,
        "repair_impact_quantified": all(label in impact for label in ("explicit", "reduced")),
    }
    summary = {
        "milestone": "CR v1.3 M6-04 ArII/ArIII detailed-balance deviation audit and M6A repaired model construction",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "repair_method": "For all pre-existing node-detailed-balance-deviating ArII/ArIII excitation/deexcitation pairs, the deexcitation table is reconstructed from the excitation table on the same temperature grid by k_deexc = (g_low/g_high) exp(gap/T) k_exc. Source ids are preserved, snapshot ids are suffixed '-m6-db-repaired-v1.0.0'; this is a transparent theoretical consistency repair, not new experimental data.",
        "input_models_sha256": {name: assembly["models"][name]["dataset_sha256"] for name in models},
        "audit_by_model": audit_by_model,
        "flux_ranking_by_condition": flux_rankings,
        "repaired_models_meta": repaired_meta,
        "repaired_models": out_paths,
        "repair_impact_vs_m5": impact,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "The repair enforces detailed balance by deriving deexcitation from the excitation table for deviating pairs; it changes source tabulated deexcitation values and is reported as a consistency-repaired research variant.",
            "Only pre-existing ArII/ArIII pairs were considered; aggregated reduced-model effective processes (606 pairs in M5R20) remain excluded from pairwise detailed balance by construction.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "audit_m5e20": {k: v for k, v in summary["audit_by_model"]["M5E20_hh_explicit"].items()},
        "repaired_meta": summary["repaired_models_meta"],
        "flux_top": {k: {"excluded_pairs": v["excluded_pair_count"], "top1_share": v["top_1_flux_share"], "top5_share": v["top_5_flux_share"], "top": v["top_15"][:3]} for k, v in summary["flux_ranking_by_condition"].items()},
        "repaired_models": summary["repaired_models"],
        "impact": summary["repair_impact_vs_m5"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
