# ruff: noqa: E501
"""AKD-66: full acceptance matrix, fresh-check evidence consolidation and paper-level summary figures."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json

TRACKED_SUMMARY = ROOT / "docs/AKD_66_ACCEPTANCE_MATRIX_SUMMARY.json"


def _load(name: str) -> dict[str, Any]:
    return json.loads((ROOT / "docs" / name).read_text(encoding="utf-8"))


def _make_figures(run_dir: Path, summary65: dict[str, Any]) -> list[dict[str, Any]]:
    from scripts.atm08_13_common import configure_figure_style, save_figure

    configure_figure_style()
    import matplotlib.pyplot as plt

    summary57 = _load("AKD_57_RR_GRADED_CONFIG_SUMMARY.json")
    scan_path = ROOT / summary65["output_root"] / "akd65_te_scan.csv"
    import csv

    with scan_path.open(encoding="utf-8", newline="") as stream:
        scan_rows = list(csv.DictReader(stream))
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.16, right=0.98, top=0.89, bottom=0.27, wspace=0.36)
    tiers = [row["tier"].replace("tier0_", "0:").replace("tier1_", "1:").replace("tier2_", "2:").replace("tier3_", "3:").replace("tier4_", "4:") for row in summary57["convergence_rows"]]
    rates = [row["rr_rate_at_2eV_m3_s"] * 1e19 for row in summary57["convergence_rows"]]
    axes[0].plot(range(len(tiers)), rates, "o-", ms=3.5, lw=1.2, color="#1F4E79")
    axes[0].set_xticks(range(len(tiers)))
    axes[0].set_xticklabels(tiers, fontsize=5.6, rotation=15)
    axes[0].set_xlabel("graded configuration tier")
    axes[0].set_ylabel(r"RR rate at 2 eV ($10^{-19}$ m$^3$ s$^{-1}$)")
    axes[0].set_title("(a) FAC graded-configuration RR", fontsize=7.5)
    axes[0].annotate(f"last step {100.0 * summary57['last_step_relative_change']:+.1f}%\nnot converged", xy=(len(rates) - 1, rates[-1]), xytext=(1.2, rates[-1] * 0.72), fontsize=5.8, arrowprops={"arrowstyle": "->", "lw": 0.6})
    for dataset, color, marker, ls in (("baseline_53state", "#1F4E79", "o", "-"), ("recommended_research_candidate", "#A75425", "s", "--")):
        for mode, alpha in (("fixed_ne", 1.0), ("quasineutral", 0.55)):
            rows = [r for r in scan_rows if r["dataset"] == dataset and r["mode"] == mode]
            axes[1].plot([float(r["te_eV"]) for r in rows], [float(r["fraction_ArIII"]) for r in rows], marker=marker, ms=2.5, lw=1.0, ls=ls, alpha=alpha, color=color, label=f"{dataset.split('_')[0]}-{mode}")
    axes[1].axhline(0.10, color="#666666", lw=0.7, ls=":")
    axes[1].axhline(0.05, color="#999999", lw=0.7, ls=":")
    axes[1].set_yscale("log")
    axes[1].set_xlabel("electron temperature (eV)")
    axes[1].set_ylabel("Ar III boundary fraction")
    axes[1].set_title("(b) working domain scan", fontsize=7.5)
    axes[1].legend(frameon=False, fontsize=4.8, loc="lower right")
    return [save_figure(fig, run_dir / "figures", "fig_akd66_acceptance", "AKD-66 FAC RR tier convergence and multi-condition Ar III working-domain scan")]


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd66", run_id)
    summary57 = _load("AKD_57_RR_GRADED_CONFIG_SUMMARY.json")
    summary58 = _load("AKD_58_FAC_DR_FEASIBILITY_SUMMARY.json")
    summary59 = _load("AKD_59_CASCADE_EFFECTIVE_COMPARISON_SUMMARY.json")
    summary60 = _load("AKD_60_GROUND_IONIZATION_ARBITRATION_SUMMARY.json")
    summary61 = _load("AKD_61_AR1_4S4P_FAC_IONIZATION_SUMMARY.json")
    summary62 = _load("AKD_62_AR2_4D4F_IONIZATION_SUMMARY.json")
    summary63 = _load("AKD_63_KEY_LEVELS_RADIATIVE_NETWORK_SUMMARY.json")
    summary64 = _load("AKD_64_TRACEABLE_DATASETS_SUMMARY.json")
    summary65 = _load("AKD_65_MULTICONDITION_CR_SUMMARY.json")
    summary67 = _load("AKD_67_RR_RYDBERG_TAIL_SUMMARY.json")
    summary68 = _load("AKD_68_DENSE_CI_GRID_SUMMARY.json")
    summary13 = _load("ADH_13_DATASET_BINDING_SUMMARY.json")
    summary15 = _load("ADH_15_QUALITY_GATE_SUMMARY.json")
    matrix = [
        {
            "dimension": "data_coverage_and_source_credibility",
            "status": "CONDITIONAL",
            "evidence": "4 traceable Hub datasets (baseline, recommended, low/high uncertainty); baseline quality-gate research state accepted with warnings, strict rejected; 40 missing-A and 40 energy-order conflicts explicitly omitted; no silent filling.",
            "run_ids": [summary64["run_id"], summary15["run_id"], summary63["run_id"]],
            "gaps": ["40 NIST missing-A pairs", "40 ADF/NIST energy-order conflicts", "state-resolved low-energy Ar II->Ar I DR missing"],
        },
        {
            "dimension": "state_and_process_identity",
            "status": "CONDITIONAL_PASS",
            "evidence": "Baseline 53 states / 122 radiative / 1368 kinetic processes reproduced; ADH-13 provenance binding checks true; AKD-61 complete 14/14 4s/4p mapping and AKD-62 8/8 4D/4F mapping are research-candidate bijections; T34 remains pending human review with reported missing radiative entry.",
            "run_ids": [summary13["run_id"], summary61["run_id"], summary62["run_id"], summary63["run_id"]],
            "gaps": ["4p mapping human approval pending", "T34 identity and radiative entry pending", "no production admission"],
        },
        {
            "dimension": "cross_section_and_rate_convergence",
            "status": "CONDITIONAL_OPEN",
            "evidence": (
                f"FAC RR tier4/tier3 last adjacent change {100.0 * summary57['last_step_relative_change']:+.1f}% (no plateau); "
                f"AKD-61 55/17-state median ratio {summary61['configuration_convergence']['ratio_55state_over_17state_at_2eV']['median']:.3f}; "
                f"AKD-62 large/small median ratio {summary62['basis_convergence']['ratio_large_over_small_at_2eV']['median']:.3f}; "
                f"AKD-60 ground ionization source spread retained (ALADDIN/ADF07 ratio at 2 eV {summary60['at_2eV']['nifs_aladdin_ar1_ratio_to_adf07_dere07']:.3f}); "
                f"AKD-67 extended RR to n<=10: 2 eV rate {summary67['tiers']['tier8_10sp9d']['rr_rate_at_2eV_m3_s']:.3e} m3/s, last step {100.0 * summary67['last_step_relative_change']:+.2f}% (still not converged); "
                f"AKD-68 dense 32-point CI grid raised printed-grid/internal rate agreement to Ar I {summary68['results']['ar1_4s4p']['dense_printed_grid_over_cir_internal']['median']:.3f} and Ar II {summary68['results']['ar2_4d4f']['dense_printed_grid_over_cir_internal']['median']:.3f}, with Ar II 4D/4F internal rates +{100.0 * (summary68['results']['ar2_4d4f']['dense_vs_default_rate_ratio_at_2eV']['median'] - 1.0):.1f}% vs default grid; "
                "AKD-58 low-energy DR pilot found no resonances in 1-4.5 eV."
            ),
            "run_ids": [summary57["run_id"], summary60["run_id"], summary61["run_id"], summary62["run_id"], summary67["run_id"], summary68["run_id"]],
            "gaps": ["RR Rydberg boundary beyond n<=10", "low-energy DR", "ionization source-model spread", "dense-grid Ar II 4D/4F systematic uncertainty"],
        },
        {
            "dimension": "detailed_balance_and_analytic_limits",
            "status": "PASS_WITH_WARNINGS",
            "evidence": (
                f"ADH-15 baseline median collisional detailed-balance abs-ln residual {summary15['dataset_reports']['baseline']['research_scenario']['metrics']['detailed_balance_median_abs_ln_residual']:.6f} (warning threshold ln2); "
                f"AKD-62 TBR pairing round-trip max relative error {summary62['paired_process_scenarios']['FAC_4D4F_raw']['tbr_pairing']['tbr_roundtrip_max_relative_error']:.1f}; "
                "AKD-47 analytic Boltzmann/Saha checks PASS; AKD-65 paired uncertainty factors preserve both pair directions."
            ),
            "run_ids": [summary15["run_id"], summary62["run_id"], summary65["run_id"]],
            "gaps": ["ADF/NIST energy-gap differences remain systematic uncertainty"],
        },
        {
            "dimension": "particle_and_charge_conservation",
            "status": "PASS_NUMERICAL",
            "evidence": (
                f"AKD-65 reference fixed-ne residual {summary65['reference_fixed_ne']['relative_residual']:.3e}, total density error {summary65['reference_fixed_ne']['total_density_relative_error']:.3e}; "
                f"quasineutral charge error {summary65['reference_quasineutral']['charge_neutrality_relative_error']:.3e} at ne={summary65['reference_quasineutral']['ne_m3']:.3e} m^-3; "
                "transient mass projection errors below 1e-6 per step."
            ),
            "run_ids": [summary65["run_id"], summary64["run_id"]],
            "gaps": ["numerical conservation does not imply scientific data closure"],
        },
        {
            "dimension": "photon_and_energy_integral_conservation",
            "status": "PASS_NUMERICAL",
            "evidence": (
                f"AKD-65 line-sum vs radiative energy-flux relative error reference {summary65['reference_fixed_ne']['flux_and_spectrum']['line_sum_over_energy_flux_expected_relative_error']:.3e}, "
                f"low-T {summary65['low_T_low_density']['flux_and_spectrum']['line_sum_over_energy_flux_expected_relative_error']:.3e}; "
                f"visible/NIR line count {summary65['reference_fixed_ne']['flux_and_spectrum']['visible_NIR_line_count']}, total visible radiance {summary65['reference_fixed_ne']['flux_and_spectrum']['total_visible_NIR_radiance_W_m2_sr']:.6e} W m^-2 sr^-1."
            ),
            "run_ids": [summary65["run_id"]],
            "gaps": ["line-of-sight plasma homogeneity and instrument calibration are separate"],
        },
        {
            "dimension": "level_set_and_transient_convergence",
            "status": "CONDITIONAL",
            "evidence": "AKD-65 transient relaxation 0->100 s reaches steady within ~1e-7 for baseline and recommended; level-set convergence remains conditional because added 4p states/T34 are incomplete and reduced-state-layer tests miss required lines.",
            "run_ids": [summary65["run_id"], summary63["run_id"], summary61["run_id"]],
            "gaps": ["complete 4p 2D*/2P* network", "T34 radiative entry and collision completeness", "full level-set convergence budget not closed"],
        },
        {
            "dimension": "model_sensitivity_to_sources",
            "status": "QUANTIFIED_CONDITIONAL",
            "evidence": (
                f"AKD-64 structural scenarios at 2 eV: baseline ArIII {summary64['datasets']['baseline_53state']['solver_at_2eV']['fractions']['ArIII']:.4f}, "
                f"recommended {summary64['datasets']['recommended_research_candidate']['solver_at_2eV']['fractions']['ArIII']:.4f}, "
                f"low-recomb {summary64['datasets']['uncertainty_low_recombination']['solver_at_2eV']['fractions']['ArIII']:.4f}, "
                f"high-recomb {summary64['datasets']['uncertainty_high_recombination']['solver_at_2eV']['fractions']['ArIII']:.4f}; "
                "AKD-65 paired uncertainty intervals computed separately; structural scenarios are not statistical confidence intervals."
            ),
            "run_ids": [summary64["run_id"], summary65["run_id"], summary60["run_id"]],
            "gaps": ["source-model spread dominates absolute populations/radiances", "4D/4F and low-energy recombination uncertainty remain open"],
        },
        {
            "dimension": "external_independent_data_comparison",
            "status": "PARTIAL",
            "evidence": (
                f"ADF07 vs ADF07-ca09 Ar I ground ratio at 2 eV {summary60['arbitration_findings']['adf07_dere07_vs_ca09_at_2eV']['ratio_ca09_over_dere07']:.2f}; "
                f"AKD-59 NIFS Milne RR proxy interval {summary59['at_2eV']['nifs_milne_rr_low_m3_s']:.3e}..{summary59['at_2eV']['nifs_milne_rr_high_m3_s']:.3e} m3/s vs FAC tier4 {summary59['at_2eV']['fac_rr_tier4_grade_config_m3_s']:.3e}; "
                f"AKD-62 FAC raw/ADF07 4D/4F ratio range {summary62['fac_vs_adf07']['ratio_fac_raw_over_adf07_term_at_2eV']['min']:.3f}-{summary62['fac_vs_adf07']['ratio_fac_raw_over_adf07_term_at_2eV']['max']:.3f}; "
                "FAC DRFit benchmark retained only as independent fit."
            ),
            "run_ids": [summary59["run_id"], summary60["run_id"], summary62["run_id"]],
            "gaps": ["no state-resolved low-energy Ar II->Ar I DR dataset", "no licensed experimental calibration dataset"],
        },
        {
            "dimension": "experimental_validation_E4_E6",
            "status": "OPEN",
            "evidence": "No licensed experimental dataset imported; no E4-E6 claim; EXP-AR-v1.0.0 remains paused/read-only.",
            "run_ids": [],
            "gaps": ["experimental spectra/calibration data unavailable in project scope"],
        },
        {
            "dimension": "independent_read_only_review",
            "status": "OPEN_PENDING",
            "evidence": "Automated checks and script outputs are self-consistent; a fresh read-only independent review bound to the final commit/run ID remains required; scripts do not auto-mark reviewed.",
            "run_ids": [],
            "gaps": ["fresh independent review pending"],
        },
        {
            "dimension": "closed_loop_status",
            "status": "PARTIAL_CLOSED",
            "evidence": (
                "Mathematical/numerical closure: PASS (conservation/transient/spectrum). "
                "Atomic data closure: NOT CLOSED (FAC RR Rydberg boundary not plateaued, low-energy DR unresolved, Ar II 4D/4F theory spread, Ar I 4s/4p absolute candidate). "
                "Physical credibility: CONDITIONAL (source/working-domain spread retained). "
                "Experimental validation: OPEN."
            ),
            "run_ids": [summary57["run_id"], summary58["run_id"], summary59["run_id"], summary60["run_id"], summary61["run_id"], summary62["run_id"], summary63["run_id"], summary64["run_id"], summary65["run_id"]],
            "gaps": ["do not claim unified CR model is fully closed; source scenarios and bounds remain explicit"],
        },
    ]
    write_csv(output_dir / "akd66_acceptance_matrix.csv", matrix)
    figures = _make_figures(output_dir, summary65)
    summary = {
        "milestone": "AKD-66 acceptance matrix and closed-loop research verdict",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "matrix": matrix,
        "acceptance_summary": {
            "numerical_closure": "PASS",
            "atomic_data_closure": "NOT_CLOSED",
            "physical_credibility": "CONDITIONAL",
            "experimental_validation": "OPEN",
            "independent_review": "OPEN_PENDING",
        },
        "figures": figures,
        "repo_checks": (
            {
                **json.loads((ROOT / "docs/AKD_66_REPO_CHECKS.json").read_text(encoding="utf-8")),
                "repo_checks_file": "docs/AKD_66_REPO_CHECKS.json",
                "repo_checks_file_sha256": sha256_file(ROOT / "docs/AKD_66_REPO_CHECKS.json"),
            }
            if (ROOT / "docs/AKD_66_REPO_CHECKS.json").is_file()
            else {"available": False, "reason": "docs/AKD_66_REPO_CHECKS.json not generated"}
        ),
        "report_path": "docs/AKD_66_FINAL_RESEARCH_REPORT.zh.md",
        "artifact_hashes": {
            "AKD_57": sha256_file(ROOT / "docs/AKD_57_RR_GRADED_CONFIG_SUMMARY.json"),
            "AKD_58": sha256_file(ROOT / "docs/AKD_58_FAC_DR_FEASIBILITY_SUMMARY.json"),
            "AKD_59": sha256_file(ROOT / "docs/AKD_59_CASCADE_EFFECTIVE_COMPARISON_SUMMARY.json"),
            "AKD_60": sha256_file(ROOT / "docs/AKD_60_GROUND_IONIZATION_ARBITRATION_SUMMARY.json"),
            "AKD_61": sha256_file(ROOT / "docs/AKD_61_AR1_4S4P_FAC_IONIZATION_SUMMARY.json"),
            "AKD_62": sha256_file(ROOT / "docs/AKD_62_AR2_4D4F_IONIZATION_SUMMARY.json"),
            "AKD_63": sha256_file(ROOT / "docs/AKD_63_KEY_LEVELS_RADIATIVE_NETWORK_SUMMARY.json"),
            "AKD_64": sha256_file(ROOT / "docs/AKD_64_TRACEABLE_DATASETS_SUMMARY.json"),
            "AKD_65": sha256_file(ROOT / "docs/AKD_65_MULTICONDITION_CR_SUMMARY.json"),
            "AKD_67": sha256_file(ROOT / "docs/AKD_67_RR_RYDBERG_TAIL_SUMMARY.json"),
            "AKD_68": sha256_file(ROOT / "docs/AKD_68_DENSE_CI_GRID_SUMMARY.json"),
            "ADH_13": sha256_file(ROOT / "docs/ADH_13_DATASET_BINDING_SUMMARY.json"),
            "ADH_14": sha256_file(ROOT / "docs/ADH_14_FAC_REPRODUCIBILITY_SUMMARY.json"),
            "ADH_15": sha256_file(ROOT / "docs/ADH_15_QUALITY_GATE_SUMMARY.json"),
        },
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
        "run_id": summary["run_id"],
        "output_root": summary["output_root"],
        "elapsed_s": summary["elapsed_s"],
        "acceptance_summary": summary["acceptance_summary"],
        "matrix_statuses": {row["dimension"]: row["status"] for row in summary["matrix"]},
        "figures": summary["figures"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
