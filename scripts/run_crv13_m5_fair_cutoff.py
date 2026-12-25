# ruff: noqa: E501
"""CR v1.3 M5-01 fair cutoff control: n<=10 baseline including the M4 high-high CE channels.

The M4-05 A segment compared the registered C10 model (which has no HI_BASE<->HI_FG CE) with
M4E15/M4R15 (which include the 12,384 M4 high-high CE pairs), mixing the n=10->15 truncation
effect with the collision-data update. This study constructs C10_hh = C10 + the exact same
24,768 M4 HI_BASE<->HI_FG processes (byte-identical values and source record) and reruns the
12 original conditions so that C10_hh -> M4E15/M4R15 isolates the cutoff effect only.
"""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_metrics import DEFAULT_CONVERGENCE_BUDGET, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
    verify_model_dataset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m4_regression import (
    _all_conditions,
    _pair_row,
    _read_json,
    _snapshot,
)

TRACKED = ROOT / "docs/CRV13_M5_FAIR_CUTOFF_SUMMARY.json"
M4_ASSEMBLY = ROOT / "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json"
M4_HH_SOURCE_ID = "crv13-m4-fac-hh-ce"
TOTAL = 1e18
FROZEN_BUDGET = {
    "charge_fraction_max_change_pp": 2.0,
    "visible_NIR_radiance_relative_change": 0.10,
    "main_nonweak_line_relative_change": 0.10,
    "key_line_ratio_relative_change": 0.10,
    "high_state_effective_rate_relative_change": 0.10,
}


def _build_c10_hh(c10: AtomicKineticDataset, m4: AtomicKineticDataset) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    c10_levels = {lv.level_id: lv for lv in c10.snapshot.levels}
    m4_levels = {lv.level_id: lv for lv in m4.snapshot.levels}
    hh = [p for p in m4.processes if p.process_id.startswith("crv13_m4_fac_")]
    if not hh:
        raise ValueError("M4 model contains no crv13_m4_fac_ processes")
    endpoints = {sid for p in hh for sid in (p.from_level_id, p.to_level_id)}
    missing = sorted(sid for sid in endpoints if sid not in c10_levels)
    if missing:
        raise ValueError(f"C10 misses {len(missing)} M4 high-high endpoints, e.g. {missing[:3]}")
    level_mismatch = []
    for sid in sorted(endpoints):
        a, b = c10_levels[sid], m4_levels[sid]
        if (str(a.configuration), float(a.energy_eV), int(a.degeneracy), str(a.species)) != (str(b.configuration), float(b.energy_eV), int(b.degeneracy), str(b.species)):
            level_mismatch.append(sid)
    if level_mismatch:
        raise ValueError(f"C10/M4 endpoint level mismatch for {len(level_mismatch)} states, e.g. {level_mismatch[:3]}")
    existing_ids = {p.process_id for p in c10.processes}
    overlap_ids = [p.process_id for p in hh if p.process_id in existing_ids]
    if overlap_ids:
        raise ValueError(f"C10 already contains {len(overlap_ids)} M4 high-high processes, e.g. {overlap_ids[:3]}")
    payload = c10.model_dump(mode="json")
    payload["snapshot"]["snapshot_id"] = "crv13-m5-c10-n10-plus-m4hh-v1.0.0"
    payload["processes"] = [p.model_dump(mode="json") for p in c10.processes] + [p.model_dump(mode="json") for p in hh]
    source = next((s for s in m4.snapshot.sources if s.source_id == M4_HH_SOURCE_ID), None)
    if source is None:
        raise ValueError(f"M4 model snapshot lacks source {M4_HH_SOURCE_ID}")
    sources = {s["source_id"] for s in payload["snapshot"]["sources"]}
    if M4_HH_SOURCE_ID not in sources:
        payload["snapshot"]["sources"].append(source.model_dump(mode="json"))
    dataset = AtomicKineticDataset.model_validate(payload)
    meta = {
        "c10_process_count": len(c10.processes),
        "m4_hh_process_count": len(hh),
        "m4_hh_pair_count": sum(1 for p in hh if p.kind == "excitation"),
        "endpoint_state_count": len(endpoints),
        "endpoint_levels_identical_to_m4": True,
        "process_id_overlap_with_c10": 0,
        "level_count": len(dataset.snapshot.levels),
        "process_count": len(dataset.processes),
    }
    return dataset, meta


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m5_fair_cutoff", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    c10_entry = get_model_entry(registry, "crv12_306state_C_n10")
    c10 = verify_model_dataset(c10_entry)
    m4_summary = _read_json(M4_ASSEMBLY)

    def ds_from(summary: dict[str, Any], key: str) -> AtomicKineticDataset:
        return AtomicKineticDataset.model_validate_json((ROOT / summary["models"][key]["dataset_path"]).read_text(encoding="utf-8"))

    m4e20 = ds_from(m4_summary, "M5E20_hh_explicit")
    m4r20 = ds_from(m4_summary, "M5R20_hh_reduced")
    hh_e20 = {(p.process_id, tuple(float(v) for v in p.values)) for p in m4e20.processes if p.process_id.startswith("crv13_m4_fac_")}
    hh_r20 = {(p.process_id, tuple(float(v) for v in p.values)) for p in m4r20.processes if p.process_id.startswith("crv13_m4_fac_")}
    if hh_e20 != hh_r20:
        raise ValueError("M5E20 and M5R20 HI_BASE<->HI_FG process tables differ")
    c10_hh, c10_hh_meta = _build_c10_hh(c10, m4e20)
    c10_hh_path = out_dir / "C10_n10_hh_fair_dataset.json"
    write_json(c10_hh_path, c10_hh.model_dump(mode="json"))
    c10_hh_meta["dataset_path"] = c10_hh_path.relative_to(ROOT).as_posix()
    c10_hh_meta["dataset_sha256"] = sha256_file(c10_hh_path)
    models: dict[str, AtomicKineticDataset] = {
        "C10_n10_base": c10,
        "C10_n10_hh_fair": c10_hh,
        "M5E15_hh_explicit": ds_from(m4_summary, "M5E15_hh_explicit"),
        "M5E20_hh_explicit": m4e20,
        "M5R15_hh_reduced": ds_from(m4_summary, "M5R15_hh_reduced"),
        "M5R20_hh_reduced": m4r20,
    }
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
        print(f"M5-01 solved {name} 12 conditions in {seconds[name]:.1f}s", flush=True)
    pair_specs = {
        "fair_A_explicit_C10hh_to_M5E15": ("C10_n10_hh_fair", "M5E15_hh_explicit"),
        "fair_A_reduced_C10hh_to_M5R15": ("C10_n10_hh_fair", "M5R15_hh_reduced"),
        "old_A_explicit_C10_to_M5E15": ("C10_n10_base", "M5E15_hh_explicit"),
        "old_A_reduced_C10_to_M5R15": ("C10_n10_base", "M5R15_hh_reduced"),
        "hh_effect_at_C10_C10_to_C10hh": ("C10_n10_base", "C10_n10_hh_fair"),
        "fair_B_explicit_M5E15_to_M5E20": ("M5E15_hh_explicit", "M5E20_hh_explicit"),
        "fair_B_reduced_M5R15_to_M5R20": ("M5R15_hh_reduced", "M5R20_hh_reduced"),
        "fair_total_explicit_C10hh_to_M5E20": ("C10_n10_hh_fair", "M5E20_hh_explicit"),
        "fair_total_reduced_C10hh_to_M5R20": ("C10_n10_hh_fair", "M5R20_hh_reduced"),
    }
    comparisons = {}
    for label, (a, b) in pair_specs.items():
        comparisons[label] = [_pair_row(results[a][c["condition"]], results[b][c["condition"]], a, b, c) for c in conditions]
    per_cond = {label: {row["condition"]: row for row in rows} for label, rows in comparisons.items()}
    segments = {}
    for seg in ("fair_A_explicit_C10hh_to_M5E15", "fair_A_reduced_C10hh_to_M5R15", "old_A_explicit_C10_to_M5E15", "old_A_reduced_C10_to_M5R15", "fair_B_explicit_M5E15_to_M5E20", "fair_B_reduced_M5R15_to_M5R20"):
        rows = per_cond[seg]
        segments[seg] = {
            "passed_count": sum(1 for row in rows.values() if row["all_criteria_met"]),
            "passed_conditions": [c for c in rows if rows[c]["all_criteria_met"]],
            "failed_criteria_by_condition": {c: [k for k, ok in rows[c]["criteria"].items() if not ok] for c in rows if not rows[c]["all_criteria_met"]},
        }
    domains = {}
    for name, seg_a, seg_b in (
        ("fair_explicit_C10hh_M5E15_M5E20", "fair_A_explicit_C10hh_to_M5E15", "fair_B_explicit_M5E15_to_M5E20"),
        ("fair_reduced_C10hh_M5R15_M5R20", "fair_A_reduced_C10hh_to_M5R15", "fair_B_reduced_M5R15_to_M5R20"),
    ):
        rows = []
        for cond in conditions:
            c = cond["condition"]
            ok = bool(per_cond[seg_a][c]["all_criteria_met"] and per_cond[seg_b][c]["all_criteria_met"])
            rows.append({
                "condition": c, "mode": cond["mode"], "te_eV": cond["te_eV"], "converged": ok,
                "failed_criteria": [f"{seg_a}:{k}" for k, v in per_cond[seg_a][c]["criteria"].items() if not v] + [f"{seg_b}:{k}" for k, v in per_cond[seg_b][c]["criteria"].items() if not v],
            })
        domains[name] = {"rows": rows, "converged_count": sum(1 for r in rows if r["converged"]), "converged_conditions": [r["condition"] for r in rows if r["converged"]]}
    # compare fair vs old A to isolate the collision-update contamination
    fair_vs_old = {}
    for cond in conditions:
        c = cond["condition"]
        fa = per_cond["fair_A_explicit_C10hh_to_M5E15"][c]
        oa = per_cond["old_A_explicit_C10_to_M5E15"][c]
        fr = per_cond["fair_A_reduced_C10hh_to_M5R15"][c]
        orr = per_cond["old_A_reduced_C10_to_M5R15"][c]
        fair_vs_old[c] = {
            "explicit_fair_fraction_delta_signed_pp": fa["fraction_delta_signed_pp"],
            "explicit_old_fraction_delta_signed_pp": oa["fraction_delta_signed_pp"],
            "explicit_fair_minus_old_ArI_pp": fa["fraction_delta_signed_pp"]["ArI"] - oa["fraction_delta_signed_pp"]["ArI"],
            "reduced_fair_fraction_delta_signed_pp": fr["fraction_delta_signed_pp"],
            "reduced_old_fraction_delta_signed_pp": orr["fraction_delta_signed_pp"],
            "reduced_fair_minus_old_ArI_pp": fr["fraction_delta_signed_pp"]["ArI"] - orr["fraction_delta_signed_pp"]["ArI"],
        }
    model_counts = {name: {"levels": len(ds.snapshot.levels), "transitions": len(ds.snapshot.transitions), "processes": len(ds.processes)} for name, ds in models.items()}
    checks = {
        "c10_hh_has_exact_m4_highhigh_process_set": c10_hh_meta["m4_hh_process_count"] == 24768 and c10_hh_meta["m4_hh_pair_count"] == 12384 and c10_hh_meta["endpoint_levels_identical_to_m4"] and c10_hh_meta["process_id_overlap_with_c10"] == 0,
        "m4_e20_and_r20_highhigh_tables_identical": hh_e20 == hh_r20 and len(hh_e20) == 24768,
        "budget_unchanged": dict(DEFAULT_CONVERGENCE_BUDGET) == FROZEN_BUDGET,
        "all_models_solved_12_conditions": all(len(results[n]) == 12 for n in models),
        "all_solver_acceptance_ok": all(row["solution_acceptance"]["full_matrix_residual_ok"] and row["solution_acceptance"]["nonnegative_ok"] and row["solution_acceptance"]["particle_number_conservation_ok"] for per in results.values() for row in per.values()),
        "fair_and_old_A_reported_separately": all(seg in segments for seg in ("fair_A_explicit_C10hh_to_M5E15", "fair_A_reduced_C10hh_to_M5R15", "old_A_explicit_C10_to_M5E15", "old_A_reduced_C10_to_M5R15")),
        "input_hashes_recorded": bool(m4_summary["fac_inputs"]["combined_input_sha256"]) and bool(c10_entry["dataset_sha256"]),
    }
    summary = {
        "milestone": "CR v1.3 M5-01 fair n<=10 cutoff control with identical M4 high-high CE channels (12 conditions, unchanged budget)",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model_id": "crv12_306state", "base_dataset_sha256": base_entry["dataset_sha256"],
        "c10_model_id": "crv12_306state_C_n10", "c10_dataset_sha256": c10_entry["dataset_sha256"],
        "budget_reference": dict(DEFAULT_CONVERGENCE_BUDGET),
        "input_assets": {
            "m4_assembly_input_sha256": m4_summary["fac_inputs"]["combined_input_sha256"],
            "m4_models_sha256": {k: v["dataset_sha256"] for k, v in m4_summary["models"].items()},
            "m4_hh_pairs_total": m4_summary["pairs_total"],
        },
        "c10_hh_construction": c10_hh_meta,
        "model_counts": model_counts, "model_solve_seconds": seconds,
        "segments": segments, "domain_sequences": domains,
        "fair_vs_old_A": fair_vs_old,
        "comparisons": comparisons,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "C10_hh is an M5 research control built locally from the registered C10 variant plus the exact M4 high-high process set; it is not registered as a default or production model and does not alter CR v1.2 frozen models.",
            "The M4 high-high CE class covers only HI_BASE<->HI_FG; HI_SPD<->HI_FG, HI_SPD internal and HI_FG internal channels remain uncomputed open boundaries, so even the fair cutoff comparison remains incomplete.",
            "All results are theoretical research candidates; structural sensitivities are not confidence intervals and no experimental validation is implied.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["comparisons"] = {
        label: [{**row, "prev_main_lines": row["prev_main_lines"][:(5 if row["condition"] in ("fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5") else 2)], "next_main_lines": row["next_main_lines"][:(5 if row["condition"] in ("fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5") else 2)]} for row in rows]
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
        "c10_hh_construction": summary["c10_hh_construction"],
        "segment_pass_counts": {key: val["passed_count"] for key, val in summary["segments"].items()},
        "segment_passed_conditions": {key: val["passed_conditions"] for key, val in summary["segments"].items()},
        "fair_domain_converged": {key: {"count": val["converged_count"], "conditions": val["converged_conditions"]} for key, val in summary["domain_sequences"].items()},
        "fair_vs_old_A_key": {c: summary["fair_vs_old_A"][c] for c in ("fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5")},
        "solve_seconds": summary["model_solve_seconds"],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
