# ruff: noqa: E501
"""CR v1.3 M4-03 control: add only the six formerly missing low-state CE groups on top of the old 5-group model.

Compares three explicit models (old 5-group E20, six-group-only control, unified 11-group M2E20)
and the corresponding statistical-weight reduced models over the original 12 conditions, so that
the missing-process effect (control - old) is separated from the CE-structure replacement effect
(unified - control).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_metrics import compare_cr_metrics, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
    verify_model_dataset,
)
from arspectwin.simulate.cr_superlevel_reduction import aggregate_bands_to_superlevels
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M4_CONTROL_SUMMARY.json"
ASSEMBLY_M2 = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
ASSEMBLY_OLD = ROOT / "docs/CRV13_SPD_ASSEMBLY_SUMMARY.json"
TE_VALUES = (1.0, 1.5, 2.0)
NE_VALUES = (1e16, 1e17, 1e18)
TOTAL = 1e18
SIX_GROUP_CONFIGS = {"3p53d1", "3p55p1", "3p55d1", "3p56d1", "3p54f1", "3p55f1"}
SUP_ALL = {"ArI:AKD98_S11_15_s", "ArI:AKD98_S11_15_p", "ArI:AKD98_S11_15_d", "ArI:AKD98_S16_20_s", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_d"}
KEY_CONDITIONS = ("fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _conditions() -> list[dict[str, Any]]:
    rows = []
    for te in TE_VALUES:
        for ne in NE_VALUES:
            rows.append({"mode": "fixed_ne", "te_eV": te, "ne_m3": ne, "condition": f"fixed_Te{te:g}_ne{ne:.0e}"})
    for te in TE_VALUES:
        rows.append({"mode": "quasineutral", "te_eV": te, "ne_m3": None, "condition": f"quasineutral_Te{te:g}"})
    return rows


def _build_sixgroup_control(old_e20: AtomicKineticDataset, m2_e20: AtomicKineticDataset) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    """Old five-group model + every M2 process missing from it, so unified - control is pure rate replacement."""
    level_cfg = {lv.level_id: _norm(lv.configuration) for lv in old_e20.snapshot.levels}
    old_keys = {(p.kind, p.from_level_id, p.to_level_id) for p in old_e20.processes}
    added = []
    added_six = 0
    added_other = 0
    for proc in m2_e20.processes:
        if (proc.kind, proc.from_level_id, proc.to_level_id) in old_keys:
            continue
        added.append(proc.model_dump(mode="json"))
        if level_cfg.get(proc.from_level_id) in SIX_GROUP_CONFIGS or level_cfg.get(proc.to_level_id) in SIX_GROUP_CONFIGS:
            added_six += 1
        else:
            added_other += 1
    payload = old_e20.model_dump(mode="json")
    payload["snapshot"]["snapshot_id"] = "crv13-m4-sixgroup-control-explicit-v1.0.0"
    payload["processes"] = [p.model_dump(mode="json") for p in old_e20.processes] + added
    sources = {s["source_id"] for s in payload["snapshot"]["sources"]}
    for src in m2_e20.snapshot.sources:
        if src.source_id not in sources:
            payload["snapshot"]["sources"].append(src.model_dump(mode="json"))
            sources.add(src.source_id)
    dataset = AtomicKineticDataset.model_validate(payload)
    meta = {
        "added_processes": len(added), "expected_added": 2 * 18200 + 2 * 31,
        "added_six_group_processes": added_six, "added_other_old_group_to_new_20p_processes": added_other,
        "old_process_count": len(old_e20.processes), "old_unique_pair_count": len(old_keys),
        "level_count": len(dataset.snapshot.levels), "process_count": len(dataset.processes),
    }
    return dataset, meta


def _select(result: dict[str, Any]) -> dict[str, Any]:
    pops = result["populations_m3"]
    total = float(result["total_ar_m3"])
    return {
        "fractions": result["fractions"],
        "low_state_population_fractions": {
            "ground_T01": float(pops.get("ArI:T01", 0.0)) / total,
            "metastable_T02_T04": (float(pops.get("ArI:T02", 0.0)) + float(pops.get("ArI:T04", 0.0))) / total,
        },
        "ne_m3": float(result["ne_m3"]),
        "visible_NIR_300_900_line_sum_W_m2_sr": float(result["visible_NIR_300_900_line_sum_W_m2_sr"]),
        "visible_line_radiances_W_m2_sr": result["visible_line_radiances_W_m2_sr"],
        "main_lines": result["main_lines"],
        "key_ratio_ArII_480p74_over_434p93": result.get("key_ratio_ArII_480p74_over_434p93"),
        "key_ratio_ArI_811p75_over_750p59": result.get("key_ratio_ArI_811p75_over_750p59"),
        "tagged_RR_cascade_survival": result["tagged_RR_cascade_survival"],
        "gross_and_net_diagnostics": result["gross_and_net_diagnostics"],
        "solution_acceptance": result.get("solution_acceptance"),
    }


def _signed_rel(prev: float | None, nxt: float | None) -> float | None:
    if prev is None or nxt is None or prev == 0:
        return None
    return float((nxt - prev) / abs(prev))


def _row(prev: dict[str, Any], nxt: dict[str, Any], prev_label: str, next_label: str, condition: str, mode: str, te_eV: float) -> dict[str, Any]:
    cmp = compare_cr_metrics(prev, nxt)
    prev_net = prev["gross_and_net_diagnostics"]["net_high_RR_plus_TBR_minus_reion_flux"]
    next_net = nxt["gross_and_net_diagnostics"]["net_high_RR_plus_TBR_minus_reion_flux"]
    exchange = nxt["gross_and_net_diagnostics"]["RR_total_minus_direct_flux"] + nxt["gross_and_net_diagnostics"]["TBR_flux"] + nxt["gross_and_net_diagnostics"]["high_reionization_flux"]
    return {
        "condition": condition, "mode": mode, "te_eV": te_eV, "from": prev_label, "to": next_label,
        "criteria": cmp["criteria"], "all_criteria_met": cmp["all_criteria_met"],
        "fraction_delta_signed_pp": {sp: cmp["fraction_delta"][sp] * 100.0 for sp in ("ArI", "ArII", "ArIII")},
        "charge_fraction_max_abs_change_pp": cmp["charge_fraction_max_change_pp"],
        "visible_NIR_signed_relative_change": _signed_rel(prev["visible_NIR_300_900_line_sum_W_m2_sr"], nxt["visible_NIR_300_900_line_sum_W_m2_sr"]),
        "visible_NIR_abs_relative_change": cmp["visible_NIR_relative_change"],
        "net_high_effective_rate_abs_relative_change": cmp["net_high_effective_rate_relative_change"],
        "tagged_cascade_abs_relative_change": cmp["tagged_cascade_effective_rate_relative_change"],
        "net_high_flux_abs_delta_m-3_s-1": abs(next_net - prev_net),
        "net_high_flux_delta_over_gross_exchange": abs(next_net - prev_net) / max(exchange, 1e-300),
        "prev_ne_m3": prev["ne_m3"], "next_ne_m3": nxt["ne_m3"],
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m4_control", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    base = verify_model_dataset(base_entry)
    assembly_m2 = _load(ASSEMBLY_M2)
    assembly_old = _load(ASSEMBLY_OLD)

    def from_path(rel: str) -> AtomicKineticDataset:
        return AtomicKineticDataset.model_validate_json((ROOT / rel).read_text(encoding="utf-8"))

    old_e20 = from_path(assembly_old["models"]["E20_explicit_n11_20"]["dataset_path"])
    m2_e20 = from_path(assembly_m2["models"]["M2E20_ce11_explicit"]["dataset_path"])
    old_r20 = from_path(assembly_old["models"]["R20_reduced_n11_20"]["dataset_path"])
    m2_r20 = from_path(assembly_m2["models"]["M2R20_ce11_reduced"]["dataset_path"])
    control_e20, control_meta = _build_sixgroup_control(old_e20, m2_e20)
    control_r20, control_r20_meta = aggregate_bands_to_superlevels(control_e20, base, snapshot_id="crv13-m4-sixgroup-control-reduced-v1.0.0", source_version="crv13-m4-sixgroup-control-2026-12-26", selected_super_ids=SUP_ALL)
    models = {
        "OldE20_5groupCE": old_e20,
        "ControlE20_sixgroupAdd": control_e20,
        "M2E20_unified11group": m2_e20,
        "OldR20_5groupCE": old_r20,
        "ControlR20_sixgroupAdd": control_r20,
        "M2R20_unified11group": m2_r20,
    }
    conditions = _conditions()
    results: dict[str, dict[str, dict[str, Any]]] = {}
    seconds: dict[str, float] = {}
    for name, ds in models.items():
        roles = state_roles_for_derived_dataset(base_entry, ds)
        t0 = time.perf_counter()
        per_condition = {}
        for cond in conditions:
            measured = solve_and_measure(ds, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL)
            per_condition[cond["condition"]] = _select(measured)
        results[name] = per_condition
        seconds[name] = time.perf_counter() - t0
        print(f"M4-03 solved {name} 12 conditions in {seconds[name]:.1f}s", flush=True)
    pairs = {
        "explicit_missing_process_effect_control_minus_old": ("OldE20_5groupCE", "ControlE20_sixgroupAdd"),
        "explicit_structure_replacement_effect_unified_minus_control": ("ControlE20_sixgroupAdd", "M2E20_unified11group"),
        "explicit_total_unified_minus_old": ("OldE20_5groupCE", "M2E20_unified11group"),
        "reduced_missing_process_effect_control_minus_old": ("OldR20_5groupCE", "ControlR20_sixgroupAdd"),
        "reduced_structure_replacement_effect_unified_minus_control": ("ControlR20_sixgroupAdd", "M2R20_unified11group"),
        "reduced_total_unified_minus_old": ("OldR20_5groupCE", "M2R20_unified11group"),
    }
    comparisons = {}
    for label, (a, b) in pairs.items():
        rows = []
        for cond in conditions:
            c = cond["condition"]
            rows.append(_row(results[a][c], results[b][c], a, b, c, cond["mode"], cond["te_eV"]))
        comparisons[label] = rows
    by_cond = {label: {row["condition"]: row for row in rows} for label, rows in comparisons.items()}
    key_summary = {}
    for label, rows in by_cond.items():
        key_summary[label] = {}
        for c in KEY_CONDITIONS:
            r = rows[c]
            key_summary[label][c] = {
                "fraction_delta_signed_pp": r["fraction_delta_signed_pp"],
                "charge_fraction_max_abs_change_pp": r["charge_fraction_max_abs_change_pp"],
                "visible_NIR_signed_relative_change": r["visible_NIR_signed_relative_change"],
                "visible_NIR_abs_relative_change": r["visible_NIR_abs_relative_change"],
                "net_high_effective_rate_abs_relative_change": r["net_high_effective_rate_abs_relative_change"],
                "net_high_flux_abs_delta_m-3_s-1": r["net_high_flux_abs_delta_m-3_s-1"],
                "net_high_flux_delta_over_gross_exchange": r["net_high_flux_delta_over_gross_exchange"],
                "all_criteria_met": r["all_criteria_met"],
            }
    model_counts = {name: {"levels": len(ds.snapshot.levels), "transitions": len(ds.snapshot.transitions), "processes": len(ds.processes)} for name, ds in models.items()}
    control_keys = {(p.kind, p.from_level_id, p.to_level_id) for p in control_e20.processes}
    unified_keys = {(p.kind, p.from_level_id, p.to_level_id) for p in m2_e20.processes}
    old_keys = {(p.kind, p.from_level_id, p.to_level_id) for p in old_e20.processes}
    checks = {
        "control_added_missing_processes_and_kept_old": control_meta["added_processes"] == control_meta["expected_added"] == 36462 and control_meta["added_six_group_processes"] == 36400 and control_meta["added_other_old_group_to_new_20p_processes"] == 62 and len(old_e20.processes) == 35825,
        "unified_minus_control_replaces_only_overlap": len(control_e20.processes) == len(m2_e20.processes) == 72287 and control_keys == unified_keys and len(control_keys & old_keys) == len(old_keys),
        "all_models_solved_12_conditions": all(len(results[n]) == 12 for n in models),
        "all_solver_acceptance_ok": all(row["solution_acceptance"]["full_matrix_residual_ok"] and row["solution_acceptance"]["nonnegative_ok"] and row["solution_acceptance"]["particle_number_conservation_ok"] for per in results.values() for row in per.values()),
        "both_effects_quantified": all(label in comparisons for label in ("explicit_missing_process_effect_control_minus_old", "explicit_structure_replacement_effect_unified_minus_control")),
    }
    summary = {
        "milestone": "CR v1.3 M4-03 control (old 5-group + all missing M2 processes) vs unified 11-group CE replacement (independent quantification of missing-process and structure-replacement effects)",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "model_counts": model_counts, "solve_seconds": seconds,
        "control_construction": {"six_group_configs": sorted(SIX_GROUP_CONFIGS), "explicit": control_meta, "reduced": control_r20_meta},
        "key_condition_summary": key_summary,
        "comparisons": comparisons,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Control model keeps the original 5-group CE processes unchanged and adds every M2 process missing from it: 36,400 six-group processes plus 62 processes (31 pairs) from old-group configurations to the new CRV13_20p_tj0_r2 state that the old 5-group model lacked. Unified minus control therefore replaces only overlapping process rates.",
            "All results are theoretical research candidates; structural sensitivities, not experimental validation or confidence intervals.",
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
    print(json.dumps({
        "run_id": s["run_id"], "status": s["status"], "checks": s["checks"],
        "model_counts": s["model_counts"],
        "key_summary": {k: {c: {"pp": round(v["charge_fraction_max_abs_change_pp"], 3), "ArI": round(v["fraction_delta_signed_pp"]["ArI"], 3), "vis": v["visible_NIR_abs_relative_change"], "netrate": v["net_high_effective_rate_abs_relative_change"]} for c, v in row.items()} for k, row in s["key_condition_summary"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
