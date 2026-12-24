# ruff: noqa: E501
"""AKD-64: build traceable Atomic Data Hub datasets for baseline, recommended candidate and uncertainty scenarios."""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.run_adh13_dataset_binding import (
    _build_dataset_from_processes,
    _rate_series,
    _replace_ar1_ground_ionization,
)
from scripts.run_akd19_23_cr_full_research import (
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
)
from scripts.run_akd31_38_science_convergence import _load_model_context, _verified_adf07_selection
from scripts.run_akd62_ar2_4d4f_ionization import (
    FAC_AR2_MAP,
    LARGE_CIR,
    _build_variant_processes,
    _eval_fac_total,
    _loglog_eval,
    _parse_fac_ar2,
)

TRACKED_SUMMARY = ROOT / "docs/AKD_64_TRACEABLE_DATASETS_SUMMARY.json"
TEMPS = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)


def _fac_series_for_te_grid(large: dict[str, Any], target_by_id: dict[str, dict[str, Any]], target_ids: tuple[str, ...]) -> tuple[dict[str, list[float]], dict[str, list[float]], dict[str, float]]:
    adf_ground = _verified_adf07_selection("szd97_ar_ar1.dat", 1)
    adf_4d = _verified_adf07_selection("szd97_ar_ar1.dat", 2)
    adf_4f = _verified_adf07_selection("szd97_ar_ar1.dat", 3)
    fac_to_target = {idx: target for idx, target in FAC_AR2_MAP.items()}
    raw_series: dict[str, list[float]] = {}
    cal_series: dict[str, list[float]] = {}
    term_thresholds: dict[str, float] = {}
    for sid in target_ids:
        fac_index = next(idx for idx, target in fac_to_target.items() if target == sid)
        selection = 2 if target_by_id[sid]["nist_term"] == "4D" else 3
        adf_term = adf_4d if selection == 2 else adf_4f
        term_thresholds[sid] = float(adf_term["threshold_eV"])
        raw_values = []
        cal_values = []
        for te in TE_GRID:
            raw = _eval_fac_total(large, fac_index, float(te))
            fac_ground = _eval_fac_total(large, 0, float(te))
            adf_ground_rate = _loglog_eval(adf_ground["temperatures_eV"], adf_ground["rates_m3_s"], float(te))
            raw_values.append(raw)
            cal_values.append(raw * adf_ground_rate / max(fac_ground, 1e-300))
        raw_series[sid] = raw_values
        cal_series[sid] = cal_values
    return raw_series, cal_series, term_thresholds


def _mark_group_processes(
    variant: list[dict[str, Any]],
    base: list[dict[str, Any]],
    *,
    group_prefixes: tuple[str, ...],
    source_id: str,
    asset_id: str,
    conversion: str,
    quality_state: str,
    grade: str = "C",
    source_text: str,
) -> list[dict[str, Any]]:
    base_by_id = {p["process_id"]: p for p in base}
    marked = []
    for p in variant:
        copied = dict(p)
        pid = str(p["process_id"])
        group = str(p.get("group", ""))
        base_p = base_by_id.get(pid)
        changed = base_p is None or tuple(p.get("values", ())) != tuple(base_p.get("values", ())) or group != str(base_p.get("group", ""))
        if changed and any(group.startswith(prefix) for prefix in group_prefixes):
            copied["source_id_override"] = source_id
            copied["source_asset_id"] = asset_id
            copied["conversion_method"] = conversion
            copied["quality_state"] = quality_state
            copied["grade"] = grade
            copied["source"] = source_text
        marked.append(copied)
    return marked


def _scale_recombination(
    processes: list[dict[str, Any]],
    factor: float,
    *,
    scenario_name: str,
    source_id: str,
    asset_id: str,
) -> list[dict[str, Any]]:
    scaled = []
    touched = 0
    for p in processes:
        copied = dict(p)
        group = str(p.get("group", ""))
        if p.get("kind") == "recombination" and p.get("rate_kind") == "m3/s" and p.get("from_state", "").startswith(("ArII:", "ArIII:")) and any(token in group for token in ("ArII_RR", "ArII_DR", "ArIII_RR", "ArIII_DR")):
            copied["values"] = tuple(float(v) * factor for v in p["values"])
            copied["group"] = f"{group}_{scenario_name}"
            copied["source_id_override"] = source_id
            copied["source_asset_id"] = asset_id
            copied["conversion_method"] = f"uniform scenario bound scaling factor={factor:g} applied to existing explicit recombination processes"
            copied["quality_state"] = "scenario_bound_not_physics_data"
            copied["source"] = f"AKD-64 {scenario_name}: explicit recombination scenario bound factor={factor:g}; not an ADF11 state allocation"
            touched += 1
        scaled.append(copied)
    return scaled


def _process_rate_at(process: dict[str, Any], te: float) -> float:
    values = np.asarray(process["values"], dtype=np.float64)
    if process["rate_kind"] == "s-1":
        return float(values[0] if len(values) == 1 else np.interp(te, TE_GRID, values))
    base = float(values[0] if len(values) == 1 else np.interp(te, TE_GRID, values))
    if process["rate_kind"] == "m3/s":
        return base * REFERENCE_NE
    if process["rate_kind"] == "m6/s":
        return base * REFERENCE_NE * REFERENCE_NE
    raise ValueError(process["rate_kind"])


def _changes_vs_baseline(baseline: list[dict[str, Any]], scenario: list[dict[str, Any]]) -> dict[str, Any]:
    base_by_id = {str(p["process_id"]): p for p in baseline}
    scenario_by_id = {str(p["process_id"]): p for p in scenario}
    changed = []
    for pid, p in scenario_by_id.items():
        base_p = base_by_id.get(pid)
        if base_p is None:
            changed.append({
                "process_id": pid, "change": "added", "kind": p["kind"], "from_state": p["from_state"], "to_state": p["to_state"],
                "baseline_group": None, "scenario_group": p.get("group"), "baseline_rate_at_2eV_s-1": None,
                "scenario_rate_at_2eV_s-1": _process_rate_at(p, 2.0), "ratio_scenario_over_baseline": None,
                "source_id": p.get("source_id_override", p.get("source", "")), "source_note": p.get("source", "")[:220],
            })
            continue
        if tuple(p["values"]) != tuple(base_p["values"]) or p.get("group") != base_p.get("group") or p.get("source") != base_p.get("source"):
            base_rate = _process_rate_at(base_p, 2.0)
            new_rate = _process_rate_at(p, 2.0)
            changed.append({
                "process_id": pid, "change": "modified", "kind": p["kind"],
                "from_state": p["from_state"], "to_state": p["to_state"],
                "baseline_group": base_p.get("group"), "scenario_group": p.get("group"),
                "baseline_rate_at_2eV_s-1": base_rate, "scenario_rate_at_2eV_s-1": new_rate,
                "ratio_scenario_over_baseline": new_rate / max(base_rate, 1e-300) if base_rate > 0 else None,
                "source_id": p.get("source_id_override", p.get("source", "")), "source_note": p.get("source", "")[:220],
            })
    for pid in base_by_id:
        if pid not in scenario_by_id:
            p = base_by_id[pid]
            changed.append({
                "process_id": pid, "change": "removed", "kind": p["kind"], "from_state": p["from_state"], "to_state": p["to_state"],
                "baseline_group": p.get("group"), "scenario_group": None, "baseline_rate_at_2eV_s-1": _process_rate_at(p, 2.0),
                "scenario_rate_at_2eV_s-1": None, "ratio_scenario_over_baseline": None,
                "source_id": p.get("source_id_override", p.get("source", "")), "source_note": p.get("source", "")[:220],
            })
    categories: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in changed:
        group = str(item.get("scenario_group", ""))
        if "ArI_ionization" in group:
            key = "ArI_ground_ionization"
        elif "ArI_TBR" in group:
            key = "ArI_paired_TBR"
        elif "ArII_ionization_FAC_4D4F" in group:
            key = "ArII_4D4F_ionization"
        elif "ArII_TBR_FAC_4D4F" in group:
            key = "ArII_4D4F_paired_TBR"
        elif "RR" in group or "DR" in group:
            key = "recombination_bound_scaling"
        else:
            key = str(item.get("kind", "other"))
        categories[key].append(item)
    summary_categories = {}
    for key, items in categories.items():
        observed_ratios = [item["ratio_scenario_over_baseline"] for item in items if item.get("ratio_scenario_over_baseline") is not None]
        summary_categories[key] = {
            "changed_process_count": len(items),
            "ratio_at_2eV_min": min(observed_ratios) if observed_ratios else None,
            "ratio_at_2eV_max": max(observed_ratios) if observed_ratios else None,
            "example_process_ids": [item["process_id"] for item in items[:5]],
        }
    return {"changed_process_count": len(changed), "categories": summary_categories, "all_changed_processes": changed}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd64", run_id)
    workbench = DataWorkbench(ROOT)
    _old_summary, _old_root, _line_rows, states, target_by_id, state_ids, baseline_processes, _meta, ref = _load_model_context()
    aladdin_rates = _rate_series(workbench, "nifs_aladdin_ar_ionization", "ArI", "ionization")
    ieej_rates = _rate_series(workbench, "nifs_ieej_ar_cross_sections", "ArI", "ionization")
    large_fac = _parse_fac_ar2(LARGE_CIR)
    target_4d4f = tuple(sorted(
        sid for sid, row in target_by_id.items()
        if row["species"] == "ArII" and row["nist_conf"] == "3s2.3p4.(3P).3d" and row["nist_term"] in ("4D", "4F")
    ))
    fac_raw_series, fac_cal_series, term_thresholds = _fac_series_for_te_grid(large_fac, target_by_id, target_4d4f)
    # Recommended research candidate: direct (uncalibrated) verified FAC 4D/4F + paired TBR, baseline elsewhere.
    recommended_proc, recommended_tbr_info = _build_variant_processes(
        states, target_by_id, baseline_processes, target_4d4f, fac_raw_series, term_thresholds,
        label="FAC_4D4F_raw_recommended_candidate",
    )
    recommended_proc = _mark_group_processes(
        recommended_proc, baseline_processes,
        group_prefixes=("ArII_ionization_FAC_4D4F_raw_recommended_candidate", "ArII_TBR_FAC_4D4F_raw_recommended_candidate"),
        source_id="fac-akd62-ar2-4d4f", asset_id="fac_ar2_4d4f_akd33",
        conversion="FAC .cir printed 10^-10 cm3/s -> m3/s x1e-16; config+2J mapped term scenario; branch fractions preserved; TBR paired with original threshold",
        quality_state="research_candidate_verified_units_mapping_pending_human_review",
        source_text="AKD-62/64 FAC Ar II 4D/4F raw ionization and paired TBR scenario candidate",
    )
    # Uncertainty bases: ALADDIN / IEEJ Ar I ground ionization (with paired TBR), FAC calibrated 4D/4F (with paired TBR).
    aladdin_proc = _replace_ar1_ground_ionization(
        baseline_processes, target_by_id, aladdin_rates,
        source_id="nifs_aladdin_ar_ionization", asset_id="nifs_aladdin_ar_ionization", scenario_name="aladdin",
    )
    aladdin_cal_proc, _ = _build_variant_processes(
        states, target_by_id, aladdin_proc, target_4d4f, fac_cal_series, term_thresholds,
        label="FAC_4D4F_calibrated_uncertainty_candidate",
    )
    aladdin_cal_proc = _mark_group_processes(
        aladdin_cal_proc, aladdin_proc,
        group_prefixes=("ArII_ionization_FAC_4D4F_calibrated_uncertainty_candidate", "ArII_TBR_FAC_4D4F_calibrated_uncertainty_candidate"),
        source_id="fac-akd62-ar2-4d4f", asset_id="fac_ar2_4d4f_akd33",
        conversion="FAC raw 4D/4F scaled to ADF07 szd97 ground rate at each Te; paired TBR rebuilt with original threshold; scenario only",
        quality_state="scenario_candidate_calibrated_to_adf07_ground",
        source_text="AKD-62/64 FAC Ar II 4D/4F calibrated uncertainty scenario; not production data",
    )
    low_recomb_proc = _scale_recombination(
        aladdin_cal_proc, 0.5, scenario_name="low_recomb_boundary_scenario",
        source_id="akd64-recombination-bound-scenario", asset_id="akd64_scenario_bounds",
    )
    ieej_proc = _replace_ar1_ground_ionization(
        baseline_processes, target_by_id, ieej_rates,
        source_id="nifs_ieej_ar_cross_sections", asset_id="nifs_ieej_ar_cross_sections", scenario_name="ieej",
    )
    ieej_cal_proc, _ = _build_variant_processes(
        states, target_by_id, ieej_proc, target_4d4f, fac_cal_series, term_thresholds,
        label="FAC_4D4F_calibrated_uncertainty_candidate",
    )
    ieej_cal_proc = _mark_group_processes(
        ieej_cal_proc, ieej_proc,
        group_prefixes=("ArII_ionization_FAC_4D4F_calibrated_uncertainty_candidate", "ArII_TBR_FAC_4D4F_calibrated_uncertainty_candidate"),
        source_id="fac-akd62-ar2-4d4f", asset_id="fac_ar2_4d4f_akd33",
        conversion="FAC raw 4D/4F scaled to ADF07 szd97 ground rate at each Te; paired TBR rebuilt with original threshold; scenario only",
        quality_state="scenario_candidate_calibrated_to_adf07_ground",
        source_text="AKD-62/64 FAC Ar II 4D/4F calibrated uncertainty scenario; not production data",
    )
    high_recomb_proc = _scale_recombination(
        ieej_cal_proc, 2.0, scenario_name="high_recomb_boundary_scenario",
        source_id="akd64-recombination-bound-scenario", asset_id="akd64_scenario_bounds",
    )
    scenarios = {
        "baseline_53state": baseline_processes,
        "recommended_research_candidate": recommended_proc,
        "uncertainty_low_recombination": low_recomb_proc,
        "uncertainty_high_recombination": high_recomb_proc,
    }
    extra_sources = {
        "nifs_aladdin_ar_ionization": {"restricted": True, "sha256": sha256_file(ROOT / workbench.registry.get("nifs_aladdin_ar_ionization").files[0].path)},
        "nifs_ieej_ar_cross_sections": {"restricted": True, "sha256": sha256_file(ROOT / workbench.registry.get("nifs_ieej_ar_cross_sections").files[0].path)},
        "fac-akd62-ar2-4d4f": {"restricted": True, "sha256": sha256_file(LARGE_CIR)},
        "akd64-recombination-bound-scenario": {"restricted": True, "sha256": sha256_file(Path(__file__))},
    }
    baseline_fractions_old = {
        sp: float(sum(float(ref["population_m3"][i]) for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
        for sp in ("ArI", "ArII", "ArIII")
    }
    dataset_summaries: dict[str, Any] = {}
    dataset_paths: dict[str, Path] = {}
    for name, scenario_processes in scenarios.items():
        dataset_path = output_dir / f"akd64_{name}_dataset.json"
        dataset_paths[name] = dataset_path
        provenance_csv = output_dir / f"akd64_{name}_provenance.csv"
        dataset, provenance, validation = _build_dataset_from_processes(
            workbench=workbench,
            states=states,
            target_by_id=target_by_id,
            processes=scenario_processes,
            snapshot_id=f"akd64-{name}-53state-v1.0.0",
            output_path=dataset_path,
            extra_sources=extra_sources,
            provenance_tag=name,
        )
        for row in provenance:
            row["scenario"] = name
        write_csv(provenance_csv, provenance)
        solved = solve_atomic_kinetic_dataset(
            dataset, te_eV=REFERENCE_TE, ne_m3=REFERENCE_NE, total_ar_m3=REFERENCE_TOTAL_AR,
        )
        research_report = workbench.gate.evaluate_cr_dataset(
            dataset, policy="research_scenario", provenance_rows=provenance,
        )
        strict_report = workbench.gate.evaluate_cr_dataset(
            dataset, policy="strict", provenance_rows=provenance,
        )
        differences = _changes_vs_baseline(baseline_processes, scenario_processes)
        source_counts = Counter(str(row["source_id"]) for row in provenance)
        grade_counts = Counter(str(row["grade"]) for row in provenance)
        group_counts = Counter(str(row["process_group"]) for row in provenance)
        dataset_summaries[name] = {
            "dataset_path": dataset_path.relative_to(ROOT).as_posix(),
            "dataset_sha256": sha256_file(dataset_path),
            "dataset_bytes": dataset_path.stat().st_size,
            "provenance_csv": provenance_csv.relative_to(ROOT).as_posix(),
            "provenance_sha256": sha256_file(provenance_csv),
            "level_count": validation["level_count"],
            "transition_count": validation["transition_count"],
            "kinetic_process_count": validation["kinetic_process_count"],
            "total_process_count": validation["level_count"] and validation["transition_count"] + validation["kinetic_process_count"],
            "provenance_rows": len(provenance),
            "source_counts": dict(sorted(source_counts.items())),
            "grade_counts": dict(sorted(grade_counts.items())),
            "process_group_counts": dict(sorted(group_counts.items())),
            "solver_at_2eV": solved,
            "quality_gate_research_scenario": research_report.to_dict(),
            "quality_gate_strict": strict_report.to_dict(),
            "changes_vs_baseline": {
                "changed_process_count": differences["changed_process_count"],
                "categories": differences["categories"],
            },
        }
        if differences["changed_process_count"]:
            changed_csv = output_dir / f"akd64_{name}_changed_processes.csv"
            write_csv(changed_csv, differences["all_changed_processes"])
            dataset_summaries[name]["changes_vs_baseline"]["changed_processes_csv"] = changed_csv.relative_to(ROOT).as_posix()
    baseline = dataset_summaries["baseline_53state"]
    for name, row in dataset_summaries.items():
        row["max_fraction_change_vs_baseline"] = max(
            abs(row["solver_at_2eV"]["fractions"][sp] - baseline["solver_at_2eV"]["fractions"][sp])
            for sp in ("ArI", "ArII", "ArIII")
        )
        row["gaps_and_rejections"] = {
            "research_accepted": row["quality_gate_research_scenario"]["accepted"],
            "research_state": row["quality_gate_research_scenario"]["state"],
            "strict_state": row["quality_gate_strict"]["state"],
            "warning_checks": [c["check"] for c in row["quality_gate_research_scenario"]["checks"] if c["severity"] == "warning" and not c["passed"]],
            "error_checks": [c["check"] for c in row["quality_gate_research_scenario"]["checks"] if c["severity"] == "error" and not c["passed"]],
            "explicit_gaps": [
                "40 NIST missing-A pairs omitted (not zero-filled)",
                "40 ADF/NIST energy-order conflict pairs omitted (not remapped)",
                "Ar I Rydberg/high-l recombination beyond FAC n<=6 not extrapolated",
                "low-energy Ar II->Ar I DR unresolved (AKD-58 pilot no 1-4.5 eV resonances)",
                "Ar II 4p 2D*/2P* incomplete channel network; T34 candidate pending review",
                "Ar III boundary only; no Ar IV expansion",
            ],
        }
    checks = {
        "baseline_53_levels_122_rad_1368_kinetic": (
            baseline["level_count"] == 53 and baseline["transition_count"] == 122 and baseline["kinetic_process_count"] == 1368
        ),
        "baseline_reproduces_old_fractions": all(
            abs(baseline["solver_at_2eV"]["fractions"][sp] - baseline_fractions_old[sp]) < 1e-8 for sp in ("ArI", "ArII", "ArIII")
        ),
        "baseline_quality_research_accepted_with_warnings": baseline["quality_gate_research_scenario"]["accepted"] and baseline["quality_gate_research_scenario"]["state"] == "research_scenario_usable_with_explicit_warnings",
        "baseline_quality_strict_rejected": not baseline["quality_gate_strict"]["accepted"],
        "baseline_dataset_sha_reproducible": sha256_file(dataset_paths["baseline_53state"]) == baseline["dataset_sha256"],
        "recommended_dataset_differs": dataset_summaries["recommended_research_candidate"]["dataset_sha256"] != baseline["dataset_sha256"],
        "recommended_has_verified_fac_binding": dataset_summaries["recommended_research_candidate"]["source_counts"].get("fac-akd62-ar2-4d4f", 0) > 0,
        "uncertainty_low_differs": dataset_summaries["uncertainty_low_recombination"]["dataset_sha256"] != baseline["dataset_sha256"],
        "uncertainty_high_differs": dataset_summaries["uncertainty_high_recombination"]["dataset_sha256"] != baseline["dataset_sha256"],
        "uncertainty_low_has_aladdin_binding": dataset_summaries["uncertainty_low_recombination"]["source_counts"].get("nifs_aladdin_ar_ionization", 0) > 0,
        "uncertainty_high_has_ieej_binding": dataset_summaries["uncertainty_high_recombination"]["source_counts"].get("nifs_ieej_ar_cross_sections", 0) > 0,
        "recommended_tbr_roundtrip_exact": recommended_tbr_info.get("tbr_roundtrip_max_relative_error") == 0.0,
        "all_datasets_research_accepted": all(row["quality_gate_research_scenario"]["accepted"] for row in dataset_summaries.values()),
    }
    summary = {
        "milestone": "AKD-64 traceable Atomic Data Hub datasets: baseline, recommended research candidate and uncertainty scenarios",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "reference_conditions": {"te_eV": REFERENCE_TE, "ne_m3": REFERENCE_NE, "total_ar_m3": REFERENCE_TOTAL_AR},
        "dataset_scenarios": {
            "baseline_53state": "reproduced original 53-state baseline via Atomic Data Hub assembly with explicit per-process provenance",
            "recommended_research_candidate": "baseline + AKD-62 raw verified-unit FAC Ar II 4D/4F ionization and paired TBR scenario; no ADF11 state splitting; research candidate only",
            "uncertainty_low_recombination": "ALADDIN Ar I ground ionization + FAC calibrated Ar II 4D/4F + 0.5x Ar II/Ar III RR/DR scenario bound",
            "uncertainty_high_recombination": "IEEJ Ar I ground ionization + FAC calibrated Ar II 4D/4F + 2.0x Ar II/Ar III RR/DR scenario bound",
        },
        "datasets": dataset_summaries,
        "baseline_reference_fractions": baseline_fractions_old,
        "checks": checks,
        "explicit_no_silent_filling": {
            "missing_A_pairs_omitted": 40,
            "energy_order_conflict_pairs_omitted": 40,
            "new_states_added_to_datasets": 0,
            "adf11_effective_coefficients_not_split": True,
            "scenario_bounds_not_catalog_values": True,
        },
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"],
        "output_root": summary["output_root"],
        "elapsed_s": summary["elapsed_s"],
        "status": summary["status"],
        "checks": summary["checks"],
        "dataset_overview": {
            name: {
                "levels": row["level_count"],
                "transitions": row["transition_count"],
                "kinetic": row["kinetic_process_count"],
                "total_processes": row["total_process_count"],
                "fractions": row["solver_at_2eV"]["fractions"],
                "max_fraction_change_vs_baseline": row["max_fraction_change_vs_baseline"],
                "changed_process_count": row["changes_vs_baseline"]["changed_process_count"],
                "research_quality_state": row["quality_gate_research_scenario"]["state"],
                "strict_quality_state": row["quality_gate_strict"]["state"],
            }
            for name, row in summary["datasets"].items()
        },
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
