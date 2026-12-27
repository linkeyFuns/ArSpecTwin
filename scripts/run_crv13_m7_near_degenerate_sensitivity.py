# ruff: noqa: E501
"""CR v1.3 M7 near-degenerate sensitivity: remove M7 new CE pairs with model energy gap < 0.01 eV at key conditions.

Compares M6E20, full M7E20 and gap-cut M7E20_gapcut_0p01 (M7 new excitation/deexcitation
pairs with |gap| < 0.01 eV removed) at Te=1.5 eV ne=1e17, ne=1e18 and quasi-neutral.
The original 2 pp / 10 % budget is unchanged.
"""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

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

TRACKED = ROOT / "docs/CRV13_M7_NEAR_DEGENERATE_SENSITIVITY_SUMMARY.json"
M6_ASSEMBLY = ROOT / "docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json"
M7_ASSEMBLY = ROOT / "docs/CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json"
GAP_CUT_EV = 0.01


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m7_near_degenerate_sensitivity", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m6 = _read_json(M6_ASSEMBLY)
    m7 = _read_json(M7_ASSEMBLY)
    m6e20 = AtomicKineticDataset.model_validate_json((ROOT / m6["models"]["M6E20_unified_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    m7e20 = AtomicKineticDataset.model_validate_json((ROOT / m7["models"]["M7E20_unified_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    levels = {lv.level_id: lv for lv in m7e20.snapshot.levels}
    removed_ids: set[str] = set()
    removed_pairs: set[tuple[str, str]] = set()
    for proc in m7e20.processes:
        if not proc.process_id.startswith("crv13_m7_fac_"):
            continue
        gap = abs(float(levels[proc.to_level_id].energy_eV) - float(levels[proc.from_level_id].energy_eV))
        if gap < GAP_CUT_EV:
            removed_ids.add(proc.process_id)
            removed_pairs.add(tuple(sorted((proc.from_level_id, proc.to_level_id))))
    cut_processes = [p for p in m7e20.processes if p.process_id not in removed_ids]
    snapshot = m7e20.snapshot.model_copy(update={"snapshot_id": str(m7e20.snapshot.snapshot_id) + "-gapcut-0p01"})
    gapcut = m7e20.model_copy(update={"snapshot": snapshot, "processes": cut_processes})
    models = {"M6E20": m6e20, "M7E20_full": m7e20, "M7E20_gapcut_0p01": gapcut}
    conditions = [c for c in _all_conditions() if c["condition"] in KEY_CONDS]
    snaps: dict[str, dict[str, dict[str, Any]]] = {}
    seconds: dict[str, float] = {}
    for name, dataset in models.items():
        roles = state_roles_for_derived_dataset(base_entry, dataset)
        t0 = time.perf_counter()
        per = {}
        for cond in conditions:
            measured = solve_and_measure(dataset, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL)
            per[cond["condition"]] = _snapshot(dataset, measured)
        snaps[name] = per
        seconds[name] = time.perf_counter() - t0
        print(f"M7-NDS solved {name} key conditions in {seconds[name]:.1f}s", flush=True)
    rows: dict[str, dict[str, Any]] = {}
    for cond in conditions:
        c = cond["condition"]
        full_row = _pair_row(snaps["M6E20"][c], snaps["M7E20_full"][c], "M6E20", "M7E20_full", cond)
        cut_row = _pair_row(snaps["M6E20"][c], snaps["M7E20_gapcut_0p01"][c], "M6E20", "M7E20_gapcut_0p01", cond)
        rows[c] = {
            "full_M7E20_vs_M6E20": {
                "fraction_delta_signed_pp": full_row["fraction_delta_signed_pp"],
                "charge_fraction_max_abs_change_pp": full_row["charge_fraction_max_abs_change_pp"],
                "visible_NIR_abs_relative_change": full_row["visible_NIR_abs_relative_change"],
                "main_nonweak_line_max_abs_relative_change": full_row["main_nonweak_line_max_abs_relative_change"],
                "net_high_effective_rate_abs_relative_change": full_row["net_high_effective_rate_abs_relative_change"],
                "net_high_flux_delta_over_gross_exchange": full_row["net_high_flux_delta_over_gross_exchange"],
                "criteria": full_row["criteria"],
                "all_criteria_met": full_row["all_criteria_met"],
            },
            "gapcut_M7E20_vs_M6E20": {
                "fraction_delta_signed_pp": cut_row["fraction_delta_signed_pp"],
                "charge_fraction_max_abs_change_pp": cut_row["charge_fraction_max_abs_change_pp"],
                "visible_NIR_abs_relative_change": cut_row["visible_NIR_abs_relative_change"],
                "main_nonweak_line_max_abs_relative_change": cut_row["main_nonweak_line_max_abs_relative_change"],
                "net_high_effective_rate_abs_relative_change": cut_row["net_high_effective_rate_abs_relative_change"],
                "net_high_flux_delta_over_gross_exchange": cut_row["net_high_flux_delta_over_gross_exchange"],
                "criteria": cut_row["criteria"],
                "all_criteria_met": cut_row["all_criteria_met"],
            },
        }
    checks = {
        "budget_unchanged": dict(DEFAULT_CONVERGENCE_BUDGET) == FROZEN_BUDGET,
        "gapcut_model_process_count_reduced": len(cut_processes) < len(m7e20.processes) and len(removed_pairs) > 0,
        "all_key_conditions_solved": all(len(snaps[name]) == len(KEY_CONDS) for name in models),
        "sensitivity_quantified": all("gapcut_M7E20_vs_M6E20" in rows[c] for c in KEY_CONDS),
    }
    summary = {
        "milestone": "CR v1.3 M7 near-degenerate sensitivity: M6E20 vs full M7E20 vs gap-cut M7E20_gapcut_0p01 at key conditions",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "gap_cut_eV": GAP_CUT_EV,
        "model_counts": {name: {"levels": len(ds.snapshot.levels), "transitions": len(ds.snapshot.transitions), "processes": len(ds.processes)} for name, ds in models.items()},
        "removed_excitation_deexcitation_process_count": len(removed_ids),
        "removed_pair_count": len(removed_pairs),
        "model_solve_seconds": seconds,
        "key_conditions": rows,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "The gap-cut sensitivity model removes all M7 new excitation/deexcitation pairs whose model energy gap is < 0.01 eV (including near-degenerate s/p/d internal and FG same-config pairs); it is a sensitivity test, not the primary model.",
            "The high-precision comparison showed strong structure sensitivity for near-degenerate channels; near-degenerate rates are not claimed converged.",
            "The original 2 pp / 10 % budget is unchanged; no threshold is adjusted to manufacture convergence.",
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
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "model_counts": summary["model_counts"], "removed_pairs": summary["removed_pair_count"], "key_conditions": summary["key_conditions"], "solve_seconds": summary["model_solve_seconds"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
