# ruff: noqa: E501
"""CR v1.3 M7-01 model control: slice C10/E15 directly from full M6E20 and repair the inherited 38 reversed pairs.

- Identifies the 38 reversed energy-order HI_BASE<->HI_FG pairs inherited from the frozen M4/M5 models
  (from CRV13_M5_LEVEL_IDENTITY_SUMMARY flipped rows) and scales both excitation and deexcitation
  tables by (g_high/g_low)^2, which converts the old (g_low/g_high) prefactor to the correct
  (g_high/g_low) detailed-balance reconstruction.
- Slices C10 (non-CRV13 levels) and E15 (C10 + n=11-15 s/p/d CRV13 states) directly from the corrected
  full explicit model, guaranteeing byte-identical common levels/transitions/processes among cutoffs.
- Recomputes the 12 original conditions before/after the 38-pair repair for full E20 and E15.
"""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_metrics import DEFAULT_CONVERGENCE_BUDGET, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m4_regression import (
    FROZEN_BUDGET,
    KEY_CONDS,
    TOTAL,
    _all_conditions,
    _pair_row,
    _read_json,
    _snapshot,
)

TRACKED = ROOT / "docs/CRV13_M7_MODEL_CONTROL_SUMMARY.json"
M6_ASSEMBLY = ROOT / "docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json"
M5_IDENTITY = ROOT / "docs/CRV13_M5_LEVEL_IDENTITY_SUMMARY.json"


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _slice_model(full: AtomicKineticDataset, keep_level_ids: set[str], snapshot_id: str) -> AtomicKineticDataset:
    payload = full.model_dump(mode="json")
    payload["snapshot"]["snapshot_id"] = snapshot_id
    payload["snapshot"]["levels"] = [lv for lv in payload["snapshot"]["levels"] if lv["level_id"] in keep_level_ids]
    payload["snapshot"]["transitions"] = [
        tr for tr in payload["snapshot"]["transitions"]
        if tr["upper_level_id"] in keep_level_ids and tr["lower_level_id"] in keep_level_ids
    ]
    payload["processes"] = [
        proc for proc in payload["processes"]
        if proc["from_level_id"] in keep_level_ids and proc["to_level_id"] in keep_level_ids
    ]
    return AtomicKineticDataset.model_validate(payload)


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m7_model_control", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m6 = _read_json(M6_ASSEMBLY)
    m5id = _read_json(M5_IDENTITY)
    m6e20 = AtomicKineticDataset.model_validate_json((ROOT / m6["models"]["M6E20_unified_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    m6e15 = AtomicKineticDataset.model_validate_json((ROOT / m6["models"]["M6E15_unified_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    flipped_rows = m5id["flipped_non_positive_gap_blocks"]["rows"]
    flipped_pairs = sorted({(row["model_low_state"], row["model_high_state"]) for row in flipped_rows})
    levels = {lv.level_id: lv for lv in m6e20.snapshot.levels}
    if len(flipped_pairs) != 38 or len(flipped_rows) != 38:
        raise ValueError(f"expected 38 inherited flipped pairs, got {len(flipped_pairs)}/{len(flipped_rows)}")
    payload = m6e20.model_dump(mode="json")
    proc_by_id = {proc["process_id"]: proc for proc in payload["processes"]}
    pair_details = []
    repaired_count = 0
    for low_sid, high_sid in flipped_pairs:
        exc_id = f"crv13_m4_fac_excitation:{low_sid}->{high_sid}"
        deexc_id = f"crv13_m4_fac_deexcitation:{high_sid}->{low_sid}"
        exc = proc_by_id.get(exc_id)
        deexc = proc_by_id.get(deexc_id)
        if exc is None or deexc is None:
            raise ValueError(f"missing M4 HH process for flipped pair {low_sid}->{high_sid}")
        g_low, g_high = int(levels[low_sid].degeneracy), int(levels[high_sid].degeneracy)
        factor = (g_high / g_low) ** 2
        old_exc = np.asarray(exc["values"], dtype=np.float64)
        old_deexc = np.asarray(deexc["values"], dtype=np.float64)
        exc["values"] = [float(v * factor) for v in old_exc]
        deexc["values"] = [float(v * factor) for v in old_deexc]
        gap = float(levels[high_sid].energy_eV) - float(levels[low_sid].energy_eV)
        grid = np.asarray(exc["grid_eV"], dtype=np.float64)
        expected = (g_low / g_high) * np.exp(gap / grid) * old_exc
        parity_error = float(np.max(np.abs(old_deexc[expected > 0] - expected[expected > 0]) / expected[expected > 0])) if np.any(expected > 0) else 0.0
        pair_details.append({
            "low_state": low_sid, "high_state": high_sid, "low_degeneracy": g_low, "high_degeneracy": g_high,
            "gap_eV": gap, "scale_factor_g_high_over_g_low_squared": factor,
            "old_deexcitation_vs_old_expected_relative_error": parity_error,
            "old_max_excitation_rate_at_Te1p5_m3_s": float(old_exc[2]), "new_max_excitation_rate_at_Te1p5_m3_s": float(old_exc[2] * factor),
        })
        repaired_count += 1
    payload["snapshot"]["snapshot_id"] = str(payload["snapshot"]["snapshot_id"]) + "-m7-old38-flip-repaired-v1.0.0"
    m7e20 = AtomicKineticDataset.model_validate(payload)
    # slices from corrected full M7E20
    c10_ids = {lv.level_id for lv in m6e20.snapshot.levels if not lv.level_id.startswith("ArI:CRV13_")}
    e15_ids = {lv.level_id for lv in m6e20.snapshot.levels if not lv.level_id.startswith("ArI:CRV13_") or any(_norm(lv.configuration) == f"3p5{n}{ang}1" for n in range(11, 16) for ang in ("s", "p", "d"))}
    m7c10 = _slice_model(m7e20, c10_ids, "crv13-m7-c10-sliced-from-m7e20-v1.0.0")
    m7e15 = _slice_model(m7e20, e15_ids, "crv13-m7-e15-sliced-from-m7e20-v1.0.0")
    # common data verification
    def _ids(ds: AtomicKineticDataset) -> tuple[set[str], set[str], set[str]]:
        return {lv.level_id for lv in ds.snapshot.levels}, {p.process_id for p in ds.processes}, {t.transition_id for t in ds.snapshot.transitions}

    def _common_identical(parent: AtomicKineticDataset, child: AtomicKineticDataset) -> dict[str, Any]:
        pl, pp, pt = _ids(parent)
        cl, cp, ct = _ids(child)
        pproc = {p.process_id: p for p in parent.processes}
        cproc = {p.process_id: p for p in child.processes}
        ptr = {t.transition_id: t for t in parent.snapshot.transitions}
        ctr = {t.transition_id: t for t in child.snapshot.transitions}
        return {
            "levels_subset": cl <= pl, "processes_subset": cp <= pp, "transitions_subset": ct <= pt,
            "process_values_identical": all(tuple(float(v) for v in pproc[pid].values) == tuple(float(v) for v in cproc[pid].values) for pid in cp if pid in pproc),
            "transition_values_identical": all(float(ptr[tid].einstein_a_s) == float(ctr[tid].einstein_a_s) for tid in ct if tid in ptr),
            "level_count": len(cl), "process_count": len(cp), "transition_count": len(ct),
        }
    common_checks = {
        "C10_in_E15": _common_identical(m7e15, m7c10),
        "E15_in_E20": _common_identical(m7e20, m7e15),
        "C10_in_E20": _common_identical(m7e20, m7c10),
    }
    model_paths = {}
    for name, ds in (("M7E20_fliprepaired", m7e20), ("M7E15_fromM7E20", m7e15), ("M7C10_fromM7E20", m7c10)):
        path = out_dir / f"{name}_dataset.json"
        write_json(path, ds.model_dump(mode="json"))
        model_paths[name] = {"dataset_path": path.relative_to(ROOT).as_posix(), "level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions), "process_count": len(ds.processes)}
    # 12-condition before/after repair impact
    models = {"M6E20_unified_explicit": m6e20, "M7E20_fliprepaired": m7e20, "M6E15_unified_explicit": m6e15, "M7E15_fromM7E20": m7e15}
    conditions = _all_conditions()
    results: dict[str, dict[str, dict[str, Any]]] = {}
    seconds: dict[str, float] = {}
    for name, ds in models.items():
        roles = state_roles_for_derived_dataset(base_entry, ds)
        t0 = time.perf_counter()
        per = {}
        for cond in conditions:
            measured = solve_and_measure(ds, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL)
            per[cond["condition"]] = _snapshot(ds, measured)
        results[name] = per
        seconds[name] = time.perf_counter() - t0
        print(f"M7-01 solved {name} 12 conditions in {seconds[name]:.1f}s", flush=True)
    comparisons = {}
    for label, (a, b) in {
        "old38_repair_explicit_M6E20_to_M7E20": ("M6E20_unified_explicit", "M7E20_fliprepaired"),
        "old38_repair_explicit_M6E15_to_M7E15": ("M6E15_unified_explicit", "M7E15_fromM7E20"),
    }.items():
        comparisons[label] = [_pair_row(results[a][c["condition"]], results[b][c["condition"]], a, b, c) for c in conditions]
    per_cond = {label: {row["condition"]: row for row in rows} for label, rows in comparisons.items()}
    repair_summary = {}
    for label, rows in per_cond.items():
        repair_summary[label] = {
            "max_fraction_diff_pp_over_12": max(r["charge_fraction_max_abs_change_pp"] for r in rows.values()),
            "max_visible_abs_relative_change_over_12": max((r["visible_NIR_abs_relative_change"] or 0.0) for r in rows.values()),
            "max_net_high_rate_abs_relative_change_over_12": max((r["net_high_effective_rate_abs_relative_change"] or 0.0) for r in rows.values()),
            "key_conditions": {c: {"fraction_delta_signed_pp": rows[c]["fraction_delta_signed_pp"], "charge_fraction_max_abs_change_pp": rows[c]["charge_fraction_max_abs_change_pp"], "visible_NIR_abs_relative_change": rows[c]["visible_NIR_abs_relative_change"], "net_high_effective_rate_abs_relative_change": rows[c]["net_high_effective_rate_abs_relative_change"], "all_criteria_met": rows[c]["all_criteria_met"]} for c in KEY_CONDS},
            "passed_conditions_count": sum(1 for r in rows.values() if r["all_criteria_met"]),
        }
    checks = {
        "38_inherited_flipped_pairs_identified_and_repaired": repaired_count == 38 and len(flipped_rows) == 38,
        "slices_keep_all_common_data": all(item["levels_subset"] and item["processes_subset"] and item["transitions_subset"] and item["process_values_identical"] and item["transition_values_identical"] for item in common_checks.values()),
        "slice_level_counts": (model_paths["M7C10_fromM7E20"]["level_count"], model_paths["M7E15_fromM7E20"]["level_count"], model_paths["M7E20_fliprepaired"]["level_count"]) == (300, 430, 560),
        "budget_unchanged": dict(DEFAULT_CONVERGENCE_BUDGET) == FROZEN_BUDGET,
        "all_models_solved_12_conditions": all(len(results[n]) == 12 for n in models),
        "all_solver_acceptance_ok": all(row["solution_acceptance"]["full_matrix_residual_ok"] and row["solution_acceptance"]["nonnegative_ok"] and row["solution_acceptance"]["particle_number_conservation_ok"] for per in results.values() for row in per.values()),
    }
    summary = {
        "milestone": "CR v1.3 M7-01 model control: common-data-identical C10/E15 slices from M6E20 and 38 inherited reversed-pair repair impact",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model": "M6E20_unified_explicit", "base_model_sha256": m6["models"]["M6E20_unified_explicit"]["dataset_sha256"],
        "flipped_pair_repair": {"pair_count": repaired_count, "method": "multiply both excitation and deexcitation tables by (g_high/g_low)^2 to convert old (g_low/g_high) prefactor to correct (g_high/g_low) detailed-balance reconstruction", "pairs": pair_details},
        "common_data_checks": common_checks,
        "models": model_paths,
        "repair_impact": repair_summary,
        "comparisons": comparisons,
        "model_solve_seconds": seconds,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "The 38 inherited reversed pairs belong to frozen M4/M5 evidence; M7 repairs them in the M7 base models only and does not rewrite frozen M4/M5 summaries.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["comparisons"] = {label: [{**row, "prev_main_lines": row["prev_main_lines"][:3], "next_main_lines": row["next_main_lines"][:3]} for row in rows] for label, rows in summary["comparisons"].items()}
    tracked["tracked_summary_note"] = "comparison main-line snippets trimmed to top 3; full lists in output_root/summary.json"
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "flipped_pair_count": summary["flipped_pair_repair"]["pair_count"],
        "repair_impact": summary["repair_impact"],
        "common_data_checks": summary["common_data_checks"],
        "models": summary["models"], "solve_seconds": summary["model_solve_seconds"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
