# ruff: noqa: E501
"""AKD-80: final acceptance matrix, figure and closeout for the second overnight round."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json

TRACKED_SUMMARY = ROOT / "docs/AKD_80_SECOND_OVERNIGHT_ACCEPTANCE_SUMMARY.json"
SUMMARIES = {
    "AKD_69": "AKD_69_RR_DEFINITION_INTEGRATION_SUMMARY.json",
    "AKD_70": "AKD_70_RR_HIGH_NL_CONVERGENCE_SUMMARY.json",
    "AKD_71": "AKD_71_STATE_RESOLVED_RR_CR_SUMMARY.json",
    "AKD_72": "AKD_72_LOW_ENERGY_DR_PROBE_SUMMARY.json",
    "AKD_73": "AKD_73_RECOMBINATION_LITERATURE_OCR_SUMMARY.json",
    "AKD_74": "AKD_74_GROUND_IONIZATION_ARBITRATION_SUMMARY.json",
    "AKD_75": "AKD_75_DENSE_IONIZATION_DATASET_SUMMARY.json",
    "AKD_76_77": "AKD_76_77_NETWORK_GAPS_SUMMARY.json",
    "AKD_78": "AKD_78_UNIFIED_DATASETS_SUMMARY.json",
    "AKD_79": "AKD_79_MULTICONDITION_CR_SUMMARY.json",
}


def _load(name: str) -> dict[str, Any]:
    return json.loads((ROOT / "docs" / name).read_text(encoding="utf-8"))


def _make_figure(run_dir: Path, s78: dict[str, Any], s79: dict[str, Any]) -> list[dict[str, Any]]:
    from scripts.atm08_13_common import configure_figure_style, save_figure

    configure_figure_style()
    import matplotlib.pyplot as plt

    names = list(s78["datasets"].keys())
    labels = ["A", "B", "C", "D", "E"]
    ref = s79["reference_fixed"]
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.16, right=0.98, top=0.89, bottom=0.27, wspace=0.36)
    x = list(range(len(names)))
    width = 0.25
    for i, (sp, color) in enumerate((("ArI", "#1F4E79"), ("ArII", "#A75425"), ("ArIII", "#2E7D32"))):
        vals = [ref[name][f"fraction_{sp}"] for name in names]
        axes[0].bar([v + (i - 1) * width for v in x], vals, width=width, color=color, label=sp)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels)
    axes[0].set_xlabel("CR dataset scenario")
    axes[0].set_ylabel("charge-state fraction at 2 eV")
    axes[0].set_title("(a) charge fractions", fontsize=7.5)
    axes[0].legend(frameon=False, fontsize=5.8)
    vis = [ref[name]["visible_NIR_300_900_line_sum_W_m2_sr"] * 1e3 for name in names]
    full = [ref[name]["full_band_line_sum_W_m2_sr"] * 1e3 for name in names]
    axes[1].bar([v - 0.18 for v in x], full, width=0.36, color="#5B8DB8", label="full-band (all lines)")
    axes[1].bar([v + 0.18 for v in x], vis, width=0.36, color="#A75425", label="300-900 nm")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(labels)
    axes[1].set_xlabel("CR dataset scenario")
    axes[1].set_ylabel(r"line-sum radiance ($10^{-3}$ W m$^{-2}$ sr$^{-1}$)")
    axes[1].set_title("(b) full vs visible band", fontsize=7.5)
    axes[1].legend(frameon=False, fontsize=5.8)
    return [save_figure(fig, run_dir / "figures", "fig_akd80_model_comparison", "AKD-80 new atomic-data CR dataset comparison at 2 eV")]


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd80", run_id)
    payload = {key: _load(name) for key, name in SUMMARIES.items()}
    s69, s70, s71, s72, s73, s74, s75, s7677, s78, s79 = (payload[k] for k in ("AKD_69", "AKD_70", "AKD_71", "AKD_72", "AKD_73", "AKD_74", "AKD_75", "AKD_76_77", "AKD_78", "AKD_79"))
    ref = s79["reference_fixed"]
    matrix = [
        {"dimension": "RR physical definition, units, channels, integration", "status": "PASS", "evidence": f"AKD-69: 352 unweighted channels; electron counts 17->18; no autoionizing lower levels; Milne median residual {s69['milne_relation']['median_relative_residual']:.2e}; shared-vs-robust max {s69['integration_verification']['channel_shared_vs_robust_max_relative_difference']:.2e}; analytic benchmark errors {max(x['robust_relative_error_vs_analytic'] for x in s69['integration_verification']['analytic_benchmarks']):.2e}; zero-gap test separates shared bridging from robust segment integration."},
        {"dimension": "RR n/l/high-Rydberg convergence", "status": "NOT_CONVERGED", "evidence": f"AKD-70: n<=15 2 eV rate {s70['convergence_rows'][-1]['rr_rate_at_2eV_m3_s']:.4e} m3/s; adjacent n<=12->15 change {100*s70['adjacent_relative_changes'][-1]['relative_change']:+.1f}%; f-channel tier9 change {100*s70['adjacent_relative_changes'][0]['relative_change']:+.1f}%; max temperature step change {100*s70['max_abs_temperature_step_change']:.1f}%; no analytic tail extrapolation validated."},
        {"dimension": "State-resolved RR actually entering CR", "status": "PASS_RESEARCH_CANDIDATE", "evidence": f"AKD-71: 2 old empirical RR processes replaced by {s71['process_replacement']['new_FAC_state_resolved_process_count']} FAC state-resolved channels; datasets via Hub; gross recombination flux change {100*s71['at_2eV_comparison']['difference']['relative_change_gross_recomb_flux']:.1f}%; ArI fraction {s71['at_2eV_comparison']['baseline_empirical_RR']['fractions']['ArI']:.5f}->{s71['at_2eV_comparison']['FAC_state_resolved_RR_candidate']['fractions']['ArI']:.5f}; high-Rydberg unmapped fraction ~40% retained as explicit boundary, not folded into ground."},
        {"dimension": "Low-energy state-resolved DR", "status": "OPEN_UNRESOLVED", "evidence": f"AKD-72: expanded 7-configuration probe, {s72['autoionization']['record_count']} AI records, resonance energy {s72['autoionization']['resonance_energy_min_max_eV'][0]:.2f}-{s72['autoionization']['resonance_energy_min_max_eV'][1]:.2f} eV, 0 records below 4.5 eV; DR branching median {s72['radiative_stabilization']['radiative_branching_median']:.2e}, max {s72['radiative_stabilization']['radiative_branching_max']:.3g}; low-energy DR remains unsupported, independent literature path open."},
        {"dimension": "Literature OCR and data extraction", "status": "PARTIAL_NO_NUMERIC_INGEST", "evidence": f"AKD-73: OCR {payload['AKD_73']['documents'][0]['ocr_pages']}+{payload['AKD_73']['documents'][1]['ocr_pages']} pages; NIFS-054 formulas/citations extracted, graphs not numeric; NIFS-072 scope explicitly excludes Ar-ion papers and numeric table OCR marked unconfirmed; 0 fabricated numeric ingest."},
        {"dimension": "Ar I ground ionization source arbitration", "status": "CONDITIONAL", "evidence": f"AKD-74: dere07 vs ca09 ratio 1-4.5 eV {s74['ratio_ca09_over_dere07_1_to_4p5eV']['min']:.2f}-{s74['ratio_ca09_over_dere07_1_to_4p5eV']['max']:.2f} (2 eV {s74['ratio_ca09_over_dere07_1_to_4p5eV']['at_2eV']:.2f}x); independent sources closer to dere07; dere07 retained baseline, ca09 bound, no source deleted; no experimental arbitration."},
        {"dimension": "Dense-grid ionization and paired TBR", "status": "PASS_RESEARCH_CANDIDATE", "evidence": f"AKD-75: dense-grid FAC/ADF07 4D/4F ratio at 2 eV {s75['ar2_4d4f_dense']['ratio_dense_fac_over_adf07_term_at_2eV']['min']:.3f}-{s75['ar2_4d4f_dense']['ratio_dense_fac_over_adf07_term_at_2eV']['max']:.3f} (median {s75['ar2_4d4f_dense']['ratio_dense_fac_over_adf07_term_at_2eV']['median']:.3f}); paired TBR roundtrip error {s75['process_rebuild']['tbr_roundtrip_max_relative_error']:.1f}; ArIII fraction change vs baseline {100*s75['solver_at_2eV']['ArIII_relative_change_vs_baseline']:+.2f}%."},
        {"dimension": "Key-level/radiative network (4p/T34) and 40+40 gaps", "status": "EXPLICIT_OPEN", "evidence": f"AKD-76/77: selected {s7677['akd76']['threshold_A_selected_upper_state_count']} high-A T34 incoming upper states for next cycle; T34 remains candidate pending review and lacks radiative entry; 40 missing-A + 40 energy-order conflicts remain explicit omissions; no new states/rates fabricated."},
        {"dimension": "Unified Hub datasets A-E", "status": "PASS_RESEARCH_CANDIDATE", "evidence": f"AKD-78: 5 Hub datasets; all research_accepted with warnings and strict rejected; D includes RR+dense sources; E explicit structural bound; counts A=53 levels/122 rad/{s78['datasets']['A_baseline_53state']['kinetic_process_count']} kinetic; D={s78['datasets']['D_RR_plus_dense_ionization_combined']['kinetic_process_count']} kinetic; checks {all(s78['checks'].values())}; no effective_cr_rate mixed={s78['checks']['no_adf11_split']}."},
        {"dimension": "Multi-condition CR, conservation and spectra", "status": "PASS_NUMERICAL_CONDITIONAL", "evidence": f"AKD-79: 7 conditions x 5 datasets; checks all {all(s79['checks'].values())}; full-band and 300-900 nm radiances reported separately; 2 eV D fractions ArI/ArII/ArIII={ref['D_RR_plus_dense_ionization_combined']['fraction_ArI']:.5f}/{ref['D_RR_plus_dense_ionization_combined']['fraction_ArII']:.5f}/{ref['D_RR_plus_dense_ionization_combined']['fraction_ArIII']:.5f}; visible radiance {ref['A_baseline_53state']['visible_NIR_300_900_line_sum_W_m2_sr']:.5f}->{ref['D_RR_plus_dense_ionization_combined']['visible_NIR_300_900_line_sum_W_m2_sr']:.5f} W m-2 sr-1."},
        {"dimension": "Experimental E4-E6 validation", "status": "OPEN", "evidence": "No licensed experimental dataset imported; no E4-E6 claim; EXP-AR-v1.0.0 paused."},
        {"dimension": "Independent read-only review", "status": "OPEN_PENDING", "evidence": "Formal independent review must bind final commit/run ID; no automated reviewed flag."},
    ]
    write_csv(output_dir / "akd80_acceptance_matrix.csv", matrix)
    figures = _make_figure(output_dir, s78, s79)
    hub_checks = {
        name: ((ROOT / row["dataset_path"]).is_file() and sha256_file(ROOT / row["dataset_path"]) == row["dataset_sha256"])
        for name, row in s78["datasets"].items()
    }
    checks = {
        "five_hub_datasets_exist_and_match_sha": len(hub_checks) == 5 and all(hub_checks.values()),
        "no_adf11_split_verified_in_akd78": s78["checks"].get("no_adf11_split") is True,
        "report_marks_experimental_validation_open": any(row["dimension"].startswith("Experimental") and row["status"] == "OPEN" for row in matrix),
    }
    summary = {
        "milestone": "AKD-80 second overnight acceptance matrix and closeout",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "matrix": matrix,
        "acceptance_summary": {
            "rr_definition_units_integration": "PASS",
            "rr_n_l_grid_convergence": "NOT_CONVERGED",
            "state_resolved_rr_cr_dataset": "RESEARCH_CANDIDATE_PASS",
            "low_energy_dr": "OPEN_UNRESOLVED",
            "literature_numeric_ingest": "NONE_VERIFIED",
            "dense_ionization_cr_dataset": "RESEARCH_CANDIDATE_PASS",
            "unified_datasets_A_to_E": "RESEARCH_CANDIDATE_PASS",
            "multi_condition_numerical_closure": "PASS_NUMERICAL_CONDITIONAL",
            "atomic_data_closure": "NOT_CLOSED",
            "physical_credibility": "CONDITIONAL",
            "experimental_validation": "OPEN",
            "independent_review": "OPEN_PENDING",
        },
        "figures": figures,
        "checks": checks,
        "artifact_hashes": {key: sha256_file(ROOT / "docs" / name) for key, name in SUMMARIES.items()},
        "status": "PARTIAL_CLOSED_WITH_EXPLICIT_GAPS",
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
        "acceptance_summary": summary["acceptance_summary"], "matrix_count": len(summary["matrix"]), "matrix_statuses": {row["dimension"]: row["status"] for row in summary["matrix"]},
        "figures": summary["figures"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
