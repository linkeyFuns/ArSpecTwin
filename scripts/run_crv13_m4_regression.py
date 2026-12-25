# ruff: noqa: E501
"""CR v1.3 M4-05 regression: recompute the original 12 conditions with M4 high-high CE models.

Models: C10 (n<=10 baseline), M4E15/M4E20 (explicit n<=15/n<=20 with HI_BASE<->HI_FG CE),
M4R15/M4R20 (statistical-weight reduced), plus M2E20/M2R20 for the isolated high-high CE effect.
The original 2 pp / 10 % convergence budget is unchanged.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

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

TRACKED = ROOT / "docs/CRV13_M4_REGRESSION_SUMMARY.json"
M4_ASSEMBLY = ROOT / "docs/CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json"
M2_ASSEMBLY = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
TEMPERATURES = (1.0, 1.5, 2.0)
DENSITIES = (1e16, 1e17, 1e18)
TOTAL = 1e18
KEY_CONDS = ("fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5")
FROZEN_BUDGET = {
    "charge_fraction_max_change_pp": 2.0,
    "visible_NIR_radiance_relative_change": 0.10,
    "main_nonweak_line_relative_change": 0.10,
    "key_line_ratio_relative_change": 0.10,
    "high_state_effective_rate_relative_change": 0.10,
}


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _all_conditions() -> list[dict[str, Any]]:
    fixed = [
        {"mode": "fixed_ne", "te_eV": te, "ne_m3": ne, "condition": f"fixed_Te{te:g}_ne{ne:.0e}"}
        for te in TEMPERATURES for ne in DENSITIES
    ]
    quasi = [{"mode": "quasineutral", "te_eV": te, "ne_m3": None, "condition": f"quasineutral_Te{te:g}"} for te in TEMPERATURES]
    return fixed + quasi


def _flux_totals(dataset: AtomicKineticDataset, result: dict[str, Any]) -> dict[str, float]:
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    pops = result["populations_m3"]
    te, ne = float(result["te_eV"]), float(result["ne_m3"])
    low_ids = {lv.level_id for lv in dataset.snapshot.levels if lv.level_id.startswith("ArI:T") and int(lv.level_id[-2:]) <= 15}
    high_ids = {lv.level_id for lv in dataset.snapshot.levels if lv.species == "ArI" and lv.level_id not in low_ids}
    totals = {"RR_total": 0.0, "RR_to_high": 0.0, "DR_total": 0.0, "TBR_total": 0.0, "TBR_to_high": 0.0, "ionization_total": 0.0, "high_reionization": 0.0, "low_ionization": 0.0, "ArII_ionization": 0.0}
    for proc in dataset.processes:
        coefficient = evaluate_kinetic_process(proc, te).per_second(ne)
        flux = coefficient * float(pops.get(proc.from_level_id, 0.0))
        if flux <= 0:
            continue
        frm_species, to_species = levels[proc.from_level_id].species, levels[proc.to_level_id].species
        if proc.kind == "recombination":
            mech = proc.recombination_mechanism
            if mech == "radiative" and frm_species == "ArII" and to_species == "ArI":
                totals["RR_total"] += flux
                if proc.to_level_id in high_ids:
                    totals["RR_to_high"] += flux
            elif mech == "dielectronic":
                totals["DR_total"] += flux
            elif mech == "three_body":
                totals["TBR_total"] += flux
                if proc.to_level_id in high_ids:
                    totals["TBR_to_high"] += flux
        elif proc.kind == "ionization":
            totals["ionization_total"] += flux
            if frm_species == "ArI":
                totals["high_reionization" if proc.from_level_id not in low_ids else "low_ionization"] += flux
            elif frm_species == "ArII":
                totals["ArII_ionization"] += flux
    totals["net_high_flux"] = totals["RR_to_high"] + totals["TBR_to_high"] - totals["high_reionization"]
    totals["gross_exchange"] = totals["RR_to_high"] + totals["TBR_to_high"] + totals["high_reionization"]
    return totals


def _snapshot(dataset: AtomicKineticDataset, result: dict[str, Any]) -> dict[str, Any]:
    pops, total = result["populations_m3"], float(result["total_ar_m3"])
    low_fractions = {
        "ground_T01": float(pops.get("ArI:T01", 0.0)) / total,
        "metastable_T02_T04": (float(pops.get("ArI:T02", 0.0)) + float(pops.get("ArI:T04", 0.0))) / total,
        "resonance_T03_T05": (float(pops.get("ArI:T03", 0.0)) + float(pops.get("ArI:T05", 0.0))) / total,
    }
    return {
        "fractions": result["fractions"], "low_state_population_fractions": low_fractions,
        "ne_m3": float(result["ne_m3"]),
        "visible_NIR_300_900_line_sum_W_m2_sr": float(result["visible_NIR_300_900_line_sum_W_m2_sr"]),
        "visible_line_radiances_W_m2_sr": result["visible_line_radiances_W_m2_sr"], "main_lines": result["main_lines"],
        "key_ratio_ArII_480p74_over_434p93": result.get("key_ratio_ArII_480p74_over_434p93"),
        "key_ratio_ArI_811p75_over_750p59": result.get("key_ratio_ArI_811p75_over_750p59"),
        "tagged_RR_cascade_survival": result["tagged_RR_cascade_survival"],
        "gross_and_net_diagnostics": result["gross_and_net_diagnostics"],
        "flux_budget": _flux_totals(dataset, result),
        "solution_acceptance": result.get("solution_acceptance"),
    }


def _rel_signed(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or a == 0:
        return None
    return float((b - a) / abs(a))


def _pair_row(prev: dict[str, Any], nxt: dict[str, Any], prev_name: str, next_name: str, cond: dict[str, Any]) -> dict[str, Any]:
    cmp = compare_cr_metrics(prev, nxt)
    prev_net = prev["flux_budget"]["net_high_flux"]
    next_net = nxt["flux_budget"]["net_high_flux"]
    gross = max(nxt["flux_budget"]["gross_exchange"], 1e-300)
    return {
        "condition": cond["condition"], "mode": cond["mode"], "te_eV": cond["te_eV"], "from": prev_name, "to": next_name,
        "criteria": cmp["criteria"], "all_criteria_met": cmp["all_criteria_met"],
        "charge_fraction_max_abs_change_pp": cmp["charge_fraction_max_change_pp"],
        "fraction_delta_signed_pp": {sp: cmp["fraction_delta"][sp] * 100.0 for sp in ("ArI", "ArII", "ArIII")},
        "visible_NIR_abs_relative_change": cmp["visible_NIR_relative_change"],
        "visible_NIR_signed_relative_change": _rel_signed(prev["visible_NIR_300_900_line_sum_W_m2_sr"], nxt["visible_NIR_300_900_line_sum_W_m2_sr"]),
        "main_nonweak_line_max_abs_relative_change": cmp["main_nonweak_line_max_relative_change"],
        "key_line_ratio_relative_changes": cmp["key_line_ratio_relative_changes"],
        "tagged_cascade_abs_relative_change": cmp["tagged_cascade_effective_rate_relative_change"],
        "net_high_effective_rate_abs_relative_change": cmp["net_high_effective_rate_relative_change"],
        "net_high_effective_rate_signed_relative_change": _rel_signed(
            prev["gross_and_net_diagnostics"].get("net_high_effective_recomb_k_m3_s"),
            nxt["gross_and_net_diagnostics"].get("net_high_effective_recomb_k_m3_s"),
        ),
        "net_high_flux_abs_delta_m-3_s-1": abs(next_net - prev_net),
        "net_high_flux_delta_over_gross_exchange": abs(next_net - prev_net) / gross,
        "prev_flux_budget_m-3_s-1": prev["flux_budget"], "next_flux_budget_m-3_s-1": nxt["flux_budget"],
        "prev_ne_m3": prev["ne_m3"], "next_ne_m3": nxt["ne_m3"],
        "ne_signed_relative_change": _rel_signed(prev["ne_m3"], nxt["ne_m3"]),
        "prev_low_state_population_fractions": prev["low_state_population_fractions"],
        "next_low_state_population_fractions": nxt["low_state_population_fractions"],
        "prev_main_lines": prev["main_lines"][:5], "next_main_lines": nxt["main_lines"][:5],
        "undefined_relative_changes": cmp["undefined_relative_changes"],
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m4_regression", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m4 = _read_json(M4_ASSEMBLY)
    m2 = _read_json(M2_ASSEMBLY)

    def ds_from(summary: dict[str, Any], key: str) -> AtomicKineticDataset:
        return AtomicKineticDataset.model_validate_json((ROOT / summary["models"][key]["dataset_path"]).read_text(encoding="utf-8"))

    models: dict[str, AtomicKineticDataset] = {
        "C10_n10_base": verify_model_dataset(get_model_entry(registry, "crv12_306state_C_n10")),
        "M4E15_hh_explicit": ds_from(m4, "M4E15_hh_explicit"),
        "M4E20_hh_explicit": ds_from(m4, "M4E20_hh_explicit"),
        "M4R15_hh_reduced": ds_from(m4, "M4R15_hh_reduced"),
        "M4R20_hh_reduced": ds_from(m4, "M4R20_hh_reduced"),
        "M2E20_ce11_explicit": ds_from(m2, "M2E20_ce11_explicit"),
        "M2R20_ce11_reduced": ds_from(m2, "M2R20_ce11_reduced"),
    }
    conditions = _all_conditions()
    results: dict[str, dict[str, dict[str, Any]]] = {}
    seconds: dict[str, float] = {}
    for name, ds in models.items():
        roles = state_roles_for_derived_dataset(base_entry, ds)
        t0 = time.perf_counter()
        per_condition = {}
        for cond in conditions:
            measured = solve_and_measure(ds, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL)
            per_condition[cond["condition"]] = _snapshot(ds, measured)
        results[name] = per_condition
        seconds[name] = time.perf_counter() - t0
        print(f"M4-05 solved {name} 12 conditions in {seconds[name]:.1f}s", flush=True)
    pair_specs = {
        "A_explicit_C10_to_M4E15": ("C10_n10_base", "M4E15_hh_explicit"),
        "B_explicit_M4E15_to_M4E20": ("M4E15_hh_explicit", "M4E20_hh_explicit"),
        "A_reduced_C10_to_M4R15": ("C10_n10_base", "M4R15_hh_reduced"),
        "B_reduced_M4R15_to_M4R20": ("M4R15_hh_reduced", "M4R20_hh_reduced"),
        "C_explicit_vs_reduced_n11_15": ("M4R15_hh_reduced", "M4E15_hh_explicit"),
        "C_explicit_vs_reduced_n11_20": ("M4R20_hh_reduced", "M4E20_hh_explicit"),
        "D_added_hh_ce_explicit_M2E20_to_M4E20": ("M2E20_ce11_explicit", "M4E20_hh_explicit"),
        "D_added_hh_ce_reduced_M2R20_to_M4R20": ("M2R20_ce11_reduced", "M4R20_hh_reduced"),
    }
    comparisons = {}
    for label, (a, b) in pair_specs.items():
        rows = [_pair_row(results[a][c["condition"]], results[b][c["condition"]], a, b, c) for c in conditions]
        comparisons[label] = rows
    per_cond = {label: {row["condition"]: row for row in rows} for label, rows in comparisons.items()}
    segments = {}
    for seg in ("A_explicit_C10_to_M4E15", "B_explicit_M4E15_to_M4E20", "A_reduced_C10_to_M4R15", "B_reduced_M4R15_to_M4R20"):
        rows = per_cond[seg]
        segments[seg] = {
            "passed_count": sum(1 for row in rows.values() if row["all_criteria_met"]),
            "passed_conditions": [c for c in rows if rows[c]["all_criteria_met"]],
            "failed_criteria_by_condition": {c: [k for k, ok in rows[c]["criteria"].items() if not ok] for c in rows if not rows[c]["all_criteria_met"]},
        }
    domains = {}
    for name, seg_a, seg_b in (("explicit_C10_M4E15_M4E20", "A_explicit_C10_to_M4E15", "B_explicit_M4E15_to_M4E20"), ("reduced_C10_M4R15_M4R20", "A_reduced_C10_to_M4R15", "B_reduced_M4R15_to_M4R20")):
        dom_rows = []
        for cond in conditions:
            c = cond["condition"]
            ok = bool(per_cond[seg_a][c]["all_criteria_met"] and per_cond[seg_b][c]["all_criteria_met"])
            dom_rows.append({"condition": c, "mode": cond["mode"], "te_eV": cond["te_eV"], "converged": ok, "failed_criteria": [f"{seg_a}:{k}" for k, v in per_cond[seg_a][c]["criteria"].items() if not v] + [f"{seg_b}:{k}" for k, v in per_cond[seg_b][c]["criteria"].items() if not v]})
        domains[name] = {"rows": dom_rows, "converged_count": sum(1 for r in dom_rows if r["converged"]), "converged_conditions": [r["condition"] for r in dom_rows if r["converged"]]}
    # quasineutral fixed-vs-feedback separation relative to C10
    quasi_feedback = {}
    quasi_conditions = [c for c in conditions if c["mode"] == "quasineutral"]
    for name in ("M4E15_hh_explicit", "M4E20_hh_explicit", "M4R15_hh_reduced", "M4R20_hh_reduced"):
        ds = models[name]
        roles = state_roles_for_derived_dataset(base_entry, ds)
        per = {}
        for cond in quasi_conditions:
            c = cond["condition"]
            base_ne = results["C10_n10_base"][c]["ne_m3"]
            fixed_measured = solve_and_measure(ds, roles=roles, mode="fixed_ne", te_eV=cond["te_eV"], ne_m3=base_ne, total_ar_m3=TOTAL)
            fixed_sel = _snapshot(ds, fixed_measured)
            base_sel = results["C10_n10_base"][c]
            own_sel = results[name][c]
            at_fixed = _pair_row(base_sel, fixed_sel, "C10_quasineutral", f"{name}_at_C10_ne", cond)
            feedback = _pair_row(fixed_sel, own_sel, f"{name}_at_C10_ne", f"{name}_own_quasineutral", cond)
            total_row = _pair_row(base_sel, own_sel, "C10_quasineutral", f"{name}_own_quasineutral", cond)
            per[c] = {
                "baseline_C10_ne_m3": base_ne, "model_own_ne_m3": own_sel["ne_m3"],
                "ne_signed_relative_change": _rel_signed(base_ne, own_sel["ne_m3"]),
                "atomic_dynamics_at_fixed_C10_ne": {k: at_fixed[k] for k in ("fraction_delta_signed_pp", "visible_NIR_signed_relative_change", "net_high_effective_rate_signed_relative_change")},
                "electron_density_feedback": {k: feedback[k] for k in ("fraction_delta_signed_pp", "visible_NIR_signed_relative_change", "net_high_effective_rate_signed_relative_change")},
                "total_change_vs_C10": {k: total_row[k] for k in ("fraction_delta_signed_pp", "visible_NIR_signed_relative_change", "net_high_effective_rate_signed_relative_change")},
            }
        quasi_feedback[name] = per
    model_counts = {name: {"levels": len(ds.snapshot.levels), "transitions": len(ds.snapshot.transitions), "processes": len(ds.processes)} for name, ds in models.items()}
    checks = {
        "budget_unchanged": dict(DEFAULT_CONVERGENCE_BUDGET) == FROZEN_BUDGET,
        "all_models_solved_12_conditions": all(len(results[n]) == 12 for n in models),
        "all_solver_acceptance_ok": all(row["solution_acceptance"]["full_matrix_residual_ok"] and row["solution_acceptance"]["nonnegative_ok"] and row["solution_acceptance"]["particle_number_conservation_ok"] for per in results.values() for row in per.values()),
        "all_quasineutral_acceptance_ok": all(row["solution_acceptance"]["charge_neutrality_ok"] for per in results.values() for row in per.values() if row["solution_acceptance"]["charge_neutrality_ok"] is not None),
        "input_hashes_recorded": bool(m4["fac_inputs"]["combined_input_sha256"]) and bool(m4["models"]["M4E20_hh_explicit"]["dataset_sha256"]),
        "two_segments_reported_separately": all(seg in segments for seg in ("A_explicit_C10_to_M4E15", "B_explicit_M4E15_to_M4E20", "A_reduced_C10_to_M4R15", "B_reduced_M4R15_to_M4R20")),
        "quasineutral_fixed_vs_feedback_separated": all(len(v) == 3 for v in quasi_feedback.values()),
    }
    summary = {
        "milestone": "CR v1.3 M4-05 regression with targeted high-high CE: original 12 conditions, A/B cutoff segments, explicit vs reduced, high-high CE effect",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model_id": "crv12_306state", "base_dataset_sha256": base_entry["dataset_sha256"],
        "budget_reference": dict(DEFAULT_CONVERGENCE_BUDGET),
        "input_assets": {
            "m4_assembly_input_sha256": m4["fac_inputs"]["combined_input_sha256"],
            "m4_models_sha256": {k: v["dataset_sha256"] for k, v in m4["models"].items()},
            "m4_hh_pairs_total": m4["pairs_total"],
            "ce_scope": "complete 11-group low-state CE plus targeted HI_BASE<->HI_FG high-high CE",
        },
        "model_counts": model_counts, "model_solve_seconds": seconds,
        "segments": segments, "domain_sequences": domains,
        "quasineutral_feedback_vs_C10": quasi_feedback,
        "comparisons": comparisons,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "M4-02 adds only the targeted HI_BASE<->HI_FG high-state CE class; HI_SPD<->HI_FG, HI_SPD internal and HI_FG internal channels remain uncomputed open boundaries.",
            "FAC CE and all models are theoretical research candidates; no experimental validation. Structural sensitivities are not confidence intervals.",
            "The n<=10 baseline C10 is the registered CR v1.2 sensitivity variant (unchanged data source).",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["comparisons"] = {
        label: [{**row, "prev_main_lines": row["prev_main_lines"][:(5 if row["condition"] in KEY_CONDS else 2)], "next_main_lines": row["next_main_lines"][:(5 if row["condition"] in KEY_CONDS else 2)]} for row in rows]
        for label, rows in summary["comparisons"].items()
    }
    tracked["tracked_summary_note"] = "main-line snippets trimmed to top 5 (key conditions) / top 2 (others); full lists in output_root/summary.json"
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    payload = {
        "run_id": summary["run_id"],
        "status": summary["status"],
        "checks": summary["checks"],
        "segment_pass_counts": {key: val["passed_count"] for key, val in summary["segments"].items()},
        "segment_passed_conditions": {key: val["passed_conditions"] for key, val in summary["segments"].items()},
        "domain_converged": {key: {"count": val["converged_count"], "conditions": val["converged_conditions"]} for key, val in summary["domain_sequences"].items()},
        "solve_seconds": summary["model_solve_seconds"],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
