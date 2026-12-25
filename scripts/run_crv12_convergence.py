# ruff: noqa: E501, E741
"""CR v1.2 corrected convergence: role-manifest high-state classification and unified core solver/metrics on the 306-state model."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from arspectwin.simulate.cr_metrics import compare_cr_metrics, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    get_model_entry,
    load_registry,
    model_state_roles,
    resolve_model_path,
    verify_model_dataset,
)

TRACKED_SUMMARY = Path("docs/CRV12_CONVERGENCE_SUMMARY.json")
TE_VALUES = (1.0, 1.5, 2.0)
NE_VALUES = (1e16, 1e17, 1e18)
TOTAL = 1e18


def _max_defined(values: Any) -> float | None:
    defined = [float(v) for v in values if v is not None]
    return max(defined) if defined else None


def _conditions() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for te in TE_VALUES:
        for ne in NE_VALUES:
            rows.append({"mode": "fixed_ne", "te_eV": te, "ne_m3": ne, "total_ar_m3": TOTAL, "condition": f"fixed_Te{te:g}_ne{ne:.0e}"})
    for te in TE_VALUES:
        rows.append({"mode": "quasineutral", "te_eV": te, "ne_m3": None, "total_ar_m3": TOTAL, "condition": f"quasineutral_Te{te:g}"})
    return rows


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    registry = load_registry()
    root = Path(__file__).resolve().parents[1]
    entry = get_model_entry(registry, "crv12_306state")
    variants = {
        "C_n10": get_model_entry(registry, "crv12_306state_C_n10"),
        "A_n15": get_model_entry(registry, "crv12_306state_A_n15"),
        "B_full306": entry,
    }
    loaded: dict[str, tuple[Any, dict[str, Any]]] = {}
    role_stats: dict[str, dict[str, Any]] = {}
    for name, variant_entry in variants.items():
        dataset = verify_model_dataset(variant_entry, root)
        roles = model_state_roles(variant_entry, dataset)
        loaded[name] = (dataset, roles)
        ar1_levels = [lv.level_id for lv in dataset.snapshot.levels if lv.species == "ArI"]
        low_ids = [sid for sid, role in roles.items() if role.value == "low_state"]
        exp_ids = [sid for sid, role in roles.items() if role.value == "explicit_high_rydberg"]
        sup_ids = [sid for sid, role in roles.items() if role.value == "high_rydberg_superlevel"]
        high_ids = exp_ids + sup_ids
        role_stats[name] = {
            "ar1_level_count": len(ar1_levels),
            "low_state_count": len(low_ids),
            "explicit_high_state_count": len(exp_ids),
            "high_superlevel_count": len(sup_ids),
            "covers_all_ar1": set(low_ids) | set(high_ids) == set(ar1_levels),
            "mutually_exclusive": len(set(low_ids)) + len(set(high_ids)) == len(ar1_levels),
            "explicit_high_includes_crv11_144": len([sid for sid in exp_ids if sid.startswith("ArI:CRV11_")]) == 144,
        }
    conditions = _conditions()
    results: dict[str, list[dict[str, Any]]] = {}
    for name, (dataset, roles) in loaded.items():
        rows = []
        for cond in conditions:
            measured = solve_and_measure(
                dataset, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"],
                ne_m3=cond["ne_m3"], total_ar_m3=cond["total_ar_m3"],
            )
            measured["condition"] = cond["condition"]
            rows.append(measured)
        results[name] = rows
        print(f"CRV12 convergence {name} done", flush=True)
    domain_rows: list[dict[str, Any]] = []
    for index, cond in enumerate(conditions):
        c_metrics, a_metrics, b_metrics = results["C_n10"][index], results["A_n15"][index], results["B_full306"][index]
        ext1 = compare_cr_metrics(c_metrics, a_metrics)
        ext2 = compare_cr_metrics(a_metrics, b_metrics)
        failed_criteria = [f"n10_to_n15:{name}" for name, ok in ext1["criteria"].items() if not ok] + [f"n15_to_n20:{name}" for name, ok in ext2["criteria"].items() if not ok]
        converged = bool(ext1["all_criteria_met"] and ext2["all_criteria_met"])
        if converged:
            blocker = "within_primary_domain"
        elif set(failed_criteria) <= {"n10_to_n15:net_high_effective_rate_change_le_10pct", "n15_to_n20:net_high_effective_rate_change_le_10pct"}:
            blocker = "net_high_rate_relative_amplification_with_small_charge_spectral_change"
        else:
            blocker = "true_highn_spd_superlevel_charge_coupling"
        abs_net = {}
        for tag, prev_m, next_m in (("n10_to_n15", c_metrics, a_metrics), ("n15_to_n20", a_metrics, b_metrics)):
            d_net = next_m["gross_and_net_diagnostics"]["net_high_RR_plus_TBR_minus_reion_flux"] - prev_m["gross_and_net_diagnostics"]["net_high_RR_plus_TBR_minus_reion_flux"]
            gross = max(float(next_m["channel_fluxes_m-3_s-1"].get("RR_to_high", 0.0)), 1e-300)
            abs_net[tag] = {"abs_net_flux_delta_m-3_s-1": abs(d_net), "gross_RR_high_flux": gross, "abs_net_delta_over_gross_RR_high": abs(d_net) / gross}
        domain_rows.append({
            "condition": cond["condition"], "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": b_metrics["ne_m3"], "total_ar_m3": TOTAL,
            "converged": converged, "converged_at_this_condition": converged, "blocker_class": blocker, "failed_criteria": failed_criteria,
            "charge_fraction_max_change_pp_n10_n15": ext1["charge_fraction_max_change_pp"], "charge_fraction_max_change_pp_n15_n20": ext2["charge_fraction_max_change_pp"],
            "visible_NIR_relative_change_n10_n15": ext1["visible_NIR_relative_change"], "visible_NIR_relative_change_n15_n20": ext2["visible_NIR_relative_change"],
            "main_line_max_rel_change_n10_n15": ext1["main_nonweak_line_max_relative_change"], "main_line_max_rel_change_n15_n20": ext2["main_nonweak_line_max_relative_change"],
            "key_ratio_max_rel_change_n10_n15": _max_defined(ext1["key_line_ratio_relative_changes"].values()), "key_ratio_max_rel_change_n15_n20": _max_defined(ext2["key_line_ratio_relative_changes"].values()),
            "tagged_cascade_rate_rel_change_n10_n15": ext1["tagged_cascade_effective_rate_relative_change"], "tagged_cascade_rate_rel_change_n15_n20": ext2["tagged_cascade_effective_rate_relative_change"],
            "net_high_rate_rel_change_n10_n15": ext1["net_high_effective_rate_relative_change"], "net_high_rate_rel_change_n15_n20": ext2["net_high_effective_rate_relative_change"],
            "abs_net_error_accounting": abs_net,
            "high_state_population_fraction_B": b_metrics["high_state_population_fraction"],
            "low_state_population_fraction_B": b_metrics["low_state_population_fraction"],
            "tagged_survival_probability_B": b_metrics["tagged_RR_cascade_survival"].get("total", {}).get("survival_probability"),
        })
    converged_conditions = [row["condition"] for row in domain_rows if row["converged"]]
    failed_conditions = [row["condition"] for row in domain_rows if not row["converged"]]
    checks = {
        "role_manifest_covers_all_ar1_all_variants": all(s["covers_all_ar1"] and s["mutually_exclusive"] for s in role_stats.values()),
        "all_conditions_nonnegative_and_conserved": all(results[v][i]["finite_nonnegative"] and results[v][i]["total_density_relative_error"] < 1e-10 for v in results for i in range(len(conditions))),
        "quasineutral_converged": all(results[v][i]["charge_neutrality_relative_error"] is not None and results[v][i]["charge_neutrality_relative_error"] < 1e-6 for v in results for i, cond in enumerate(conditions) if cond["mode"] == "quasineutral"),
        "core_solver_used": all(results[v][i].get("solver_path") for v in results for i in range(len(conditions))),
        "role_manifest_high_states_include_explicit_144": role_stats["B_full306"]["explicit_high_includes_crv11_144"],
    }
    summary = {
        "milestone": "CR v1.2 corrected 12-condition convergence with explicit state-role classification and unified core solver/metrics",
        "date": "2026-12-25", "run_id": run_id, "research_only": True, "production_admission": False,
        "elapsed_s": time.perf_counter() - started,
        "model_identity": {"model_id": "crv12_306state", "asset_id": entry.get("asset_id"), "dataset_path": (resolve_model_path(entry, root).relative_to(root).as_posix() if resolve_model_path(entry, root).is_relative_to(root) else str(resolve_model_path(entry, root))), "dataset_sha256": entry["dataset_sha256"]},
        "key_line_registry": __import__("arspectwin.spectra.cr_observables", fromlist=["KEY_LINES"]).KEY_LINES,
        "converged_condition_count": len(converged_conditions), "converged_conditions": converged_conditions, "failed_conditions": failed_conditions,
        "role_manifest_statistics": role_stats,
        "domain_rows": domain_rows, "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "note": "Corrects prior 306-state convergence that omitted ArI:CRV11_* explicit states from high-state flux and tagged RR survival classification. Prior 6/12 remains historical.",
    }
    out_path = root / TRACKED_SUMMARY
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "status": summary["status"], "checks": summary["checks"],
        "converged_condition_count": summary["converged_condition_count"],
        "converged_conditions": summary["converged_conditions"], "failed_conditions": summary["failed_conditions"],
        "rows": [{k: row[k] for k in ("condition", "converged", "blocker_class", "failed_criteria", "tagged_survival_probability_B")} for row in summary["domain_rows"]],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
