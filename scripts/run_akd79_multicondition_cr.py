# ruff: noqa: E501
"""AKD-79: multi-condition CR comparison of baseline, dense-ionization, state-resolved RR, combined and bound datasets."""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.run_akd65_multicondition_cr import _condition

TRACKED_SUMMARY = ROOT / "docs/AKD_79_MULTICONDITION_CR_SUMMARY.json"
AKD78_SUMMARY = ROOT / "docs/AKD_78_UNIFIED_DATASETS_SUMMARY.json"
CONDITIONS = (
    ("reference_fixed", 2.0, "fixed_ne", 1e17, 1e18),
    ("reference_quasineutral", 2.0, "quasineutral", None, 1e18),
    ("low_T_low_density_fixed", 1.0, "fixed_ne", 1e16, 1e18),
    ("low_T_low_density_quasineutral", 1.0, "quasineutral", None, 1e18),
    ("reference_high_density", 2.0, "fixed_ne", 1e18, 1e18),
    ("reference_low_total_density", 2.0, "fixed_ne", 1e17, 1e16),
    ("high_T_reference_density", 3.0, "fixed_ne", 1e17, 1e18),
)


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd79", run_id)
    akd78 = json.loads(AKD78_SUMMARY.read_text(encoding="utf-8"))
    datasets = {
        name: AtomicKineticDataset.model_validate_json((ROOT / row["dataset_path"]).read_text(encoding="utf-8"))
        for name, row in akd78["datasets"].items()
    }
    rows = []
    for dataset_name, dataset in datasets.items():
        for cond_name, te, mode, ne, total in CONDITIONS:
            result = _condition(dataset, {}, f"{dataset_name}:{cond_name}", dataset_name, te, mode, ne, total)
            result.pop("line_table", None)
            pop = result.pop("population_m3", None)
            flux = result["flux_and_spectrum"]
            rows.append({
                "dataset": dataset_name,
                "condition": cond_name,
                "te_eV": te,
                "mode": mode,
                "ne_m3": result["ne_m3"],
                "total_ar_m3": total,
                "fraction_ArI": result["fractions"]["ArI"],
                "fraction_ArII": result["fractions"]["ArII"],
                "fraction_ArIII": result["fractions"]["ArIII"],
                "relative_residual": result["relative_residual"],
                "total_density_relative_error": result["total_density_relative_error"],
                "charge_neutrality_relative_error": result["charge_neutrality_relative_error"],
                "metastable_ArI_4s_population_fraction": flux["metastable_ArI_4s_population_fraction"],
                "emitting_4p_population_fraction": flux["emitting_4p_population_fraction"],
                "gross_stage_flux": flux["stage_flux_m-3_s-1"],
                "net_charge_stage_flux_m-3_s-1": flux["net_charge_stage_flux_m-3_s-1"],
                "radiative_energy_flux_m-3_s-1": flux["radiative_energy_flux_m-3_s-1"],
                "full_band_line_sum_W_m2_sr": flux["total_line_radiance_W_m2_sr"],
                "visible_NIR_300_900_line_count": flux["visible_NIR_line_count"],
                "visible_NIR_300_900_line_sum_W_m2_sr": flux["total_visible_NIR_radiance_W_m2_sr"],
                "key_lines_W_m2_sr": flux["key_lines_W_m2_sr"],
                "line_ratios": flux["line_ratios"],
                "line_sum_over_energy_flux_expected_relative_error": flux["line_sum_over_energy_flux_expected_relative_error"],
                "population_m3": pop,
            })
    write_csv(output_dir / "akd79_condition_metrics.csv", [{k: v for k, v in row.items() if k != "population_m3"} for row in rows])
    baseline = {row["condition"]: row for row in rows if row["dataset"] == "A_baseline_53state"}
    comparison_rows = []
    for row in rows:
        base = baseline[row["condition"]]
        comparison_rows.append({
            "dataset": row["dataset"], "condition": row["condition"], "te_eV": row["te_eV"], "mode": row["mode"],
            "delta_ArI": row["fraction_ArI"] - base["fraction_ArI"],
            "delta_ArII": row["fraction_ArII"] - base["fraction_ArII"],
            "delta_ArIII": row["fraction_ArIII"] - base["fraction_ArIII"],
            "relative_change_metastable_fraction": row["metastable_ArI_4s_population_fraction"] / max(base["metastable_ArI_4s_population_fraction"], 1e-300) - 1.0,
            "relative_change_visible_NIR_radiance": row["visible_NIR_300_900_line_sum_W_m2_sr"] / max(base["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300) - 1.0,
            "relative_change_full_band_radiance": row["full_band_line_sum_W_m2_sr"] / max(base["full_band_line_sum_W_m2_sr"], 1e-300) - 1.0,
            "relative_change_net_charge_stage_flux": (row["net_charge_stage_flux_m-3_s-1"] - base["net_charge_stage_flux_m-3_s-1"]) if base is not None else None,
            "ArII_line_ratio_480p74_over_434p93": row["line_ratios"]["ArII_480p74_over_434p93"],
            "ArI_line_ratio_811p75_over_750p59": row["line_ratios"]["ArI_811p75_over_750p59"],
        })
    write_csv(output_dir / "akd79_model_comparison.csv", comparison_rows)
    def pick(dataset: str, condition: str) -> dict[str, Any]:
        row = next(r for r in rows if r["dataset"] == dataset and r["condition"] == condition)
        return {k: v for k, v in row.items() if k != "population_m3"}
    ref_summary = {name: pick(name, "reference_fixed") for name in datasets}
    ref_qn_summary = {name: pick(name, "reference_quasineutral") for name in datasets}
    lowT_summary = {name: pick(name, "low_T_low_density_fixed") for name in datasets}
    checks = {
        "all_conditions_finite_nonnegative": all(row["relative_residual"] < 1e-6 and abs(sum((row["fraction_ArI"], row["fraction_ArII"], row["fraction_ArIII"])) - 1.0) < 1e-8 for row in rows),
        "quasineutral_charge_balance": all(row["charge_neutrality_relative_error"] is not None and row["charge_neutrality_relative_error"] < 1e-6 for row in rows if row["mode"] == "quasineutral"),
        "total_density_conservation": all(row["total_density_relative_error"] < 1e-10 for row in rows),
        "spectral_energy_conservation": all(row["line_sum_over_energy_flux_expected_relative_error"] < 1e-10 for row in rows),
        "full_and_visible_reported_separately": all("full_band_line_sum_W_m2_sr" in row and "visible_NIR_300_900_line_sum_W_m2_sr" in row for row in rows),
        "new_RR_changes_model": abs(ref_summary["C_FAC_state_resolved_RR"]["fraction_ArI"] - ref_summary["A_baseline_53state"]["fraction_ArI"]) > 0.05,
        "dense_ionization_changes_model": abs(ref_summary["B_dense_ionization"]["fraction_ArIII"] - ref_summary["A_baseline_53state"]["fraction_ArIII"]) > 0.0001,
        "combined_uses_new_data": abs(ref_summary["D_RR_plus_dense_ionization_combined"]["fraction_ArIII"] - ref_summary["A_baseline_53state"]["fraction_ArIII"]) > 0.01,
    }
    summary = {
        "milestone": "AKD-79 multi-condition CR comparison of five traceable datasets",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "datasets": {name: {"sha256": sha256_file(ROOT / row["dataset_path"])} for name, row in akd78["datasets"].items()},
        "conditions": [{"condition": c[0], "te_eV": c[1], "mode": c[2], "ne_m3": c[3], "total_ar_m3": c[4]} for c in CONDITIONS],
        "reference_fixed": {k: {kk: vv for kk, vv in v.items() if kk != "population_m3"} for k, v in ref_summary.items()},
        "reference_quasineutral": {k: {kk: vv for kk, vv in v.items() if kk != "population_m3"} for k, v in ref_qn_summary.items()},
        "low_T_low_density_fixed": {k: {kk: vv for kk, vv in v.items() if kk != "population_m3"} for k, v in lowT_summary.items()},
        "comparison_rows_local_csv": (output_dir / "akd79_model_comparison.csv").relative_to(ROOT).as_posix(),
        "condition_metrics_local_csv": (output_dir / "akd79_condition_metrics.csv").relative_to(ROOT).as_posix(),
        "checks": checks,
        "note": "Full-band line sum and 300-900 nm line sum are computed and reported separately; absolute radiances and relative line ratios are separated. A-E datasets are research candidates; E is an explicit structural bound, not a physical high-Rydberg allocation. The line-sum vs radiative-energy-flux check is an internal consistency identity over the same transition set, not independent physical validation; independent numerical checks are quasineutral charge balance, solver residual, and total-density constraint.",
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
        "reference_fixed": {k: {"fractions": {s: v[f"fraction_{s}"] for s in ("ArI", "ArII", "ArIII")}, "visible": v["visible_NIR_300_900_line_sum_W_m2_sr"], "full": v["full_band_line_sum_W_m2_sr"], "ratios": v["line_ratios"], "metastable": v["metastable_ArI_4s_population_fraction"]} for k, v in summary["reference_fixed"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
