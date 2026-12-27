# ruff: noqa: E501
"""CR v1.3 M6-05 regression: re-run the 12 conditions with M6 unified models and compare to M5.

Models: C10_hh fair baseline, M5 corrected models, M6A repaired models, M6 unified models
(M6E15/M6E20/M6R15/M6R20). Reports fair cutoff A/B segments, domain sequences, M5->M6 changes,
repair-only vs new-CE-only marginal effects, incremental channel-group marginal impacts at key
conditions, and separates cancellation-amplified relative net-rate errors from absolute flux errors.
The original 2 pp / 10 % budget is unchanged.
"""

from __future__ import annotations

import argparse
import json
import re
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

TRACKED = ROOT / "docs/CRV13_M6_REGRESSION_SUMMARY.json"
M5_ASSEMBLY = ROOT / "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json"
M5_FAIR = ROOT / "docs/CRV13_M5_FAIR_CUTOFF_SUMMARY.json"
M6_REPAIR = ROOT / "docs/CRV13_M6_DEVIATION_REPAIR_SUMMARY.json"
M6_ASSEMBLY = ROOT / "docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json"
M4_REGRESSION = ROOT / "docs/CRV13_M4_REGRESSION_SUMMARY.json"
MARGINAL_KEY_CONDS = ("fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5")
FG_CONF_STRINGS = {"3p5.6f1", "3p5.7f1", "3p5.8f1", "3p5.9f1", "3p5.5g1", "3p5.6g1", "3p5.7g1", "3p5.8g1", "3p5.9g1", "3p5.6h1", "3p5.7h1", "3p5.7i1"}


def _state_class(level: Any) -> str:
    if level.species != "ArI":
        return str(level.species)
    conf = str(level.configuration)
    if "superlevel" in conf:
        return "SUPER"
    if level.level_id.startswith("ArI:T") and int(level.level_id[-2:]) <= 15:
        return "LOW"
    if conf in FG_CONF_STRINGS:
        return "FG"
    match = re.fullmatch(r"3p5\.(\d+)([spd])1", conf)
    if match and level.level_id.startswith("ArI:CRV13_"):
        return "SPD11" if int(match.group(1)) <= 15 else "SPD20"
    return "OTHER"


def _m6_process_group(process_id: str, levels: dict[str, Any]) -> str:
    if not process_id.startswith("crv13_m6_fac_"):
        return "base"
    pair = process_id.split(":", 1)[1]
    frm, to = pair.split("->", 1)
    c1, c2 = _state_class(levels[frm]), _state_class(levels[to])
    if {c1, c2} == {"SPD11", "SPD20"}:
        return "spd_cross"
    if c1 == "FG" and c2 == "FG":
        return "fg_internal"
    if (c1 == "FG" and c2 in ("SPD11", "SPD20")) or (c2 == "FG" and c1 in ("SPD11", "SPD20")):
        return "fgspd_selected"
    if c1 == "LOW" and c2 == "LOW":
        return "low_missing"
    return "other_new"


def _subset_new_model(base: AtomicKineticDataset, full: AtomicKineticDataset, allowed_groups: set[str], snapshot_suffix: str) -> AtomicKineticDataset:
    levels = {lv.level_id: lv for lv in full.snapshot.levels}
    payload = base.model_dump(mode="json")
    base_ids = {p["process_id"] for p in payload["processes"]}
    added = []
    for proc in full.processes:
        if proc.process_id in base_ids:
            continue
        if _m6_process_group(proc.process_id, levels) in allowed_groups:
            added.append(proc.model_dump(mode="json"))
    payload["processes"] = payload["processes"] + added
    payload["snapshot"]["snapshot_id"] = str(payload["snapshot"]["snapshot_id"]) + snapshot_suffix
    for src in full.snapshot.sources:
        if all(src.source_id != item["source_id"] for item in payload["snapshot"]["sources"]):
            payload["snapshot"]["sources"].append(src.model_dump(mode="json"))
    return AtomicKineticDataset.model_validate(payload)


def _gap_filtered_new_model(base: AtomicKineticDataset, full: AtomicKineticDataset, min_gap_eV: float, snapshot_suffix: str) -> AtomicKineticDataset:
    levels = {lv.level_id: lv for lv in full.snapshot.levels}
    payload = base.model_dump(mode="json")
    base_ids = {p["process_id"] for p in payload["processes"]}
    added = []
    for proc in full.processes:
        if proc.process_id in base_ids:
            continue
        if proc.process_id.startswith("crv13_m6_fac_"):
            gap = abs(float(levels[proc.to_level_id].energy_eV) - float(levels[proc.from_level_id].energy_eV))
            if gap < min_gap_eV:
                continue
        added.append(proc.model_dump(mode="json"))
    payload["processes"] = payload["processes"] + added
    payload["snapshot"]["snapshot_id"] = str(payload["snapshot"]["snapshot_id"]) + snapshot_suffix
    for src in full.snapshot.sources:
        if all(src.source_id != item["source_id"] for item in payload["snapshot"]["sources"]):
            payload["snapshot"]["sources"].append(src.model_dump(mode="json"))
    return AtomicKineticDataset.model_validate(payload)


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m6_regression", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m5 = _read_json(M5_ASSEMBLY)
    fair = _read_json(M5_FAIR)
    repair = _read_json(M6_REPAIR)
    m6 = _read_json(M6_ASSEMBLY)

    def ds(path: str) -> AtomicKineticDataset:
        return AtomicKineticDataset.model_validate_json((ROOT / path).read_text(encoding="utf-8"))

    models: dict[str, AtomicKineticDataset] = {
        "C10_n10_hh_fair": ds(fair["c10_hh_construction"]["dataset_path"]),
        "M5E15_hh_explicit": ds(m5["models"]["M5E15_hh_explicit"]["dataset_path"]),
        "M5E20_hh_explicit": ds(m5["models"]["M5E20_hh_explicit"]["dataset_path"]),
        "M5R15_hh_reduced": ds(m5["models"]["M5R15_hh_reduced"]["dataset_path"]),
        "M5R20_hh_reduced": ds(m5["models"]["M5R20_hh_reduced"]["dataset_path"]),
        "M6A_E20_hh_explicit": ds(repair["repaired_models"]["M6A_E20_hh_explicit"]["dataset_path"]),
        "M6A_R20_hh_reduced": ds(repair["repaired_models"]["M6A_R20_hh_reduced"]["dataset_path"]),
        "M6E15_unified_explicit": ds(m6["models"]["M6E15_unified_explicit"]["dataset_path"]),
        "M6E20_unified_explicit": ds(m6["models"]["M6E20_unified_explicit"]["dataset_path"]),
        "M6R15_unified_reduced": ds(m6["models"]["M6R15_unified_reduced"]["dataset_path"]),
        "M6R20_unified_reduced": ds(m6["models"]["M6R20_unified_reduced"]["dataset_path"]),
    }
    models["M6E20_gapcut_0p01"] = _gap_filtered_new_model(models["M6A_E20_hh_explicit"], models["M6E20_unified_explicit"], 0.01, "-gapcut-0p01")
    conditions = _all_conditions()
    results: dict[str, dict[str, dict[str, Any]]] = {}
    seconds: dict[str, float] = {}
    for name, dataset in models.items():
        roles = state_roles_for_derived_dataset(base_entry, dataset)
        t0 = time.perf_counter()
        per = {}
        for cond in conditions:
            measured = solve_and_measure(dataset, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL)
            per[cond["condition"]] = _snapshot(dataset, measured)
        results[name] = per
        seconds[name] = time.perf_counter() - t0
        print(f"M6-05 solved {name} 12 conditions in {seconds[name]:.1f}s", flush=True)
    pair_specs = {
        "fair_A_explicit_C10hh_to_M6E15": ("C10_n10_hh_fair", "M6E15_unified_explicit"),
        "fair_A_reduced_C10hh_to_M6R15": ("C10_n10_hh_fair", "M6R15_unified_reduced"),
        "fair_B_explicit_M6E15_to_M6E20": ("M6E15_unified_explicit", "M6E20_unified_explicit"),
        "fair_B_reduced_M6R15_to_M6R20": ("M6R15_unified_reduced", "M6R20_unified_reduced"),
        "M5_to_M6_explicit_M5E20_to_M6E20": ("M5E20_hh_explicit", "M6E20_unified_explicit"),
        "M5_to_M6_reduced_M5R20_to_M6R20": ("M5R20_hh_reduced", "M6R20_unified_reduced"),
        "M5_to_M6_explicit_M5E15_to_M6E15": ("M5E15_hh_explicit", "M6E15_unified_explicit"),
        "M5_to_M6_reduced_M5R15_to_M6R15": ("M5R15_hh_reduced", "M6R15_unified_reduced"),
        "repair_only_explicit_M5E20_to_M6A_E20": ("M5E20_hh_explicit", "M6A_E20_hh_explicit"),
        "repair_only_reduced_M5R20_to_M6A_R20": ("M5R20_hh_reduced", "M6A_R20_hh_reduced"),
        "new_ce_only_explicit_M6A_E20_to_M6E20": ("M6A_E20_hh_explicit", "M6E20_unified_explicit"),
        "new_ce_only_reduced_M6A_R20_to_M6R20": ("M6A_R20_hh_reduced", "M6R20_unified_reduced"),
        "near_degenerate_removed_M6A_E20_to_M6E20_gapcut_0p01": ("M6A_E20_hh_explicit", "M6E20_gapcut_0p01"),
        "near_degenerate_contribution_M6E20_gapcut_0p01_to_M6E20": ("M6E20_gapcut_0p01", "M6E20_unified_explicit"),
    }
    comparisons = {}
    for label, (a, b) in pair_specs.items():
        comparisons[label] = [_pair_row(results[a][c["condition"]], results[b][c["condition"]], a, b, c) for c in conditions]
    per_cond = {label: {row["condition"]: row for row in rows} for label, rows in comparisons.items()}
    segments = {}
    for seg in ("fair_A_explicit_C10hh_to_M6E15", "fair_A_reduced_C10hh_to_M6R15", "fair_B_explicit_M6E15_to_M6E20", "fair_B_reduced_M6R15_to_M6R20", "M5_to_M6_explicit_M5E20_to_M6E20", "M5_to_M6_reduced_M5R20_to_M6R20"):
        rows = per_cond[seg]
        segments[seg] = {
            "passed_count": sum(1 for row in rows.values() if row["all_criteria_met"]),
            "passed_conditions": [c for c in rows if rows[c]["all_criteria_met"]],
            "failed_criteria_by_condition": {c: [k for k, ok in rows[c]["criteria"].items() if not ok] for c in rows if not rows[c]["all_criteria_met"]},
        }
    domains = {}
    for name, seg_a, seg_b in (
        ("fair_explicit_C10hh_M6E15_M6E20", "fair_A_explicit_C10hh_to_M6E15", "fair_B_explicit_M6E15_to_M6E20"),
        ("fair_reduced_C10hh_M6R15_M6R20", "fair_A_reduced_C10hh_to_M6R15", "fair_B_reduced_M6R15_to_M6R20"),
    ):
        rows = []
        for cond in conditions:
            c = cond["condition"]
            ok = bool(per_cond[seg_a][c]["all_criteria_met"] and per_cond[seg_b][c]["all_criteria_met"])
            rows.append({
                "condition": c, "mode": cond["mode"], "te_eV": cond["te_eV"], "converged": ok,
                "failed_criteria": [f"{seg_a}:{k}" for k, v in per_cond[seg_a][c]["criteria"].items() if not v] + [f"{seg_b}:{k}" for k, v in per_cond[seg_b][c]["criteria"].items() if not v],
            })
        domains[name] = {"rows": rows, "converged_count": sum(1 for row in rows if row["converged"]), "converged_conditions": [row["condition"] for row in rows if row["converged"]]}
    # incremental channel-group marginal impact at key conditions (explicit n<=20)
    marginal_models = {
        "base_M6A_E20": models["M6A_E20_hh_explicit"],
        "plus_spd_cross": _subset_new_model(models["M6A_E20_hh_explicit"], models["M6E20_unified_explicit"], {"spd_cross"}, "-plus-spd-cross"),
        "plus_spd_cross_fg_internal": _subset_new_model(models["M6A_E20_hh_explicit"], models["M6E20_unified_explicit"], {"spd_cross", "fg_internal"}, "-plus-fg-internal"),
        "plus_spd_fg_fgspd": _subset_new_model(models["M6A_E20_hh_explicit"], models["M6E20_unified_explicit"], {"spd_cross", "fg_internal", "fgspd_selected"}, "-plus-fgspd"),
        "plus_all_m6E20": models["M6E20_unified_explicit"],
    }
    marginal_rows: dict[str, dict[str, Any]] = {}
    prev_snaps: dict[str, dict[str, Any]] = {}
    for stage_name, dataset in marginal_models.items():
        roles = state_roles_for_derived_dataset(base_entry, dataset)
        stage = {}
        curr_snaps: dict[str, dict[str, Any]] = {}
        for cond in conditions:
            if cond["condition"] not in MARGINAL_KEY_CONDS:
                continue
            measured = solve_and_measure(dataset, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL)
            snap = _snapshot(dataset, measured)
            curr_snaps[cond["condition"]] = snap
            vs_base = _pair_row(results["M6A_E20_hh_explicit"][cond["condition"]], snap, "M6A_E20", stage_name, cond)
            entry = {
                "charge_fraction_max_abs_change_pp_vs_base": vs_base["charge_fraction_max_abs_change_pp"],
                "fraction_delta_signed_pp_vs_base": vs_base["fraction_delta_signed_pp"],
                "visible_NIR_abs_relative_change_vs_base": vs_base["visible_NIR_abs_relative_change"],
                "net_high_flux_delta_over_gross_exchange_vs_base": vs_base["net_high_flux_delta_over_gross_exchange"],
                "net_high_effective_rate_abs_relative_change_vs_base": vs_base["net_high_effective_rate_abs_relative_change"],
                "all_criteria_met_vs_base": vs_base["all_criteria_met"],
            }
            if prev_snaps:
                inc = _pair_row(prev_snaps[cond["condition"]], snap, "previous_stage", stage_name, cond)
                entry["incremental_charge_fraction_max_abs_change_pp"] = inc["charge_fraction_max_abs_change_pp"]
                entry["incremental_fraction_delta_signed_pp"] = inc["fraction_delta_signed_pp"]
                entry["incremental_visible_NIR_abs_relative_change"] = inc["visible_NIR_abs_relative_change"]
            stage[cond["condition"]] = entry
        marginal_rows[stage_name] = stage
        prev_snaps = curr_snaps
    # relative vs absolute net flux diagnosis for M5->M6 and A segments
    diagnosis = {}
    for label in ("M5_to_M6_explicit_M5E20_to_M6E20", "M5_to_M6_reduced_M5R20_to_M6R20", "fair_A_explicit_C10hh_to_M6E15", "fair_A_reduced_C10hh_to_M6R15"):
        rows = []
        for cond in conditions:
            c = cond["condition"]
            row = per_cond[label][c]
            rel = row["net_high_effective_rate_abs_relative_change"]
            abs_g = row["net_high_flux_delta_over_gross_exchange"]
            rows.append({
                "condition": c,
                "net_high_effective_rate_abs_relative_change": rel,
                "net_high_flux_abs_delta_m-3_s-1": row["net_high_flux_abs_delta_m-3_s-1"],
                "net_high_flux_delta_over_gross_exchange": abs_g,
                "cancellation_amplified_flag": bool(rel is not None and rel > 0.10 and abs_g < 0.01),
                "criteria": row["criteria"], "all_criteria_met": row["all_criteria_met"],
            })
        diagnosis[label] = {"rows": rows, "cancellation_amplified_conditions": [r["condition"] for r in rows if r["cancellation_amplified_flag"]]}
    previous_reference = None
    if M4_REGRESSION.is_file():
        m4reg = _read_json(M4_REGRESSION)
        d_rows = m4reg.get("comparisons", {}).get("D_added_hh_ce_explicit_M2E20_to_M4E20", [])
        previous_reference = {
            "m4_hh_effect_key_conditions": {r["condition"]: {"fraction_delta_signed_pp": r["fraction_delta_signed_pp"], "charge_fraction_max_abs_change_pp": r["charge_fraction_max_abs_change_pp"]} for r in d_rows if r["condition"] in KEY_CONDS},
            "note": "M4 HH CE effect (M2E20->M4E20, frozen summary) compared with M6 new CE effect (M6A_E20->M6E20) for marginal-impact context.",
        }
    model_counts = {name: {"levels": len(dataset.snapshot.levels), "transitions": len(dataset.snapshot.transitions), "processes": len(dataset.processes)} for name, dataset in models.items()}
    near_sensitivity = {
        "gap_cut_eV": 0.01,
        "screened_model_process_count": model_counts["M6E20_gapcut_0p01"]["processes"],
        "full_model_process_count": model_counts["M6E20_unified_explicit"]["processes"],
        "key_conditions": {
            c: {
                "without_near_degenerate_ArI_pp": per_cond["near_degenerate_removed_M6A_E20_to_M6E20_gapcut_0p01"][c]["fraction_delta_signed_pp"]["ArI"],
                "near_degenerate_contribution_ArI_pp": per_cond["near_degenerate_contribution_M6E20_gapcut_0p01_to_M6E20"][c]["fraction_delta_signed_pp"]["ArI"],
                "full_new_ce_ArI_pp": per_cond["new_ce_only_explicit_M6A_E20_to_M6E20"][c]["fraction_delta_signed_pp"]["ArI"],
                "without_near_degenerate_mainline_change": per_cond["near_degenerate_removed_M6A_E20_to_M6E20_gapcut_0p01"][c]["main_nonweak_line_max_abs_relative_change"],
                "full_new_ce_mainline_change": per_cond["new_ce_only_explicit_M6A_E20_to_M6E20"][c]["main_nonweak_line_max_abs_relative_change"],
                "without_near_degenerate_all_criteria_met": per_cond["near_degenerate_removed_M6A_E20_to_M6E20_gapcut_0p01"][c]["all_criteria_met"],
                "full_new_ce_all_criteria_met": per_cond["new_ce_only_explicit_M6A_E20_to_M6E20"][c]["all_criteria_met"],
            }
            for c in KEY_CONDS
        },
        "note": "Sensitivity model removes new M6 CE pairs with model energy gap <0.01 eV (near-degenerate high-Rydberg opposite-parity channels); primary M6 model keeps all computed pairs.",
    }
    checks = {
        "budget_unchanged": dict(DEFAULT_CONVERGENCE_BUDGET) == FROZEN_BUDGET,
        "all_models_solved_12_conditions": all(len(results[name]) == 12 for name in models),
        "all_solver_acceptance_ok": all(row["solution_acceptance"]["full_matrix_residual_ok"] and row["solution_acceptance"]["nonnegative_ok"] and row["solution_acceptance"]["particle_number_conservation_ok"] for per in results.values() for row in per.values()),
        "all_quasineutral_acceptance_ok": all(row["solution_acceptance"]["charge_neutrality_ok"] for per in results.values() for row in per.values() if row["solution_acceptance"]["charge_neutrality_ok"] is not None),
        "two_segments_reported_separately": all(seg in segments for seg in ("fair_A_explicit_C10hh_to_M6E15", "fair_A_reduced_C10hh_to_M6R15", "fair_B_explicit_M6E15_to_M6E20", "fair_B_reduced_M6R15_to_M6R20")),
        "marginal_key_conditions_computed": all(stage for stage in marginal_rows.values()),
        "net_flux_cancellation_diagnosed": all(label in diagnosis for label in ("M5_to_M6_explicit_M5E20_to_M6E20", "M5_to_M6_reduced_M5R20_to_M6R20")),
        "near_degenerate_sensitivity_computed": near_sensitivity["screened_model_process_count"] < near_sensitivity["full_model_process_count"],
    }
    summary = {
        "milestone": "CR v1.3 M6-05 regression: 12 conditions with M6 unified models, fair cutoff segments, M5->M6 and marginal channel-group impacts",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model_id": "crv12_306state", "base_dataset_sha256": base_entry["dataset_sha256"],
        "budget_reference": dict(DEFAULT_CONVERGENCE_BUDGET),
        "m6_assembly_input_sha256": m6["fac_inputs"]["combined_input_sha256"],
        "m6_models_sha256": {k: v["dataset_sha256"] for k, v in m6["models"].items()},
        "model_counts": model_counts, "model_solve_seconds": seconds,
        "segments": segments, "domain_sequences": domains,
        "comparisons": comparisons,
        "marginal_channel_groups_key_conditions": marginal_rows,
        "relative_vs_absolute_net_flux_diagnosis": diagnosis,
        "near_degenerate_sensitivity": near_sensitivity,
        "previous_round_reference": previous_reference,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "M6 adds prioritized missing channels only; remaining missing channels (HI_SPD internal, remaining FG<->SPD configs, HI_FG within-config fine structure, etc.) are not computed and remain open boundaries.",
            "M6A ArII/ArIII repair derives deexcitation from excitation for 498 pairs; M6 unified models combine repair with new FAC channels. All are theoretical research candidates without experimental validation.",
            "The original 2 pp / 10 % convergence budget is unchanged; no threshold was adjusted to manufacture convergence.",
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
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "segment_pass_counts": {k: v["passed_count"] for k, v in summary["segments"].items()},
        "domain_counts": {k: v["converged_count"] for k, v in summary["domain_sequences"].items()},
        "marginal": summary["marginal_channel_groups_key_conditions"],
        "diagnosis": {k: {"cancellation_amplified_conditions": v["cancellation_amplified_conditions"]} for k, v in summary["relative_vs_absolute_net_flux_diagnosis"].items()},
        "key_rows": {label: [r for r in rows if r["condition"] == "fixed_Te1.5_ne1e+17"] for label, rows in summary["comparisons"].items() if label in ("M5_to_M6_explicit_M5E20_to_M6E20", "M5_to_M6_reduced_M5R20_to_M6R20", "fair_A_explicit_C10hh_to_M6E15", "fair_A_reduced_C10hh_to_M6R15")},
        "solve_seconds": summary["model_solve_seconds"],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
