# ruff: noqa: E501
"""CR v1.3 M3-04 same-source cutoff regression (n<=10, n<=15, n<=20; explicit and reduced).

Uses the M2 complete 11-group CE explicit/reduced models, recomputes the original 12
conditions with the unchanged 2 pp / 10 % convergence budget, reports the two extension
segments separately (A: n10->15, B: n15->20), compares same-cutoff explicit vs reduced
models (C) and new vs old physics-data replacement (D), and separates fixed-density from
self-consistent quasi-neutral electron-density feedback.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.simulate.cr_metrics import (
    DEFAULT_CONVERGENCE_BUDGET,
    compare_cr_metrics,
    solve_and_measure,
)
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
    verify_model_dataset,
)
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M3_REGRESSION_SUMMARY.json"
ASSEMBLY_M2 = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
ASSEMBLY_OLD = ROOT / "docs/CRV13_SPD_ASSEMBLY_SUMMARY.json"
TE_VALUES = (1.0, 1.5, 2.0)
NE_VALUES = (1e16, 1e17, 1e18)
TOTAL = 1e18
KEY_CONDITIONS = ("fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _conditions() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for te in TE_VALUES:
        for ne in NE_VALUES:
            rows.append({"mode": "fixed_ne", "te_eV": te, "ne_m3": ne, "condition": f"fixed_Te{te:g}_ne{ne:.0e}"})
    for te in TE_VALUES:
        rows.append({"mode": "quasineutral", "te_eV": te, "ne_m3": None, "condition": f"quasineutral_Te{te:g}"})
    return rows


def _flux_budget(dataset: AtomicKineticDataset, result: dict[str, Any]) -> dict[str, float]:
    """Absolute state-resolved flux budget (RR/DR/TBR/ionization) from the converged solution."""
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    pops = result["populations_m3"]
    te = float(result["te_eV"])
    ne = float(result["ne_m3"])
    low_ids = {lv.level_id for lv in dataset.snapshot.levels if lv.level_id.startswith("ArI:T") and int(lv.level_id[-2:]) <= 15}
    high_ids = {
        lv.level_id for lv in dataset.snapshot.levels
        if lv.species == "ArI" and lv.level_id not in low_ids
    }
    budget: dict[str, float] = {
        "RR_total": 0.0, "RR_to_high": 0.0, "DR_total": 0.0, "TBR_total": 0.0, "TBR_to_high": 0.0,
        "ionization_total": 0.0, "high_reionization": 0.0, "low_ionization": 0.0, "ArII_ionization": 0.0,
        "net_high_flux": 0.0, "gross_exchange": 0.0,
    }
    for proc in dataset.processes:
        rate_s = evaluate_kinetic_process(proc, te).per_second(ne)
        flux = rate_s * float(pops.get(proc.from_level_id, 0.0))
        if flux <= 0:
            continue
        frm_species = levels[proc.from_level_id].species
        to_species = levels[proc.to_level_id].species
        if proc.kind == "recombination":
            mech = proc.recombination_mechanism
            if mech == "radiative" and frm_species == "ArII" and to_species == "ArI":
                budget["RR_total"] += flux
                if proc.to_level_id in high_ids:
                    budget["RR_to_high"] += flux
            elif mech == "dielectronic":
                budget["DR_total"] += flux
            elif mech == "three_body":
                budget["TBR_total"] += flux
                if proc.to_level_id in high_ids:
                    budget["TBR_to_high"] += flux
        elif proc.kind == "ionization":
            budget["ionization_total"] += flux
            if frm_species == "ArI":
                if proc.from_level_id in low_ids:
                    budget["low_ionization"] += flux
                else:
                    budget["high_reionization"] += flux
            elif frm_species == "ArII":
                budget["ArII_ionization"] += flux
    budget["net_high_flux"] = budget["RR_to_high"] + budget["TBR_to_high"] - budget["high_reionization"]
    budget["gross_exchange"] = budget["RR_to_high"] + budget["TBR_to_high"] + budget["high_reionization"]
    return budget


def _select(dataset: AtomicKineticDataset, result: dict[str, Any]) -> dict[str, Any]:
    pops = result["populations_m3"]
    total = float(result["total_ar_m3"])

    def frac(sid: str) -> float:
        return float(pops.get(sid, 0.0)) / total

    low = {
        "ground_T01": frac("ArI:T01"),
        "metastable_T02_T04": frac("ArI:T02") + frac("ArI:T04"),
        "resonance_T03_T05": frac("ArI:T03") + frac("ArI:T05"),
    }
    budget = _flux_budget(dataset, result)
    return {
        "fractions": result["fractions"],
        "low_state_population_fractions": low,
        "ne_m3": float(result["ne_m3"]),
        "visible_NIR_300_900_line_sum_W_m2_sr": float(result["visible_NIR_300_900_line_sum_W_m2_sr"]),
        "visible_line_radiances_W_m2_sr": result["visible_line_radiances_W_m2_sr"],
        "main_lines": result["main_lines"],
        "key_ratio_ArII_480p74_over_434p93": result.get("key_ratio_ArII_480p74_over_434p93"),
        "key_ratio_ArI_811p75_over_750p59": result.get("key_ratio_ArI_811p75_over_750p59"),
        "tagged_RR_cascade_survival": result["tagged_RR_cascade_survival"],
        "gross_and_net_diagnostics": result["gross_and_net_diagnostics"],
        "flux_budget": budget,
        "high_state_population_fraction": result["high_state_population_fraction"],
        "solution_acceptance": result.get("solution_acceptance"),
        "relative_residual": result.get("full_matrix_normalized_residual", result.get("relative_residual")),
        "metric_status": result.get("metric_status"),
    }


def _signed_rel(prev: float | None, nxt: float | None) -> float | None:
    if prev is None or nxt is None:
        return None
    if not np.isfinite(prev) or not np.isfinite(nxt) or prev == 0.0:
        return None
    return float((nxt - prev) / abs(prev))


def _comparison(prev: dict[str, Any], nxt: dict[str, Any], prev_label: str, next_label: str, condition: str, mode: str, te_eV: float) -> dict[str, Any]:
    cmp = compare_cr_metrics(prev, nxt)
    prev_budget, next_budget = prev["flux_budget"], nxt["flux_budget"]
    gross = max(next_budget["gross_exchange"], 1e-300)
    abs_net = abs(next_budget["net_high_flux"] - prev_budget["net_high_flux"])
    prev_surv = prev["tagged_RR_cascade_survival"].get("total", {}).get("survival_probability")
    next_surv = nxt["tagged_RR_cascade_survival"].get("total", {}).get("survival_probability")
    signed_fraction_delta_pp = {sp: cmp["fraction_delta"][sp] * 100.0 for sp in ("ArI", "ArII", "ArIII")}
    key_lines = {}
    for name, key in (("ArII_480p74_over_434p93", "key_ratio_ArII_480p74_over_434p93"), ("ArI_811p75_over_750p59", "key_ratio_ArI_811p75_over_750p59")):
        key_lines[name] = {
            "prev": prev.get(key), "next": nxt.get(key),
            "signed_relative_change": _signed_rel(prev.get(key), nxt.get(key)),
            "abs_relative_change_used_by_criterion": cmp["key_line_ratio_relative_changes"].get(key),
        }
    main_line_rows = []
    for tid in sorted({row["transition_id"] for row in prev.get("main_lines", [])} | {row["transition_id"] for row in nxt.get("main_lines", [])}):
        p_val = prev["visible_line_radiances_W_m2_sr"].get(tid)
        n_val = nxt["visible_line_radiances_W_m2_sr"].get(tid)
        main_line_rows.append({
            "transition_id": tid, "prev_radiance": p_val, "next_radiance": n_val,
            "signed_relative_change": _signed_rel(p_val, n_val),
            "abs_relative_change_used_by_criterion": cmp["main_line_changes"].get(tid),
        })
    return {
        "condition": condition, "mode": mode, "te_eV": te_eV, "from": prev_label, "to": next_label,
        "criteria": cmp["criteria"], "all_criteria_met": cmp["all_criteria_met"], "all_defined": cmp["all_defined"],
        "undefined_relative_changes": cmp["undefined_relative_changes"],
        "fraction_delta_signed_pp": signed_fraction_delta_pp,
        "charge_fraction_max_abs_change_pp": cmp["charge_fraction_max_change_pp"],
        "visible_NIR_signed_relative_change": _signed_rel(prev["visible_NIR_300_900_line_sum_W_m2_sr"], nxt["visible_NIR_300_900_line_sum_W_m2_sr"]),
        "visible_NIR_abs_relative_change_used_by_criterion": cmp["visible_NIR_relative_change"],
        "main_nonweak_line_max_abs_relative_change": cmp["main_nonweak_line_max_relative_change"],
        "main_lines": main_line_rows[:12],
        "key_line_ratios": key_lines,
        "tagged_cascade_effective_rate_signed_relative_change": _signed_rel(
            prev["tagged_RR_cascade_survival"].get("total", {}).get("tagged_cascade_effective_recomb_k_m3_s"),
            nxt["tagged_RR_cascade_survival"].get("total", {}).get("tagged_cascade_effective_recomb_k_m3_s"),
        ),
        "tagged_cascade_abs_relative_change_used_by_criterion": cmp["tagged_cascade_effective_rate_relative_change"],
        "net_high_effective_rate_signed_relative_change": _signed_rel(
            prev["gross_and_net_diagnostics"].get("net_high_effective_recomb_k_m3_s"),
            nxt["gross_and_net_diagnostics"].get("net_high_effective_recomb_k_m3_s"),
        ),
        "net_high_effective_rate_abs_relative_change_used_by_criterion": cmp["net_high_effective_rate_relative_change"],
        "net_high_flux_abs_delta_m-3_s-1": abs_net,
        "net_high_flux_delta_over_gross_exchange": abs_net / gross,
        "prev_flux_budget_m-3_s-1": prev_budget, "next_flux_budget_m-3_s-1": next_budget,
        "prev_tagged_survival": prev_surv, "next_tagged_survival": next_surv,
        "prev_ne_m3": prev["ne_m3"], "next_ne_m3": nxt["ne_m3"],
        "ne_signed_relative_change": _signed_rel(prev["ne_m3"], nxt["ne_m3"]),
        "prev_low_state_population_fractions": prev["low_state_population_fractions"],
        "next_low_state_population_fractions": nxt["low_state_population_fractions"],
        "prev_key_ratio_values": {"ArII_480p74_over_434p93": prev.get("key_ratio_ArII_480p74_over_434p93"), "ArI_811p75_over_750p59": prev.get("key_ratio_ArI_811p75_over_750p59")},
        "next_key_ratio_values": {"ArII_480p74_over_434p93": nxt.get("key_ratio_ArII_480p74_over_434p93"), "ArI_811p75_over_750p59": nxt.get("key_ratio_ArI_811p75_over_750p59")},
    }


def _load_datasets(assembly_m2: dict[str, Any], assembly_old: dict[str, Any], registry: dict[str, Any], base_entry: dict[str, Any]) -> dict[str, AtomicKineticDataset]:
    def from_path(rel: str) -> AtomicKineticDataset:
        return AtomicKineticDataset.model_validate_json((ROOT / rel).read_text(encoding="utf-8"))

    models: dict[str, AtomicKineticDataset] = {
        "C10_n10_base": verify_model_dataset(get_model_entry(registry, "crv12_306state_C_n10")),
        "B306_old_baseline": verify_model_dataset(base_entry),
        "M2E15_explicit_n11_15": from_path(assembly_m2["models"]["M2E15_ce11_explicit"]["dataset_path"]),
        "M2E20_explicit_n11_20": from_path(assembly_m2["models"]["M2E20_ce11_explicit"]["dataset_path"]),
        "M2R15_reduced_n11_15": from_path(assembly_m2["models"]["M2R15_ce11_reduced"]["dataset_path"]),
        "M2R20_reduced_n11_20": from_path(assembly_m2["models"]["M2R20_ce11_reduced"]["dataset_path"]),
        "OldE20_explicit_5groupCE": from_path(assembly_old["models"]["E20_explicit_n11_20"]["dataset_path"]),
        "OldR20_reduced_5groupCE": from_path(assembly_old["models"]["R20_reduced_n11_20"]["dataset_path"]),
    }
    return models


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m3_regression", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    assembly_m2 = _load(ASSEMBLY_M2)
    assembly_old = _load(ASSEMBLY_OLD)
    models = _load_datasets(assembly_m2, assembly_old, registry, base_entry)
    roles = {name: state_roles_for_derived_dataset(base_entry, ds) for name, ds in models.items()}
    conditions = _conditions()
    results: dict[str, dict[str, dict[str, Any]]] = {}
    solve_seconds: dict[str, float] = {}
    for name, ds in models.items():
        t0 = time.perf_counter()
        per_condition = {}
        for cond in conditions:
            measured = solve_and_measure(ds, roles=roles[name], mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL)
            per_condition[cond["condition"]] = _select(ds, measured)
        results[name] = per_condition
        solve_seconds[name] = time.perf_counter() - t0
        print(f"M3-04 solved {name} 12 conditions in {solve_seconds[name]:.1f}s", flush=True)

    def pair_rows(a: str, b: str) -> list[dict[str, Any]]:
        rows = []
        for cond in conditions:
            c = cond["condition"]
            rows.append(_comparison(results[a][c], results[b][c], a, b, c, cond["mode"], cond["te_eV"]))
        return rows

    sequences = {
        "A_explicit_C10_to_M2E15": pair_rows("C10_n10_base", "M2E15_explicit_n11_15"),
        "B_explicit_M2E15_to_M2E20": pair_rows("M2E15_explicit_n11_15", "M2E20_explicit_n11_20"),
        "A_reduced_C10_to_M2R15": pair_rows("C10_n10_base", "M2R15_reduced_n11_15"),
        "B_reduced_M2R15_to_M2R20": pair_rows("M2R15_reduced_n11_15", "M2R20_reduced_n11_20"),
        "C_explicit_vs_reduced_n11_15": pair_rows("M2R15_reduced_n11_15", "M2E15_explicit_n11_15"),
        "C_explicit_vs_reduced_n11_20": pair_rows("M2R20_reduced_n11_20", "M2E20_explicit_n11_20"),
        "D_B306_to_M2R20_newdata": pair_rows("B306_old_baseline", "M2R20_reduced_n11_20"),
        "D_B306_to_M2E20_newdata": pair_rows("B306_old_baseline", "M2E20_explicit_n11_20"),
        "D_OldR20_to_M2R20_ce_update": pair_rows("OldR20_reduced_5groupCE", "M2R20_reduced_n11_20"),
        "D_OldE20_to_M2E20_ce_update": pair_rows("OldE20_explicit_5groupCE", "M2E20_explicit_n11_20"),
    }
    by_condition = {name: {row["condition"]: row for row in rows} for name, rows in sequences.items()}

    def segment_summary(segment: str) -> dict[str, Any]:
        row_map = by_condition[segment]
        return {
            "segment": segment,
            "passed_conditions": [c for c in row_map if row_map[c]["all_criteria_met"]],
            "passed_count": sum(1 for row in row_map.values() if row["all_criteria_met"]),
            "failed_criteria_by_condition": {
                c: [k for k, ok in row_map[c]["criteria"].items() if not ok]
                for c in row_map if not row_map[c]["all_criteria_met"]
            },
        }

    def domain_summary(name: str, seg_a: str, seg_b: str) -> dict[str, Any]:
        rows = []
        for cond in conditions:
            c = cond["condition"]
            ra, rb = by_condition[seg_a][c], by_condition[seg_b][c]
            rows.append({
                "condition": c, "mode": cond["mode"], "te_eV": cond["te_eV"],
                "converged": bool(ra["all_criteria_met"] and rb["all_criteria_met"]),
                "failed_criteria": [f"{seg_a}:{k}" for k, ok in ra["criteria"].items() if not ok] + [f"{seg_b}:{k}" for k, ok in rb["criteria"].items() if not ok],
            })
        return {"label": name, "rows": rows, "converged_conditions": [r["condition"] for r in rows if r["converged"]], "converged_count": sum(1 for r in rows if r["converged"])}

    domain_sequences = {
        "explicit_C10_M2E15_M2E20": domain_summary("same-source explicit n<=10 -> n<=15 -> n<=20", "A_explicit_C10_to_M2E15", "B_explicit_M2E15_to_M2E20"),
        "reduced_C10_M2R15_M2R20": domain_summary("same-source reduced n<=10 -> n<=15 -> n<=20", "A_reduced_C10_to_M2R15", "B_reduced_M2R15_to_M2R20"),
    }
    segments = {
        "A_explicit_C10_to_M2E15": segment_summary("A_explicit_C10_to_M2E15"),
        "B_explicit_M2E15_to_M2E20": segment_summary("B_explicit_M2E15_to_M2E20"),
        "A_reduced_C10_to_M2R15": segment_summary("A_reduced_C10_to_M2R15"),
        "B_reduced_M2R15_to_M2R20": segment_summary("B_reduced_M2R15_to_M2R20"),
    }
    # Quasineutral electron-density feedback separation relative to the n<=10 baseline (C10).
    quasineutral_feedback: dict[str, Any] = {}
    c10_quasi_ne = {cond["condition"]: results["C10_n10_base"][cond["condition"]]["ne_m3"] for cond in conditions if cond["mode"] == "quasineutral"}
    for name in ("M2E15_explicit_n11_15", "M2E20_explicit_n11_20", "M2R15_reduced_n11_15", "M2R20_reduced_n11_20"):
        per_condition = {}
        for cond in [item for item in conditions if item["mode"] == "quasineutral"]:
            c = cond["condition"]
            base_ne = c10_quasi_ne[c]
            ds = models[name]
            fixed = solve_and_measure(ds, roles=roles[name], mode="fixed_ne", te_eV=cond["te_eV"], ne_m3=base_ne, total_ar_m3=TOTAL)
            fixed_sel = _select(ds, fixed)
            own_sel = results[name][c]
            base_sel = results["C10_n10_base"][c]
            at_fixed = _comparison(base_sel, fixed_sel, "C10_quasineutral", f"{name}_at_C10_ne", c, "quasineutral", cond["te_eV"])
            feedback = _comparison(fixed_sel, own_sel, f"{name}_at_C10_ne", f"{name}_own_quasineutral", c, "quasineutral", cond["te_eV"])
            total = _comparison(base_sel, own_sel, "C10_quasineutral", f"{name}_own_quasineutral", c, "quasineutral", cond["te_eV"])
            per_condition[c] = {
                "baseline_C10_ne_m3": base_ne, "model_own_ne_m3": own_sel["ne_m3"],
                "ne_signed_relative_change": _signed_rel(base_ne, own_sel["ne_m3"]),
                "atomic_dynamics_at_fixed_C10_ne": {k: at_fixed[k] for k in ("fraction_delta_signed_pp", "visible_NIR_signed_relative_change", "net_high_effective_rate_signed_relative_change", "tagged_cascade_effective_rate_signed_relative_change")},
                "electron_density_feedback": {k: feedback[k] for k in ("fraction_delta_signed_pp", "visible_NIR_signed_relative_change", "net_high_effective_rate_signed_relative_change", "tagged_cascade_effective_rate_signed_relative_change")},
                "total_change_vs_C10": {k: total[k] for k in ("fraction_delta_signed_pp", "visible_NIR_signed_relative_change", "net_high_effective_rate_signed_relative_change", "tagged_cascade_effective_rate_signed_relative_change")},
                "total_criteria": total["criteria"],
            }
        quasineutral_feedback[name] = per_condition
    model_counts = {name: {"levels": len(ds.snapshot.levels), "transitions": len(ds.snapshot.transitions), "processes": len(ds.processes)} for name, ds in models.items()}
    checks = {
        "all_models_solved_all_12_conditions": all(len(results[name]) == 12 for name in models),
        "all_solver_acceptance_ok": all(
            row["solution_acceptance"]["full_matrix_residual_ok"] and row["solution_acceptance"]["nonnegative_ok"] and row["solution_acceptance"]["particle_number_conservation_ok"]
            for per in results.values() for row in per.values()
        ),
        "all_quasineutral_acceptance_ok": all(
            row["solution_acceptance"]["charge_neutrality_ok"] for per in results.values() for row in per.values() if row["solution_acceptance"]["charge_neutrality_ok"] is not None
        ),
        "budget_unchanged": dict(DEFAULT_CONVERGENCE_BUDGET) == {
            "charge_fraction_max_change_pp": 2.0,
            "visible_NIR_radiance_relative_change": 0.10,
            "main_nonweak_line_relative_change": 0.10,
            "key_line_ratio_relative_change": 0.10,
            "high_state_effective_rate_relative_change": 0.10,
        },
        "input_hashes_recorded": bool(assembly_m2["models"]["M2E20_ce11_explicit"]["dataset_sha256"]) and bool(assembly_m2["fac_inputs"]["combined_input_sha256"]),
        "two_segment_and_domain_results_present": all(k in segments for k in ("A_explicit_C10_to_M2E15", "B_explicit_M2E15_to_M2E20", "A_reduced_C10_to_M2R15", "B_reduced_M2R15_to_M2R20")),
        "quasineutral_fixed_vs_feedback_separated": all(len(v) == 3 for v in quasineutral_feedback.values()),
    }
    summary = {
        "milestone": "CR v1.3 M3-04 same-source cutoff regression with complete 11-group CE (explicit/reduced n<=10,15,20) and fixed-vs-feedback separation",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model_id": "crv12_306state", "base_dataset_sha256": base_entry["dataset_sha256"],
        "input_assets": {
            "m2_assembly_input_sha256": assembly_m2["fac_inputs"]["combined_input_sha256"],
            "m2_models_sha256": {k: v["dataset_sha256"] for k, v in assembly_m2["models"].items()},
            "m2_ce_pairs_total": assembly_m2["ce_pairs_total"],
        },
        "model_counts": model_counts, "model_solve_seconds": solve_seconds,
        "segments": segments,
        "domain_sequences": domain_sequences,
        "quasineutral_feedback_vs_C10": quasineutral_feedback,
        "budget_reference": dict(DEFAULT_CONVERGENCE_BUDGET),
        "comparisons": sequences,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "High-state-to-high-state CE remains open (M2-03): the regression includes the complete 11-group low-state CE subset only.",
            "FAC data are distorted-wave theoretical research candidates; no experimental validation. Sensitivities are structural, not confidence intervals.",
            "The n<=10 baseline model C10 is the registered CR v1.2 sensitivity variant (unchanged data source); new M2 data only apply to n=11-20 upper states.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    # Tracked summary keeps all criteria/scalars/flux budgets but trims the per-row main-line lists to stay below the 1 MB evidence limit.
    tracked = dict(summary)
    tracked["comparisons"] = {
        name: [
            {**row, "main_lines": row["main_lines"][:(8 if row["condition"] in KEY_CONDITIONS else 3)]}
            for row in rows
        ]
        for name, rows in summary["comparisons"].items()
    }
    tracked["tracked_summary_note"] = "main_lines trimmed to top 8 (key conditions) / top 3 (other conditions); full lists in output_root/summary.json"
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    s = run_study(args.run_id)
    print(json.dumps({
        "run_id": s["run_id"], "status": s["status"], "checks": s["checks"],
        "segments": {k: {"passed_count": v["passed_count"], "passed_conditions": v["passed_conditions"]} for k, v in s["segments"].items()},
        "domain_sequences": {k: {"converged_count": v["converged_count"], "converged_conditions": v["converged_conditions"]} for k, v in s["domain_sequences"].items()},
        "model_solve_seconds": s["model_solve_seconds"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
