# ruff: noqa: E501
"""AKD-78: assemble five traceable research CR datasets combining new RR, dense-grid ionization and boundary scenarios."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.run_adh13_dataset_binding import (
    _build_dataset_from_processes,
    _rate_series,
    _replace_ar1_ground_ionization,
)
from scripts.run_akd19_23_cr_full_research import REFERENCE_NE, REFERENCE_TE, REFERENCE_TOTAL_AR
from scripts.run_akd31_38_science_convergence import _load_model_context

TRACKED_SUMMARY = ROOT / "docs/AKD_78_UNIFIED_DATASETS_SUMMARY.json"
AKD71_SUMMARY = ROOT / "docs/AKD_71_STATE_RESOLVED_RR_CR_SUMMARY.json"
AKD75_SUMMARY = ROOT / "docs/AKD_75_DENSE_IONIZATION_DATASET_SUMMARY.json"
AKD64_SUMMARY = ROOT / "docs/AKD_64_TRACEABLE_DATASETS_SUMMARY.json"
DENSE_SOURCE = "fac-akd68-dense-ci-ar2-4d4f"
RR_SOURCE = "fac_akd69_rr_state_resolved"


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd78", run_id)
    workbench = DataWorkbench(ROOT)
    _old_summary, _old_root, _rows, states, target_by_id, state_ids, baseline_processes, _meta, ref = _load_model_context()
    base_by_id = {str(p["process_id"]): p for p in baseline_processes}
    akd75 = json.loads(AKD75_SUMMARY.read_text(encoding="utf-8"))
    akd71 = json.loads(AKD71_SUMMARY.read_text(encoding="utf-8"))
    dense_ds = AtomicKineticDataset.model_validate_json((ROOT / akd75["dataset"]["dataset_path"]).read_text(encoding="utf-8"))
    rr_ds = AtomicKineticDataset.model_validate_json((ROOT / akd71["datasets"]["FAC_state_resolved_RR_candidate"]["dataset_path"]).read_text(encoding="utf-8"))
    dense_changed = {p.process_id: p for p in dense_ds.processes if p.source_id == DENSE_SOURCE}
    rr_new = {p.process_id: p for p in rr_ds.processes if p.process_id.startswith("fac_rr:")}
    # Build dense ionization replacement process dicts from AKD-75 dataset values.
    dense_replacements: dict[str, dict[str, Any]] = {}
    for pid, p in dense_changed.items():
        if pid not in base_by_id:
            continue
        copied = dict(base_by_id[pid])
        copied["values"] = tuple(float(v) for v in p.values)
        if p.kind == "recombination" and p.recombination_mechanism == "three_body":
            copied["group"] = "ArII_TBR_FAC_dense_4D4F"
        else:
            copied["group"] = "ArII_ionization_FAC_dense_4D4F"
        copied["source_id_override"] = DENSE_SOURCE
        copied["source_asset_id"] = "fac_akd68_dense_ci_ar2"
        copied["conversion_method"] = "dense 32-point FAC CI Maxwell rate; baseline branch fractions preserved; paired TBR rebuilt with original threshold"
        copied["quality_state"] = "research_candidate_dense_grid_units_verified_pending_human_review"
        copied["source"] = "AKD-75 dense-grid FAC Ar II 4D/4F ionization/TBR scenario"
        dense_replacements[pid] = copied
    # Build FAC state-resolved RR replacement process dicts from AKD-71 dataset values.
    rr_replacements: dict[str, dict[str, Any]] = {}
    for pid, p in rr_new.items():
        rr_replacements[pid] = {
            "process_id": pid,
            "from_state": p.from_level_id,
            "to_state": p.to_level_id,
            "kind": "recombination",
            "group": "ArII_RR_FAC_state_resolved",
            "grade": "C",
            "rate_kind": "m3/s",
            "values": tuple(float(v) for v in p.values),
            "source": "AKD-69/71 FAC state-resolved RRTable unweighted channel; robust Maxwell integration; research candidate",
            "source_id_override": RR_SOURCE,
            "source_asset_id": "fac_akd69_rr_tier8_unweighted",
            "conversion_method": "FAC 10^-20 cm^2 -> m^2 x1e-24; robust segment log-log Maxwell integration; mapped to target states",
            "quality_state": "research_candidate_state_resolved_rr_pending_human_review",
        }
    def apply_dense(processes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [dict(dense_replacements.get(str(p["process_id"]), p)) for p in processes]
    def apply_rr(processes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = [dict(p) for p in processes if p.get("group") != "ArII_RR_C"]
        out.extend(dict(p) for p in rr_replacements.values())
        return out
    # Build process lists A-E.
    list_a = [dict(p) for p in baseline_processes]
    list_b = apply_dense(list_a)
    list_c = apply_rr(list_a)
    list_d = apply_rr(apply_dense(list_a))
    aladdin_rates = _rate_series(workbench, "nifs_aladdin_ar_ionization", "ArI", "ionization")
    list_e = _replace_ar1_ground_ionization(list_d, target_by_id, aladdin_rates, source_id="nifs_aladdin_ar_ionization", asset_id="nifs_aladdin_ar_ionization", scenario_name="aladdin")
    # High-Rydberg redistribution upper-bound factor per upper state from AKD-71 mapped fraction at 2 eV.
    mapped_fraction = {up: item["2_eV"]["mapped_fraction"] for up, item in akd71["high_rydberg_boundary"]["mapped_fraction_by_upper_temperature"].items()}
    list_e2 = []
    for p in list_e:
        copied = dict(p)
        group = str(p.get("group", ""))
        if group == "ArII_RR_FAC_state_resolved":
            up = str(p["from_state"])
            factor = 1.0 / max(float(mapped_fraction.get(up, 1.0)), 1e-6)
            copied["values"] = tuple(float(v) * factor for v in p["values"])
            copied["group"] = "ArII_RR_FAC_state_resolved_high_rydberg_bound_scenario"
            copied["source_id_override"] = "akd78-scenario-bounds"
            copied["quality_state"] = "scenario_bound_high_rydberg_not_physical_allocation"
            copied["source"] = f"AKD-78 high-Rydberg redistribution sensitivity bound factor={factor:.4f}; not a state-resolved high-Rydberg allocation"
        elif group == "ArII_DR_C":
            copied["values"] = tuple(float(v) * 2.0 for v in p["values"])
            copied["group"] = "ArII_DR_C_high_bound_scenario"
            copied["source_id_override"] = "akd78-scenario-bounds"
            copied["quality_state"] = "scenario_bound_dr_factor_2"
            copied["source"] = "AKD-78 independent DR uncertainty bound factor=2; baseline C-grade DR retained elsewhere"
        list_e2.append(copied)
    list_e = list_e2
    scenarios = {
        "A_baseline_53state": list_a,
        "B_dense_ionization": list_b,
        "C_FAC_state_resolved_RR": list_c,
        "D_RR_plus_dense_ionization_combined": list_d,
        "E_missing_DR_high_rydberg_source_bound": list_e,
    }
    extra_sources = {
        DENSE_SOURCE: {"restricted": True, "sha256": sha256_file(ROOT / akd75["dataset"]["dataset_path"])},
        RR_SOURCE: {"restricted": True, "sha256": sha256_file(ROOT / akd71["datasets"]["FAC_state_resolved_RR_candidate"]["dataset_path"])},
        "nifs_aladdin_ar_ionization": {"restricted": True, "sha256": sha256_file(ROOT / workbench.registry.get("nifs_aladdin_ar_ionization").files[0].path)},
        "akd78-scenario-bounds": {"restricted": True, "sha256": sha256_file(Path(__file__))},
    }
    datasets_info: dict[str, Any] = {}
    no_effective_cr_mixed: list[str] = []
    baseline_fractions = {
        sp: float(sum(float(ref["population_m3"][i]) for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
        for sp in ("ArI", "ArII", "ArIII")
    }
    for name, procs in scenarios.items():
        dataset_path = output_dir / f"akd78_{name}_dataset.json"
        provenance_path = output_dir / f"akd78_{name}_provenance.csv"
        dataset, provenance, validation = _build_dataset_from_processes(
            workbench=workbench, states=states, target_by_id=target_by_id, processes=procs,
            snapshot_id=f"akd78-{name}-53state-v1.0.0", output_path=dataset_path,
            extra_sources=extra_sources, provenance_tag=name,
        )
        for row in provenance:
            row["scenario"] = name
        write_csv(provenance_path, provenance)
        q_research = workbench.gate.evaluate_cr_dataset(dataset, policy="research_scenario", provenance_rows=provenance)
        q_strict = workbench.gate.evaluate_cr_dataset(dataset, policy="strict", provenance_rows=provenance)
        solved = solve_atomic_kinetic_dataset(dataset, te_eV=REFERENCE_TE, ne_m3=REFERENCE_NE, total_ar_m3=REFERENCE_TOTAL_AR)
        source_counts: dict[str, int] = {}
        for row in provenance:
            source_counts[str(row["source_id"])] = source_counts.get(str(row["source_id"]), 0) + 1
        group_counts: dict[str, int] = {}
        for row in provenance:
            group_counts[str(row["process_group"])] = group_counts.get(str(row["process_group"]), 0) + 1
        if any(p.quantity == "effective_cr_rate" for p in dataset.processes):
            no_effective_cr_mixed.append(name)
        datasets_info[name] = {
            "dataset_path": dataset_path.relative_to(ROOT).as_posix(),
            "dataset_sha256": sha256_file(dataset_path),
            "provenance_csv": provenance_path.relative_to(ROOT).as_posix(),
            "provenance_sha256": sha256_file(provenance_path),
            "level_count": validation["level_count"],
            "transition_count": validation["transition_count"],
            "kinetic_process_count": validation["kinetic_process_count"],
            "total_process_count": validation["transition_count"] + validation["kinetic_process_count"],
            "provenance_rows": len(provenance),
            "source_counts": dict(sorted(source_counts.items())),
            "process_group_counts": dict(sorted(group_counts.items())),
            "quality_research_state": q_research.state,
            "quality_research_accepted": q_research.accepted,
            "quality_strict_state": q_strict.state,
            "quality_strict_accepted": q_strict.accepted,
            "solver_at_2eV": {"fractions": solved["fractions"], "relative_residual": solved["relative_residual"], "finite_nonnegative": solved["finite_nonnegative"]},
            "max_fraction_change_vs_baseline": max(abs(solved["fractions"][sp] - baseline_fractions[sp]) for sp in ("ArI", "ArII", "ArIII")),
        }
    checks = {
        "five_hub_datasets_assembled": len(datasets_info) == 5,
        "baseline_53state_reproduced": datasets_info["A_baseline_53state"]["level_count"] == 53 and abs(datasets_info["A_baseline_53state"]["solver_at_2eV"]["fractions"]["ArIII"] - baseline_fractions["ArIII"]) < 1e-8,
        "all_research_accepted_strict_rejected": all(v["quality_research_accepted"] and not v["quality_strict_accepted"] for v in datasets_info.values()),
        "new_sources_present": all(datasets_info["D_RR_plus_dense_ionization_combined"]["source_counts"].get(src, 0) > 0 for src in (DENSE_SOURCE, RR_SOURCE)),
        "source_bound_scenario_explicit": datasets_info["E_missing_DR_high_rydberg_source_bound"]["source_counts"].get("akd78-scenario-bounds", 0) > 0 and datasets_info["E_missing_DR_high_rydberg_source_bound"]["source_counts"].get("nifs_aladdin_ar_ionization", 0) > 0,
        "no_adf11_split": not no_effective_cr_mixed,
    }
    summary = {
        "milestone": "AKD-78 five traceable Atomic Data Hub CR datasets with new RR/dense ionization/boundary scenarios",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "reference_conditions": {"te_eV": REFERENCE_TE, "ne_m3": REFERENCE_NE, "total_ar_m3": REFERENCE_TOTAL_AR},
        "baseline_fractions": baseline_fractions,
        "datasets": datasets_info,
        "scenario_definitions": {
            "A_baseline_53state": "reproduced original 53-state baseline via Hub",
            "B_dense_ionization": "A + AKD-75 dense-grid FAC Ar II 4D/4F ionization/TBR replacing default-grid/ADF07-profile processes",
            "C_FAC_state_resolved_RR": "A + AKD-71/69 FAC state-resolved RR replacing old empirical ArII_RR_C processes; high-Rydberg final states explicitly omitted",
            "D_RR_plus_dense_ionization_combined": "A + B + C; no new key-level states admitted because T34/4p 2D*/2P* lack complete channels",
            "E_missing_DR_high_rydberg_source_bound": "D + ALADDIN Ar I ground ionization + high-Rydberg redistribution upper-bound RR scaling + 2x baseline DR bound; explicit structural bound, not a physical high-Rydberg allocation",
        },
        "missing_data_statement": "DR low-energy resonances, full high-Rydberg cascade/reionization and complete 4p/T34 channels remain open; E quantifies bounds without silently filling them.",
        "no_effective_cr_mixed_scenarios": no_effective_cr_mixed,
        "checks": checks,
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
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "checks": summary["checks"],
        "datasets": {k: {"sha": v["dataset_sha256"], "kinetic": v["kinetic_process_count"], "fractions": v["solver_at_2eV"]["fractions"], "max_change": v["max_fraction_change_vs_baseline"], "research": v["quality_research_state"]} for k, v in summary["datasets"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
