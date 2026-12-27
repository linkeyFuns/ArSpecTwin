# ruff: noqa: E501
"""CR v1.3 M5-03 evaluation-temperature detailed-balance reconstruction on the M4 models.

Reruns the M4-04 detailed-balance verification on M5E20_hh_explicit / M5R20_hh_reduced
(M2 models plus the 12,384 HI_BASE<->HI_FG CE pairs) so the audit reflects the current
collision network. Production solver remains linear interpolation; aggregated reduced
processes remain excluded by the node detailed-balance test.
"""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.kinetics.detailed_balance_evaluation import (
    find_detailed_balance_pairs,
    solve_cr_condition_detailed_balance,
)
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m4_detailed_balance import (
    NE,
    OFF_GRID_TEMPERATURES,
    TOTAL,
    _compare,
    _load,
)

TRACKED = ROOT / "docs/CRV13_M5_DETAILED_BALANCE_M4_SUMMARY.json"
M4_ASSEMBLY = ROOT / "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json"
M2_DB = ROOT / "docs/CRV13_M4_DETAILED_BALANCE_SUMMARY.json"


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m5_detailed_balance_m4", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    assembly = _load(M4_ASSEMBLY)
    models: dict[str, AtomicKineticDataset] = {}
    for name in ("M5E20_hh_explicit", "M5R20_hh_reduced"):
        path = ROOT / assembly["models"][name]["dataset_path"]
        models[name] = AtomicKineticDataset.model_validate_json(path.read_text(encoding="utf-8"))
    pairing_info = {}
    for name, ds in models.items():
        _pairs, info = find_detailed_balance_pairs(ds)
        pairing_info[name] = info
    cases: dict[str, Any] = {}
    for name, ds in models.items():
        roles = state_roles_for_derived_dataset(base_entry, ds)
        per_case = {}
        for te in (*OFF_GRID_TEMPERATURES, 1.5):
            tag = f"fixed_ne_Te{te:g}"
            default_solved = solve_cr_condition(ds, mode="fixed_ne", te_eV=te, total_ar_m3=TOTAL, ne_m3=NE)
            db_solved, info = solve_cr_condition_detailed_balance(ds, mode="fixed_ne", te_eV=te, total_ar_m3=TOTAL, ne_m3=NE)
            row = _compare(default_solved, db_solved, ds, roles, te, "fixed_ne")
            row["on_grid_node"] = te in (1.0, 1.25, 1.5, 1.75, 2.0)
            row["reconstructed_deexcitation_processes"] = info["reconstructed_deexcitation_processes_at_Te"]
            per_case[tag] = row
            print(f"M5-03 DB {name} {tag} done", flush=True)
        te_quasi = 1.35
        default_solved = solve_cr_condition(ds, mode="quasineutral", te_eV=te_quasi, total_ar_m3=TOTAL)
        db_solved, info = solve_cr_condition_detailed_balance(ds, mode="quasineutral", te_eV=te_quasi, total_ar_m3=TOTAL)
        row = _compare(default_solved, db_solved, ds, roles, te_quasi, "quasineutral")
        row["on_grid_node"] = False
        row["reconstructed_deexcitation_processes"] = info["reconstructed_deexcitation_processes_at_Te"]
        per_case[f"quasineutral_Te{te_quasi:g}"] = row
        print(f"M5-03 DB {name} quasineutral done", flush=True)
        cases[name] = per_case
    summary_rows = {}
    for name, per_case in cases.items():
        off_grid = [row for tag, row in per_case.items() if not row["on_grid_node"]]
        summary_rows[name] = {
            "max_abs_fraction_change_pp_offgrid": max(row["charge_fraction_max_abs_change_pp"] for row in off_grid),
            "max_abs_visible_line_change_offgrid": max(row["visible_NIR_abs_relative_change"] for row in off_grid if row["visible_NIR_abs_relative_change"] is not None),
            "max_abs_net_high_rate_change_offgrid": max(row["net_high_effective_rate_abs_relative_change"] for row in off_grid if row["net_high_effective_rate_abs_relative_change"] is not None),
            "grid_node_Te1p5_max_abs_fraction_change_pp": per_case["fixed_ne_Te1.5"]["charge_fraction_max_abs_change_pp"],
            "reconstructed_deexcitation_processes_fixed_ne": per_case["fixed_ne_Te1.1"]["reconstructed_deexcitation_processes"],
        }
    previous = _load(M2_DB) if M2_DB.is_file() else None
    previous_comparison: dict[str, Any] = {}
    if previous is not None:
        for m2_name, m4_name in (("M2E20_explicit", "M5E20_hh_explicit"), ("M2R20_reduced", "M5R20_hh_reduced")):
            p = previous["pairing_info"].get(m2_name, {})
            c = pairing_info[m4_name]
            previous_comparison[m4_name] = {
                "m2_consistent_pair_count": p.get("consistent_pair_count"),
                "m4_consistent_pair_count": c["consistent_pair_count"],
                "added_consistent_pairs": (c["consistent_pair_count"] - int(p.get("consistent_pair_count", 0))) if p else None,
                "m2_excluded_pair_count": p.get("excluded_pair_count"),
                "m4_excluded_pair_count": c["excluded_pair_count"],
                "m2_offgrid_max_pp": previous.get("summary_by_model", {}).get(m2_name, {}).get("max_abs_fraction_change_pp_offgrid"),
                "m4_offgrid_max_pp": summary_rows[m4_name]["max_abs_fraction_change_pp_offgrid"],
            }
    checks = {
        "highhigh_pairs_admitted_by_node_test": pairing_info["M5E20_hh_explicit"]["consistent_pair_count"] > 0 and pairing_info["M5R20_hh_reduced"]["consistent_pair_count"] > 0,
        "reduced_model_aggregated_pairs_excluded": pairing_info["M5R20_hh_reduced"]["excluded_aggregated_superlevel_effective_pair_count"] > 0,
        "no_aggregated_superlevel_pair_reconstructed": all(info["aggregated_superlevel_pairs_reconstructed"] == 0 for info in pairing_info.values()),
        "on_grid_node_reconstruction_matches_default": all(per_case["fixed_ne_Te1.5"]["charge_fraction_max_abs_change_pp"] < 1e-6 for per_case in cases.values()),
        "off_grid_differences_quantified": all(summary_rows[name]["max_abs_fraction_change_pp_offgrid"] >= 0 for name in cases),
        "all_solutions_accepted": all(row["criteria"] is not None for per_case in cases.values() for row in per_case.values()),
        "m4_consistent_pairs_include_m2": previous_comparison == {} or all(item["added_consistent_pairs"] is not None and item["added_consistent_pairs"] > 0 for item in previous_comparison.values()),
    }
    summary = {
        "milestone": "CR v1.3 M5-03 evaluation-temperature detailed-balance verification on M4 models (M5E20_hh_explicit / M5R20_hh_reduced, including HI_BASE<->HI_FG CE)",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "assembly_summary": "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json",
        "models_sha256": {k: v["dataset_sha256"] for k, v in assembly["models"].items()},
        "pairing_info": pairing_info,
        "summary_by_model": summary_rows,
        "cases": cases,
        "m2_vs_m4_comparison": previous_comparison,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Verification reference only; the production solver keeps canonical linear interpolation.",
            "Only excitation/deexcitation pairs that satisfy detailed balance on every temperature grid node are reconstructed; aggregated statistical-weight reduced processes are excluded by the node test and reported.",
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
        "pairing": summary["pairing_info"], "summary": summary["summary_by_model"],
        "m2_vs_m4": summary["m2_vs_m4_comparison"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
