# ruff: noqa: E501
"""AKD-75: ingest dense-grid FAC Ar II 4D/4F ionization into a traceable Hub research dataset."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_json
from scripts.run_adh13_dataset_binding import _build_dataset_from_processes
from scripts.run_akd19_23_cr_full_research import (
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
)
from scripts.run_akd31_38_science_convergence import _load_model_context, _verified_adf07_selection
from scripts.run_akd42_ar1_ar2_crosschecks import FAC_AR2_MAP
from scripts.run_akd62_ar2_4d4f_ionization import _build_variant_processes
from scripts.run_akd64_traceable_datasets import _mark_group_processes

TRACKED_SUMMARY = ROOT / "docs/AKD_75_DENSE_IONIZATION_DATASET_SUMMARY.json"
AKD68_SUMMARY = ROOT / "docs/AKD_68_DENSE_CI_GRID_SUMMARY.json"
SOURCE_TEMPS = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)


def _interp_series(temps: np.ndarray, values: np.ndarray, target: np.ndarray) -> np.ndarray:
    if np.any(values <= 0):
        return np.interp(target, temps, values)
    return np.exp(np.interp(np.log(target), np.log(temps), np.log(values)))


def _parse_dense_ar2(work: Path):
    levels = parse_fac_levels(work / "dense.lev")
    blocks = parse_fac_rate_table(work / "dense.cir")
    ion_indices = {int(level["index"]) for level in levels if str(level["configuration"]).replace(".", "") == "3p4"}
    totals: dict[int, dict[float, float]] = defaultdict(lambda: defaultdict(float))
    thresholds: dict[int, list[float]] = defaultdict(list)
    for block in blocks:
        lower = int(block["lower_index"])
        upper = int(block["upper_index"])
        if upper not in ion_indices:
            continue
        thresholds[lower].append(float(block["threshold_eV"]))
        for row in block["rows"]:
            totals[lower][float(row[0])] += float(row[2]) * 1e-16
    return levels, {k: dict(v) for k, v in totals.items()}, {k: sorted(set(v)) for k, v in thresholds.items()}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd75", run_id)
    workbench = DataWorkbench(ROOT)
    _old_summary, _old_root, _rows, states, target_by_id, state_ids, baseline_processes, _meta, ref = _load_model_context()
    akd68 = json.loads(AKD68_SUMMARY.read_text(encoding="utf-8"))
    dense_work = ROOT / akd68["results"]["ar2_4d4f"]["run"]["work_directory"]
    levels, totals, thresholds = _parse_dense_ar2(dense_work)
    target_ids = tuple(sorted(target_by_id[sid]["target_state_id"] for sid in target_by_id if target_by_id[sid]["species"] == "ArII" and target_by_id[sid]["nist_conf"] == "3s2.3p4.(3P).3d" and target_by_id[sid]["nist_term"] in ("4D", "4F")))
    adf_4d = _verified_adf07_selection("szd97_ar_ar1.dat", 2)
    adf_4f = _verified_adf07_selection("szd97_ar_ar1.dat", 3)
    dense_series: dict[str, list[float]] = {}
    term_thresholds: dict[str, float] = {}
    ratio_rows = []
    dense_thresholds = {}
    for fac_index, target in sorted(FAC_AR2_MAP.items()):
        if target not in target_ids:
            continue
        selection = 2 if target_by_id[target]["nist_term"] == "4D" else 3
        adf_term = adf_4d if selection == 2 else adf_4f
        term_thresholds[target] = float(adf_term["threshold_eV"])
        rates = np.asarray([totals.get(fac_index, {}).get(float(t), 0.0) for t in SOURCE_TEMPS], dtype=np.float64)
        series = _interp_series(np.asarray(SOURCE_TEMPS), np.maximum(rates, 0.0), np.asarray(TE_GRID, dtype=np.float64))
        dense_series[target] = [float(v) for v in series]
        dense_thresholds[target] = thresholds.get(fac_index, [])
        for te in SOURCE_TEMPS:
            index = SOURCE_TEMPS.index(te)
            adf_rate = float(np.exp(np.interp(math.log(te), np.log(adf_term["temperatures_eV"]), np.log(adf_term["rates_m3_s"]))))
            ratio_rows.append({
                "target_state_id": target,
                "te_eV": te,
                "dense_fac_rate_m3_s": float(rates[index]),
                "adf07_term_rate_m3_s": adf_rate,
                "ratio_dense_fac_over_adf07_term": float(rates[index]) / max(adf_rate, 1e-300),
                "fac_min_threshold_eV": min(thresholds.get(fac_index, [float("nan")])),
                "adf07_threshold_eV": float(adf_term["threshold_eV"]),
            })
    dense_proc_base, tbr_info = _build_variant_processes(
        states, target_by_id, baseline_processes, target_ids, dense_series, term_thresholds,
        label="FAC_dense_4D4F",
    )
    dense_processes = _mark_group_processes(
        dense_proc_base, baseline_processes,
        group_prefixes=("ArII_ionization_FAC_dense_4D4F", "ArII_TBR_FAC_dense_4D4F"),
        source_id="fac-akd68-dense-ci-ar2-4d4f", asset_id="fac_akd68_dense_ci_ar2",
        conversion="FAC dense 32-point SetCIEGrid .cir printed rate x1e-16 -> m3/s; config+2J mapping; baseline branch fractions preserved; paired TBR rebuilt with original threshold",
        quality_state="research_candidate_dense_grid_units_verified_pending_human_review",
        source_text="AKD-68/75 dense-grid FAC Ar II 4D/4F ionization and paired TBR candidate",
    )
    extra_sources = {"fac-akd68-dense-ci-ar2-4d4f": {"restricted": True, "sha256": sha256_file(dense_work / "dense.cir")}}
    dataset_path = output_dir / "akd75_dense_ionization_dataset.json"
    dataset, provenance, validation = _build_dataset_from_processes(
        workbench=workbench, states=states, target_by_id=target_by_id, processes=dense_processes,
        snapshot_id="akd75-dense-ionization-53state-v1.0.0", output_path=dataset_path,
        extra_sources=extra_sources, provenance_tag="dense_ionization",
    )
    quality_research = workbench.gate.evaluate_cr_dataset(dataset, policy="research_scenario", provenance_rows=provenance)
    quality_strict = workbench.gate.evaluate_cr_dataset(dataset, policy="strict", provenance_rows=provenance)
    solved = solve_atomic_kinetic_dataset(dataset, te_eV=REFERENCE_TE, ne_m3=REFERENCE_NE, total_ar_m3=REFERENCE_TOTAL_AR)
    baseline_fractions = {
        sp: float(sum(float(ref["population_m3"][i]) for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
        for sp in ("ArI", "ArII", "ArIII")
    }
    ratios_2 = [row["ratio_dense_fac_over_adf07_term"] for row in ratio_rows if row["te_eV"] == 2.0]
    checks = {
        "dense_process_count_changed": tbr_info.get("process_count_changed_ionization") == 24,
        "all_8_states_mapped": len(dense_series) == 8,
        "tbr_roundtrip_exact": tbr_info.get("tbr_roundtrip_max_relative_error") == 0.0,
        "quality_research_accepted_with_warnings": quality_research.accepted and not quality_strict.accepted,
        "solver_converged": solved["relative_residual"] < 1e-12 and solved["finite_nonnegative"],
        "ar1_dense_rate_stability_from_akd68": akd68["results"]["ar1_4s4p"]["dense_vs_default_rate_ratio_at_2eV"]["max"] < 1.01,
    }
    summary = {
        "milestone": "AKD-75 dense-grid FAC ionization dataset and paired TBR verification",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "dense_source": {"akd68_run_id": akd68["run_id"], "work_directory": dense_work.relative_to(ROOT).as_posix(), "dense_cir_sha256": sha256_file(dense_work / "dense.cir"), "dense_lev_sha256": sha256_file(dense_work / "dense.lev")},
        "ar1_4s4p_validation": {"dense_vs_default_rate_ratio_at_2eV": akd68["results"]["ar1_4s4p"]["dense_vs_default_rate_ratio_at_2eV"], "printed_grid_ratio": akd68["results"]["ar1_4s4p"]["dense_printed_grid_over_cir_internal"], "note": "Ar I 4s/4p dense-grid rates stable within 0.45%; baseline profile-C ionization retained, no silent replacement."},
        "ar2_4d4f_dense": {
            "source_temperatures_eV": list(SOURCE_TEMPS),
            "thresholds_eV": dense_thresholds,
            "dense_vs_default_rate_ratio_at_2eV": akd68["results"]["ar2_4d4f"]["dense_vs_default_rate_ratio_at_2eV"],
            "ratio_dense_fac_over_adf07_term_at_2eV": {"min": min(ratios_2), "max": max(ratios_2), "median": statistics.median(ratios_2)},
            "rows_local": None,
        },
        "process_rebuild": {**tbr_info, "changed_vs_akd62": True, "note": "8 Ar II 4D/4F states x 3 baseline branch processes and paired TBR rebuilt; old ADF07-profile and AKD-62 default-grid scenario replaced in this scenario only."},
        "dataset": {
            "dataset_path": dataset_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(dataset_path),
            "level_count": validation["level_count"], "transition_count": validation["transition_count"], "kinetic_process_count": validation["kinetic_process_count"],
            "provenance_rows": len(provenance),
            "quality_research_state": quality_research.state, "quality_research_accepted": quality_research.accepted,
            "quality_strict_state": quality_strict.state, "quality_strict_accepted": quality_strict.accepted,
        },
        "solver_at_2eV": {"fractions": solved["fractions"], "baseline_fractions": baseline_fractions, "relative_residual": solved["relative_residual"], "ArIII_relative_change_vs_baseline": solved["fractions"]["ArIII"] / baseline_fractions["ArIII"] - 1.0},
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
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"], "status": summary["status"], "checks": summary["checks"],
        "ar2_dense": {k: v for k, v in summary["ar2_4d4f_dense"].items() if k not in ("thresholds_eV",)},
        "dataset": summary["dataset"], "solver_at_2eV": summary["solver_at_2eV"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
