# ruff: noqa: E501
"""CR v1.3 M7-05 regression: 12 conditions with M7 unified models, fair cutoff segments, M6->M7 comparisons, marginal channel-group impacts and net-flux diagnosis.

Models: M6 unified models (from frozen M6 summary), M7 unified models (M7E15/M7E20/M7R15/M7R20),
and M7C10 sliced directly from M7E20. The original 2 pp / 10 % budget is unchanged.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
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

TRACKED = ROOT / "docs/CRV13_M7_REGRESSION_SUMMARY.json"
M6_ASSEMBLY = ROOT / "docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json"
M7_ASSEMBLY = ROOT / "docs/CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json"
M7_CONTROL = ROOT / "docs/CRV13_M7_MODEL_CONTROL_SUMMARY.json"
MARGINAL_KEY_CONDS = ("fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5")
FG_CONF_STRINGS = {"3p5.6f1", "3p5.7f1", "3p5.8f1", "3p5.9f1", "3p5.5g1", "3p5.6g1", "3p5.7g1", "3p5.8g1", "3p5.9g1", "3p5.6h1", "3p5.7h1", "3p5.7i1"}
SPD_CONF_STRINGS = {f"3p5.{n}{ang}1" for n in range(11, 21) for ang in ("s", "p", "d")}


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


FG_NORM = {_norm(c) for c in FG_CONF_STRINGS}
SPD_NORM = {_norm(c) for c in SPD_CONF_STRINGS}


def _low_ids(levels: dict[str, Any]) -> set[str]:
    return {sid for sid, lv in levels.items() if lv.species == "ArI" and sid.startswith("ArI:T") and int(sid[-2:]) <= 15}


def _m7_process_group(proc: Any, levels: dict[str, Any], low_ids: set[str]) -> str:
    pid = proc.process_id
    if not pid.startswith("crv13_m7_fac_"):
        return "base"
    frm, to = proc.from_level_id, proc.to_level_id
    n1, n2 = _norm(str(levels[frm].configuration)), _norm(str(levels[to].configuration))
    if (frm in low_ids and to in low_ids) or ((frm in low_ids and n2 in FG_NORM) or (to in low_ids and n1 in FG_NORM)):
        return "low_gap"
    if n1 in SPD_NORM and n2 in SPD_NORM:
        return "spd_internal"
    if (n1 in FG_NORM and n2 in SPD_NORM) or (n2 in FG_NORM and n1 in SPD_NORM):
        return "fgspd"
    if n1 == n2 and n1 in FG_NORM:
        return "fg_same_config"
    return "other_m7"


def _repaired_process_ids(control: dict[str, Any]) -> set[str]:
    ids = set()
    for row in control["flipped_pair_repair"]["pairs"]:
        low, high = row["low_state"], row["high_state"]
        ids.add(f"crv13_m4_fac_excitation:{low}->{high}")
        ids.add(f"crv13_m4_fac_deexcitation:{high}->{low}")
    return ids


def _build_stage(base: AtomicKineticDataset, full: AtomicKineticDataset, repaired_ids: set[str], allowed: set[str], repair: bool, suffix: str) -> AtomicKineticDataset:
    levels = {lv.level_id: lv for lv in full.snapshot.levels}
    low_ids = _low_ids(levels)
    full_proc = {p.process_id: p for p in full.processes}
    processes = []
    for proc in base.processes:
        if repair and proc.process_id in repaired_ids and proc.process_id in full_proc:
            processes.append(full_proc[proc.process_id])
        else:
            processes.append(proc)
    base_ids = {p.process_id for p in base.processes}
    added = [proc for proc in full.processes if proc.process_id not in base_ids and _m7_process_group(proc, levels, low_ids) in allowed]
    sources = list(base.snapshot.sources)
    existing_source_ids = {src.source_id for src in sources}
    sources.extend(src for src in full.snapshot.sources if src.source_id not in existing_source_ids)
    snapshot = base.snapshot.model_copy(update={"snapshot_id": str(base.snapshot.snapshot_id) + suffix, "sources": sources})
    return base.model_copy(update={"snapshot": snapshot, "processes": processes + added})


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m7_regression", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m6 = _read_json(M6_ASSEMBLY)
    m7 = _read_json(M7_ASSEMBLY)
    control = _read_json(M7_CONTROL)

    def ds(mapping: dict[str, Any], key: str) -> AtomicKineticDataset:
        return AtomicKineticDataset.model_validate_json((ROOT / mapping["models"][key]["dataset_path"]).read_text(encoding="utf-8"))

    models: dict[str, AtomicKineticDataset] = {
        "M6E15_unified_explicit": ds(m6, "M6E15_unified_explicit"),
        "M6E20_unified_explicit": ds(m6, "M6E20_unified_explicit"),
        "M6R15_unified_reduced": ds(m6, "M6R15_unified_reduced"),
        "M6R20_unified_reduced": ds(m6, "M6R20_unified_reduced"),
        "M7C10_sliced": ds(m7, "M7C10_sliced"),
        "M7E15_unified_explicit": ds(m7, "M7E15_unified_explicit"),
        "M7E20_unified_explicit": ds(m7, "M7E20_unified_explicit"),
        "M7R15_unified_reduced": ds(m7, "M7R15_unified_reduced"),
        "M7R20_unified_reduced": ds(m7, "M7R20_unified_reduced"),
    }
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
        print(f"M7-05 solved {name} 12 conditions in {seconds[name]:.1f}s", flush=True)
    pair_specs = {
        "fair_A_explicit_M7C10_to_M7E15": ("M7C10_sliced", "M7E15_unified_explicit"),
        "fair_B_explicit_M7E15_to_M7E20": ("M7E15_unified_explicit", "M7E20_unified_explicit"),
        "fair_B_reduced_M7R15_to_M7R20": ("M7R15_unified_reduced", "M7R20_unified_reduced"),
        "M6_to_M7_explicit_M6E15_to_M7E15": ("M6E15_unified_explicit", "M7E15_unified_explicit"),
        "M6_to_M7_explicit_M6E20_to_M7E20": ("M6E20_unified_explicit", "M7E20_unified_explicit"),
        "M6_to_M7_reduced_M6R15_to_M7R15": ("M6R15_unified_reduced", "M7R15_unified_reduced"),
        "M6_to_M7_reduced_M6R20_to_M7R20": ("M6R20_unified_reduced", "M7R20_unified_reduced"),
    }
    comparisons = {}
    for label, (a, b) in pair_specs.items():
        comparisons[label] = [_pair_row(results[a][c["condition"]], results[b][c["condition"]], a, b, c) for c in conditions]
    per_cond = {label: {row["condition"]: row for row in rows} for label, rows in comparisons.items()}
    segments = {}
    for seg in pair_specs:
        rows = per_cond[seg]
        segments[seg] = {
            "passed_count": sum(1 for row in rows.values() if row["all_criteria_met"]),
            "passed_conditions": [c for c in rows if rows[c]["all_criteria_met"]],
            "failed_criteria_by_condition": {c: [k for k, ok in rows[c]["criteria"].items() if not ok] for c in rows if not rows[c]["all_criteria_met"]},
        }
    domains = {}
    for name, seg_a, seg_b in (("fair_explicit_M7C10_M7E15_M7E20", "fair_A_explicit_M7C10_to_M7E15", "fair_B_explicit_M7E15_to_M7E20"),):
        rows = []
        for cond in conditions:
            c = cond["condition"]
            ok = bool(per_cond[seg_a][c]["all_criteria_met"] and per_cond[seg_b][c]["all_criteria_met"])
            rows.append({
                "condition": c, "mode": cond["mode"], "te_eV": cond["te_eV"], "converged": ok,
                "failed_criteria": [f"{seg_a}:{k}" for k, v in per_cond[seg_a][c]["criteria"].items() if not v] + [f"{seg_b}:{k}" for k, v in per_cond[seg_b][c]["criteria"].items() if not v],
            })
        domains[name] = {"rows": rows, "converged_count": sum(1 for row in rows if row["converged"]), "converged_conditions": [row["condition"] for row in rows if row["converged"]]}
    repaired_ids = _repaired_process_ids(control)
    full_levels = {lv.level_id: lv for lv in models["M7E20_unified_explicit"].snapshot.levels}
    m6_ids = {q.process_id for q in models["M6E20_unified_explicit"].processes}
    m7_low_ids = _low_ids(full_levels)
    m7_new_groups = Counter(_m7_process_group(p, full_levels, m7_low_ids) for p in models["M7E20_unified_explicit"].processes if p.process_id not in m6_ids)
    marginal_models: dict[str, AtomicKineticDataset] = {
        "base_M6E20": models["M6E20_unified_explicit"],
        "plus_old38_repair": _build_stage(models["M6E20_unified_explicit"], models["M7E20_unified_explicit"], repaired_ids, set(), True, "-plus-old38-repair"),
        "plus_low_gap": _build_stage(models["M6E20_unified_explicit"], models["M7E20_unified_explicit"], repaired_ids, {"low_gap"}, True, "-plus-low-gap"),
        "plus_spd_internal": _build_stage(models["M6E20_unified_explicit"], models["M7E20_unified_explicit"], repaired_ids, {"low_gap", "spd_internal"}, True, "-plus-spd-internal"),
        "plus_fgspd": _build_stage(models["M6E20_unified_explicit"], models["M7E20_unified_explicit"], repaired_ids, {"low_gap", "spd_internal", "fgspd"}, True, "-plus-fgspd"),
        "plus_fg_same": _build_stage(models["M6E20_unified_explicit"], models["M7E20_unified_explicit"], repaired_ids, {"low_gap", "spd_internal", "fgspd", "fg_same_config"}, True, "-plus-fg-same"),
        "plus_all_M7E20": models["M7E20_unified_explicit"],
    }
    marginal_rows: dict[str, dict[str, Any]] = {}
    prev_snaps: dict[str, dict[str, Any]] = {}
    precomputed_snaps = {
        "base_M6E20": {c: results["M6E20_unified_explicit"][c] for c in MARGINAL_KEY_CONDS},
        "plus_all_M7E20": {c: results["M7E20_unified_explicit"][c] for c in MARGINAL_KEY_CONDS},
    }
    for stage_name, dataset in marginal_models.items():
        roles = None if stage_name in precomputed_snaps else state_roles_for_derived_dataset(base_entry, dataset)
        stage = {}
        curr_snaps: dict[str, dict[str, Any]] = {}
        for cond in conditions:
            if cond["condition"] not in MARGINAL_KEY_CONDS:
                continue
            if stage_name in precomputed_snaps:
                snap = precomputed_snaps[stage_name][cond["condition"]]
            else:
                assert roles is not None
                measured = solve_and_measure(dataset, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL)
                snap = _snapshot(dataset, measured)
            curr_snaps[cond["condition"]] = snap
            vs_base = _pair_row(results["M6E20_unified_explicit"][cond["condition"]], snap, "M6E20", stage_name, cond)
            entry = {
                "charge_fraction_max_abs_change_pp_vs_M6E20": vs_base["charge_fraction_max_abs_change_pp"],
                "fraction_delta_signed_pp_vs_M6E20": vs_base["fraction_delta_signed_pp"],
                "visible_NIR_abs_relative_change_vs_M6E20": vs_base["visible_NIR_abs_relative_change"],
                "net_high_flux_delta_over_gross_exchange_vs_M6E20": vs_base["net_high_flux_delta_over_gross_exchange"],
                "net_high_effective_rate_abs_relative_change_vs_M6E20": vs_base["net_high_effective_rate_abs_relative_change"],
                "all_criteria_met_vs_M6E20": vs_base["all_criteria_met"],
            }
            if prev_snaps:
                inc = _pair_row(prev_snaps[cond["condition"]], snap, "previous_stage", stage_name, cond)
                entry["incremental_charge_fraction_max_abs_change_pp"] = inc["charge_fraction_max_abs_change_pp"]
                entry["incremental_fraction_delta_signed_pp"] = inc["fraction_delta_signed_pp"]
                entry["incremental_visible_NIR_abs_relative_change"] = inc["visible_NIR_abs_relative_change"]
            stage[cond["condition"]] = entry
        marginal_rows[stage_name] = stage
        prev_snaps = curr_snaps
    diagnosis = {}
    for label in ("M6_to_M7_explicit_M6E20_to_M7E20", "M6_to_M7_reduced_M6R20_to_M7R20", "fair_A_explicit_M7C10_to_M7E15", "fair_B_explicit_M7E15_to_M7E20"):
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
    model_counts = {name: {"levels": len(dataset.snapshot.levels), "transitions": len(dataset.snapshot.transitions), "processes": len(dataset.processes)} for name, dataset in models.items()}
    checks = {
        "budget_unchanged": dict(DEFAULT_CONVERGENCE_BUDGET) == FROZEN_BUDGET,
        "all_models_solved_12_conditions": all(len(results[name]) == 12 for name in models),
        "all_solver_acceptance_ok": all(row["solution_acceptance"]["full_matrix_residual_ok"] and row["solution_acceptance"]["nonnegative_ok"] and row["solution_acceptance"]["particle_number_conservation_ok"] for per in results.values() for row in per.values()),
        "all_quasineutral_acceptance_ok": all(row["solution_acceptance"]["charge_neutrality_ok"] for per in results.values() for row in per.values() if row["solution_acceptance"]["charge_neutrality_ok"] is not None),
        "fair_segments_reported_separately": all(seg in segments for seg in ("fair_A_explicit_M7C10_to_M7E15", "fair_B_explicit_M7E15_to_M7E20", "fair_B_reduced_M7R15_to_M7R20")),
        "marginal_key_conditions_computed": all(stage for stage in marginal_rows.values()),
        "net_flux_cancellation_diagnosed": all(label in diagnosis for label in ("M6_to_M7_explicit_M6E20_to_M7E20", "M6_to_M7_reduced_M6R20_to_M7R20")),
        "all_m7_new_processes_classified": set(m7_new_groups) <= {"spd_internal", "fgspd", "fg_same_config", "low_gap", "other_m7"},
    }
    checks_ok = dict(checks)
    summary = {
        "milestone": "CR v1.3 M7-05 regression: 12 conditions with M7 unified models, fair cutoff segments, M6->M7 comparisons, marginal channel-group impacts and net-flux diagnosis",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model_id": "crv12_306state", "base_dataset_sha256": base_entry["dataset_sha256"],
        "budget_reference": dict(DEFAULT_CONVERGENCE_BUDGET),
        "m7_assembly_input_sha256": m7["fac_inputs"]["combined_input_sha256"],
        "m6_models_sha256": {k: v["dataset_sha256"] for k, v in m6["models"].items()},
        "m7_models_sha256": {k: v["dataset_sha256"] for k, v in m7["models"].items()},
        "model_counts": model_counts, "model_solve_seconds": seconds,
        "m7_new_process_group_counts": dict(m7_new_groups),
        "segments": segments, "domain_sequences": domains,
        "comparisons": comparisons,
        "marginal_channel_groups_key_conditions": marginal_rows,
        "relative_vs_absolute_net_flux_diagnosis": diagnosis,
        "checks": checks_ok,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks_ok.values()) else "CHECK",
        "limitations": [
            "M7 completion depends on the actual M7 FAC source coverage recorded in the M7 assembly summary; any missing or zero-rate blocks are reported there and are not fabricated.",
            "Fair A reduced segment is not reported because M7 has no reduced C10 model; reduced validation is covered by M7R15/M7R20 and the M7-04 reduction study.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["comparisons"] = {
        label: [{**row, "prev_main_lines": row["prev_main_lines"][:(5 if row["condition"] in KEY_CONDS else 2)], "next_main_lines": row["next_main_lines"][:(5 if row["condition"] in KEY_CONDS else 2)]} for row in rows]
        for label, rows in summary["comparisons"].items()
    }
    tracked["marginal_channel_groups_key_conditions"] = {
        stage: {cond: {k: v for k, v in entry.items() if k in ("charge_fraction_max_abs_change_pp_vs_M6E20", "fraction_delta_signed_pp_vs_M6E20", "visible_NIR_abs_relative_change_vs_M6E20", "net_high_effective_rate_abs_relative_change_vs_M6E20", "incremental_charge_fraction_max_abs_change_pp", "incremental_fraction_delta_signed_pp", "incremental_visible_NIR_abs_relative_change", "all_criteria_met_vs_M6E20")} for cond, entry in rows.items()}
        for stage, rows in summary["marginal_channel_groups_key_conditions"].items()
    }
    tracked["tracked_summary_note"] = "main-line snippets trimmed to top 5 (key conditions) / top 2 (others); marginal entries trimmed; full lists in output_root/summary.json"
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
        "key_rows": {label: [r for r in rows if r["condition"] == "fixed_Te1.5_ne1e+17"] for label, rows in summary["comparisons"].items() if label in ("M6_to_M7_explicit_M6E20_to_M7E20", "M6_to_M7_reduced_M6R20_to_M7R20", "fair_A_explicit_M7C10_to_M7E15", "fair_B_explicit_M7E15_to_M7E20")},
        "solve_seconds": summary["model_solve_seconds"],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
