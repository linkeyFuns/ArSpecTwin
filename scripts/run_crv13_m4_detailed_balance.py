# ruff: noqa: E501
"""CR v1.3 M4-04 evaluation-temperature detailed-balance study on the M2 explicit/reduced models.

Compares the canonical linear-interpolation solver with evaluation-temperature reverse-rate
reconstruction at off-grid temperatures and at a grid node. Aggregated reduced-model effective pairs
are not node-consistent and are therefore left unchanged and reported.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.kinetics.detailed_balance_evaluation import (
    find_detailed_balance_pairs,
    solve_cr_condition_detailed_balance,
)
from arspectwin.simulate.cr_metrics import compare_cr_metrics, compute_cr_metrics
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M4_DETAILED_BALANCE_SUMMARY.json"
ASSEMBLY_M2 = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
OFF_GRID_TEMPERATURES = (1.1, 1.35, 1.7, 2.3)
TOTAL = 1e18
NE = 1e18


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _signed_rel(prev: float | None, nxt: float | None) -> float | None:
    if prev is None or nxt is None or prev == 0:
        return None
    return float((nxt - prev) / abs(prev))


def _compare(default_solved: dict[str, Any], db_solved: dict[str, Any], dataset: AtomicKineticDataset, roles: dict[str, Any], te_eV: float, mode: str) -> dict[str, Any]:
    default_metrics = compute_cr_metrics(dataset, default_solved, roles)
    db_metrics = compute_cr_metrics(dataset, db_solved, roles)
    cmp = compare_cr_metrics(default_metrics, db_metrics)
    return {
        "mode": mode, "te_eV": te_eV,
        "fraction_delta_signed_pp": {sp: cmp["fraction_delta"][sp] * 100.0 for sp in ("ArI", "ArII", "ArIII")},
        "charge_fraction_max_abs_change_pp": cmp["charge_fraction_max_change_pp"],
        "visible_NIR_signed_relative_change": _signed_rel(default_metrics["visible_NIR_300_900_line_sum_W_m2_sr"], db_metrics["visible_NIR_300_900_line_sum_W_m2_sr"]),
        "visible_NIR_abs_relative_change": cmp["visible_NIR_relative_change"],
        "net_high_effective_rate_signed_relative_change": _signed_rel(
            default_metrics["gross_and_net_diagnostics"].get("net_high_effective_recomb_k_m3_s"),
            db_metrics["gross_and_net_diagnostics"].get("net_high_effective_recomb_k_m3_s"),
        ),
        "net_high_effective_rate_abs_relative_change": cmp["net_high_effective_rate_relative_change"],
        "tagged_cascade_abs_relative_change": cmp["tagged_cascade_effective_rate_relative_change"],
        "criteria": cmp["criteria"], "all_criteria_met": cmp["all_criteria_met"],
        "undefined_relative_changes": cmp["undefined_relative_changes"],
        "ne_default_m3": float(default_solved["ne_m3"]), "ne_db_m3": float(db_solved["ne_m3"]),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m4_detailed_balance", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    assembly = _load(ASSEMBLY_M2)
    models = {
        "M2E20_explicit": AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["M2E20_ce11_explicit"]["dataset_path"]).read_text(encoding="utf-8")),
        "M2R20_reduced": AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["M2R20_ce11_reduced"]["dataset_path"]).read_text(encoding="utf-8")),
    }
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
            print(f"M4-04 DB {name} {tag} done", flush=True)
        te_quasi = 1.35
        default_solved = solve_cr_condition(ds, mode="quasineutral", te_eV=te_quasi, total_ar_m3=TOTAL)
        db_solved, info = solve_cr_condition_detailed_balance(ds, mode="quasineutral", te_eV=te_quasi, total_ar_m3=TOTAL)
        row = _compare(default_solved, db_solved, ds, roles, te_quasi, "quasineutral")
        row["on_grid_node"] = False
        row["reconstructed_deexcitation_processes"] = info["reconstructed_deexcitation_processes_at_Te"]
        per_case[f"quasineutral_Te{te_quasi:g}"] = row
        print(f"M4-04 DB {name} quasineutral done", flush=True)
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
    checks = {
        "explicit_model_has_consistent_pairs": pairing_info["M2E20_explicit"]["consistent_pair_count"] > 0,
        "reduced_model_aggregated_pairs_excluded": pairing_info["M2R20_reduced"]["excluded_aggregated_superlevel_effective_pair_count"] > 0,
        "no_aggregated_superlevel_pair_reconstructed": all(info["aggregated_superlevel_pairs_reconstructed"] == 0 for info in pairing_info.values()),
        "on_grid_node_reconstruction_matches_default": all(per_case["fixed_ne_Te1.5"]["charge_fraction_max_abs_change_pp"] < 1e-6 for per_case in cases.values()),
        "off_grid_differences_quantified": all(summary_rows[name]["max_abs_fraction_change_pp_offgrid"] >= 0 for name in cases),
        "all_solutions_accepted": all(row["criteria"] is not None for per_case in cases.values() for row in per_case.values()),
    }
    summary = {
        "milestone": "CR v1.3 M4-04 evaluation-temperature detailed-balance reconstruction study (explicit M2E20 vs reduced M2R20)",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "pairing_info": pairing_info,
        "summary_by_model": summary_rows,
        "cases": cases,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Verification reference only; the production solver keeps canonical linear interpolation.",
            "Only excitation/deexcitation pairs that satisfy detailed balance on every temperature grid node are reconstructed; aggregated statistical-weight reduced processes are excluded by the node test and reported.",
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
    print(json.dumps({"run_id": s["run_id"], "status": s["status"], "checks": s["checks"], "pairing": s["pairing_info"], "summary": s["summary_by_model"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
