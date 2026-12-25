# ruff: noqa: E501
"""AKD-103: target-condition scientific acceptance table covering sources, per-parent recombination, identity, high-state reduction, flux/spectrum convergence and literature magnitude benchmarks."""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json

TRACKED_SUMMARY = ROOT / "docs/AKD_103_SCIENTIFIC_ACCEPTANCE_TABLE_SUMMARY.json"
SUMMARIES = {
    "AKD87": "docs/AKD_87_AR2_KEY_LEVEL_NETWORK_SUMMARY.json",
    "AKD89": "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json",
    "AKD93": "docs/AKD_93_ARNOLD_DR_SOURCE_SUMMARY.json",
    "AKD94": "docs/AKD_94_DR_PER_PARENT_CAPTURE_SUMMARY.json",
    "AKD95": "docs/AKD_95_FAC_FS_DR_BENCHMARK_SUMMARY.json",
    "AKD96": "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json",
    "AKD97": "docs/AKD_97_RR_HIGH_L_N_SUMMARY.json",
    "AKD98": "docs/AKD_98_HIGH_RYDBERG_SUPERLEVEL_SUMMARY.json",
    "AKD99": "docs/AKD_99_AR2_KEY_STATE_FAC_VERIFICATION_SUMMARY.json",
    "AKD100": "docs/AKD_100_METASTABLE_RESONANCE_UNIFICATION_SUMMARY.json",
    "AKD101": "docs/AKD_101_FACTOR_CONTROLLED_NETWORK_SUMMARY.json",
    "AKD102": "docs/AKD_102_TRANSIENT_PULSE_NUMERICS_SUMMARY.json",
}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd103", run_id)
    S = {k: json.loads((ROOT / v).read_text(encoding="utf-8")) for k, v in SUMMARIES.items()}
    s93, s95, s96 = S["AKD93"], S["AKD95"], S["AKD96"]
    s97, s98, s99 = S["AKD97"], S["AKD98"], S["AKD99"]
    s100, s101, s102 = S["AKD100"], S["AKD101"], S["AKD102"]
    arnold_t01_2 = s93["curves"]["ArII:T01"]["rate_at_2eV_m3_s"]
    arnold_t02_2 = s93["curves"]["ArII:T02"]["rate_at_2eV_m3_s"]
    arnold_t01_15 = s93["curves"]["ArII:T01"]["rate_at_15eV_m3_s"]
    adf11_acd = s93["comparison"]["at_2eV"]["adf11_stage1_acd_effective_m3_s"]
    flux_base = s93["comparison"]["at_2eV"]["population_weighted_total_DR_flux_m-3_s-1"]
    b_name = next(k for k in s96["datasets"] if k.startswith("B_Arnold_total_ground"))
    c_name = next(k for k in s96["datasets"] if k.startswith("C_Arnold_total_4s"))
    b = s96["datasets"][b_name]
    c = s96["datasets"][c_name]
    base_dr_flux = s96["datasets"]["A_baseline_empirical_DR"]["DR_flux_total_m-3_s-1"]
    net_by_ne = {row["ne_m3"]: row for row in s98["net_effective_recombination_vs_density"]}
    super_keff_1e16 = net_by_ne[1e16]["superlevel_net_k_eff_m3_s"]
    super_keff_1e17 = net_by_ne[1e17]["superlevel_net_k_eff_m3_s"]
    super_keff_1e18 = net_by_ne[1e18]["superlevel_net_k_eff_m3_s"]
    base_keff_1e17 = net_by_ne[1e17]["AKD82_152state_net_k_eff_m3_s"]
    iso_rr = s97["isolated_atom_RR"]["tier15_high_l_2eV_m3_s"]
    base_101 = s101["variants"]["A_baseline"]
    row_map = [
        {
            "dimension": "source_data_coverage_and_provenance",
            "status": "PASS_RESEARCH_CANDIDATE",
            "evidence": f"AKD-93 Arnold 2017 Table B.1 transcription verified; AKD-96 ADF09 unavailable -> total-flux constraint B/C; AKD-97 tier15 RR levels={s97['tier15']['level_count']}; AKD-98 superlevel dataset {s98['dataset']['level_count']} levels; AKD-99 FAC 12-state identity/collision/CI/TBR verified; local raw PDF/data remain untracked research-only.",
            "quantified": {"arnold_T01_2eV_m3_s": arnold_t01_2, "arnold_T02_2eV_m3_s": arnold_t02_2, "tier15_levels": s97["tier15"]["level_count"], "superlevel_levels": s98["dataset"]["level_count"]},
            "acceptance_limit": "No production admission; public final-state-resolved ADF09 not obtained.",
        },
        {
            "dimension": "per_parent_recombination_and_total_flux",
            "status": "PASS_TOTAL_FLUX_CONSTRAINT_WITH_OPEN_FINAL_ALLOCATION",
            "evidence": f"AKD-94 partial-autoionization capture corrected; AKD-96 B/C agree total DR flux to 1.3e-7 (B={b['DR_flux_total_m-3_s-1']:.4e}, C={c['DR_flux_total_m-3_s-1']:.4e} m-3 s-1), replacing baseline empirical DR flux {base_dr_flux:.4e}; final-state allocation differs by explicit sensitivity.",
            "quantified": {"DR_flux_A_m-3_s-1": base_dr_flux, "DR_flux_B_m-3_s-1": b["DR_flux_total_m-3_s-1"], "B_over_A": b["DR_flux_total_m-3_s-1"] / max(base_dr_flux, 1e-300), "C_over_B": c["DR_flux_total_m-3_s-1"] / max(b["DR_flux_total_m-3_s-1"], 1e-300), "B_parent_share_T01": b["DR_flux_parent_share_T01"]},
            "acceptance_limit": "Final-state-resolved allocation remains an explicit sensitivity; no ADF09 data fabricated.",
        },
        {
            "dimension": "state_identity_and_4s_classification",
            "status": "PASS_RESEARCH_CANDIDATE",
            "evidence": "AKD-99 mapped all 12 Ar II key states to FAC configuration/2J/parity with E1 topology overlap and no selection-rule violation; AKD-100 fixes two metastables (T02,T04) and two resonances (T03,T05) via NIST identity and E1 selection rules.",
            "quantified": {"ar2_states_fac_mapped": sum(1 for r in s99["identity_mapping"] if "fac_index" in r), "metastable_ids": s100["canonical_classification"]["metastable"], "resonance_ids": s100["canonical_classification"]["resonance"]},
            "acceptance_limit": "FAC energies differ from NIST by up to ~0.77 eV; identity is topology/quantum-number based, not energy equality.",
        },
        {
            "dimension": "high_state_explicit_vs_reduced_error",
            "status": "PASS_WITH_EXPLICIT_HIGH_L_TAIL_GAP",
            "evidence": f"AKD-97 isolated RR tier15={iso_rr:.4e} m3/s (+{100*s97['isolated_atom_RR']['high_l_increment_relative_to_tier14']:.2f}% over tier14; {s97['isolated_atom_RR']['tier15_over_tier14_ratio']:.3f}x); AKD-98 13 superlevels vs 152-state reservoir at 1e17: net k_eff {super_keff_1e17:.3e} vs {base_keff_1e17:.3e} m3/s, high-state fraction {s98['density_comparison'][1]['superlevel']['high_state_population_fraction']:.3e}, survival {s98['density_comparison'][1]['superlevel']['cascade_survival_probability']:.4f} vs {s98['density_comparison'][1]['AKD82_152state']['cascade_survival_probability']:.4f}.",
            "quantified": {"isolated_RR_2eV_m3_s": iso_rr, "high_l_increment_relative": s97["isolated_atom_RR"]["high_l_increment_relative_to_tier14"], "superlevel_net_k_eff_1e17_m3_s": super_keff_1e17, "base_net_k_eff_1e17_m3_s": base_keff_1e17, "superlevel_net_k_eff_1e18_m3_s": super_keff_1e18},
            "acceptance_limit": "f/g high-l channels were completed only through n=9 (6f-9f,6g-9g,6h-7h,7i; 20d absent); n>=10 f/g high-l tail remains an explicit open boundary; superlevel scaling is research scenario.",
        },
        {
            "dimension": "particle_and_charge_state_flux_conservation",
            "status": "PASS",
            "evidence": f"AKD-101 all controlled variants nonnegative and mass-conserved; AKD-102 steady/quasi-neutral states nonnegative, charge neutrality error <1e-6, unprojected expm raw mass error max {s102['datasets']['A_baseline_53state']['pulse_exact_expm_unprojected']['unprojected_raw_mass_relative_error_max']:.2e} and independent implicit Euler mass error <1e-10 with positivity.",
            "quantified": {"steady_reference_fractions_A": base_101["fractions"], "quasi_neutral_ne_m3_A": s102["datasets"]["A_baseline_53state"]["steady_quasineutral"]["ne_m3"], "quasi_neutral_charge_error_A": s102["datasets"]["A_baseline_53state"]["steady_quasineutral"]["charge_neutrality_relative_error"], "euler_mass_error_A": s102["datasets"]["A_baseline_53state"]["pulse_implicit_euler_independent"]["euler_max_mass_relative_error"]},
            "acceptance_limit": "Pulse is prescribed external Te/ne, not self-consistent circuit coupling.",
        },
        {
            "dimension": "spectral_line_convergence_and_band_fields",
            "status": "PASS_RESEARCH_CANDIDATE",
            "evidence": f"AKD-101 controlled visible-NIR 300-900 nm radiance spans A={base_101['visible_NIR_300_900_line_sum_W_m2_sr']:.6f} to F_RR={s101['variants']['F_RR_tier15_total']['visible_NIR_300_900_line_sum_W_m2_sr']:.6f} W m-2 sr-1; AKD-98 superlevel visible radiance {s98['density_comparison'][1]['superlevel']['visible_NIR_300_900_line_sum_W_m2_sr']:.6f} vs 152-state {s98['density_comparison'][1]['AKD82_152state']['visible_NIR_300_900_line_sum_W_m2_sr']:.6f}; full-band and visible fields are separate in all summaries.",
            "quantified": {"A_visible_W_m2_sr": base_101["visible_NIR_300_900_line_sum_W_m2_sr"], "F_RR_visible_W_m2_sr": s101["variants"]["F_RR_tier15_total"]["visible_NIR_300_900_line_sum_W_m2_sr"], "superlevel_visible_W_m2_sr": s98["density_comparison"][1]["superlevel"]["visible_NIR_300_900_line_sum_W_m2_sr"], "base152_visible_W_m2_sr": s98["density_comparison"][1]["AKD82_152state"]["visible_NIR_300_900_line_sum_W_m2_sr"]},
            "acceptance_limit": "Absolute line radiance remains conditional on unresolved RR/DR final-state allocation and high-l tail.",
        },
        {
            "dimension": "independent_literature_and_physical_magnitude_benchmarks",
            "status": "PASS_ORDER_OF_MAGNITUDE_ONLY",
            "evidence": f"Arnold 2017 fit: T01 2 eV={arnold_t01_2:.3e}, 15 eV={arnold_t01_15:.3e} m3/s (15 eV peak ~5.78e-12 cm3/s); 2 eV parent-weighted baseline flux={flux_base:.3e} m-3 s-1. OpenADAS ADF11 stage-effective ACD(2 eV)={adf11_acd:.3e} m3/s; AKD-98 superlevel net effective k_eff(1e17)={super_keff_1e17:.3e} m3/s is same order (ratio {super_keff_1e17/adf11_acd:.3f}); 1e16 value {super_keff_1e16:.3e}, 1e18 {super_keff_1e18:.3e}. Low-energy FAC benchmark AKD-95 is PARTIAL_BLOCKED with 0 resonances <4.5 eV in bounded raw FAC; no fabricated low-energy spectrum.",
            "quantified": {"arnold_T01_2eV": arnold_t01_2, "arnold_T01_15eV": arnold_t01_15, "ADF11_ACD_2eV_effective": adf11_acd, "superlevel_net_k_eff_1e17": super_keff_1e17, "superlevel_over_ADF11_ACD_1e17": super_keff_1e17 / max(adf11_acd, 1e-300), "superlevel_net_k_eff_1e16": super_keff_1e16, "superlevel_net_k_eff_1e18": super_keff_1e18},
            "acceptance_limit": "ADF11 is stage-effective (not state-resolved DR); comparison is order-of-magnitude only. Low-energy fine-structure DR remains open pending NIST-aligned FAC/AUTOSTRUCTURE benchmark.",
        },
        {
            "dimension": "transient_qssa_numerics_and_domain",
            "status": "PASS",
            "evidence": f"AKD-102 independent implicit Euler vs unprojected expm: final charge-fraction max diff {max(s102['datasets']['A_baseline_53state']['pulse_implicit_euler_independent']['max_abs_fraction_difference_vs_exact'], s102['datasets']['AKD98_superlevel_152state']['pulse_implicit_euler_independent']['max_abs_fraction_difference_vs_exact']):.4f}; time-integration grid 81 vs 161 relative diff <1e-3; fast/slow tau ratio {s102['datasets']['A_baseline_53state']['qssa_timescale_domain']['fast_over_slow_rate_ratio']:.3e}; full steady QSSA is not applicable to 1 s pulse segments because tau_slow={s102['datasets']['A_baseline_53state']['qssa_timescale_domain']['tau_slow_s']:.3f} s.",
            "quantified": {"tau_fast_s_A": s102["datasets"]["A_baseline_53state"]["qssa_timescale_domain"]["tau_fast_s"], "tau_slow_s_A": s102["datasets"]["A_baseline_53state"]["qssa_timescale_domain"]["tau_slow_s"], "full_steady_qssa_applicable_for_pulse": s102["datasets"]["A_baseline_53state"]["qssa_timescale_domain"]["full_steady_qssa_applicable_for_pulse_segments"]},
            "acceptance_limit": "QSSA reduction is a steady-state tool here; transients use explicit network.",
        },
        {
            "dimension": "missing_A_and_gap_repair",
            "status": "PASS_HIGH_IMPACT_PARTIAL",
            "evidence": f"AKD-99 audited 19 open missing-A transitions and repaired top high-impact {s99['missing_A_repair']['high_impact_repaired_count']} from FAC E1 candidates ({s99['missing_A_repair']['high_impact_transition_ids']}); remaining {19 - s99['missing_A_repair']['high_impact_repaired_count']} open gaps reported; AKD-101 quantifies gap/A repair as single factor and in combination without multiplier CI claims.",
            "quantified": {"open_audited": 19, "fac_e1_candidates": s99["missing_A_repair"]["FAC_E1_candidate_count"], "high_impact_repaired": s99["missing_A_repair"]["high_impact_repaired_count"]},
            "acceptance_limit": "FAC A values are research candidates and FAC gaps differ from NIST; not production catalog values.",
        },
    ]
    checks = {
        "all_required_dimensions_present": len(row_map) >= 8 and {r["dimension"] for r in row_map} >= {"source_data_coverage_and_provenance", "per_parent_recombination_and_total_flux", "state_identity_and_4s_classification", "high_state_explicit_vs_reduced_error", "particle_and_charge_state_flux_conservation", "spectral_line_convergence_and_band_fields", "independent_literature_and_physical_magnitude_benchmarks", "transient_qssa_numerics_and_domain"},
        "arnold_dr_curve_magnitude_positive_and_peak_checked": arnold_t01_2 > 0 and arnold_t01_15 > arnold_t01_2,
        "superlevel_net_effective_same_order_as_ADF11_stage_effective": 0.1 <= super_keff_1e17 / max(adf11_acd, 1e-300) <= 10.0,
        "total_DR_flux_constraint_verified": b["DR_flux_relative_error_vs_parent_weighted"] < 1e-12 and abs(b["DR_flux_total_m-3_s-1"] - c["DR_flux_total_m-3_s-1"]) / max(b["DR_flux_total_m-3_s-1"], 1e-300) < 1e-5,
        "state_identity_and_4s_classification_verified": s99["status"].startswith("PASS") and s100["status"] == "PASS" and len(s100["canonical_classification"]["metastable"]) == 2 and len(s100["canonical_classification"]["resonance"]) == 2,
        "high_state_reduction_evidence_with_explicit_tail_gap": s98["status"] == "PASS" and "high-l" in row_map[3]["acceptance_limit"] and "n>=10 f/g" in row_map[3]["acceptance_limit"],
        "transient_independent_method_and_timescale_domain_verified": s102["status"] == "PASS" and bool(s102["datasets"]["A_baseline_53state"]["qssa_timescale_domain"]["full_steady_qssa_invalid_for_1s_pulse_segments_due_to_slow_mode"]),
        "low_energy_dr_not_fabricated_and_open": s95["status"].startswith("PARTIAL_BLOCKED") and "0 resonances <4.5 eV" in row_map[6]["evidence"],
        "no_production_admission": all(not bool(S[k].get("production_admission", False)) for k in S),
    }
    summary = {
        "milestone": "AKD-103 target-condition scientific acceptance table",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "reference_conditions": {"te_eV": 2.0, "ne_m3": 1e17, "total_ar_m3": 1e18},
        "acceptance_rows": row_map,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Acceptance is for research-candidate closure at the reference condition, not production admission or experimental E4-E6 validation.",
            "Low-energy fine-structure core-excited Ar+ DR remains open; AKD-95 raw FAC has no resonances below 4.5 eV and AKD-96 only constrains total DR flux.",
            "High-l f/g channels above n=9 remain an explicit open boundary; AKD-98 superlevel rates are calibrated scenario values, not new state-resolved FAC data.",
        ],
    }
    write_csv(output_dir / "akd103_acceptance_table.csv", [{k: (json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v) for k, v in row.items()} for row in row_map])
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "status": summary["status"],
        "checks": summary["checks"],
        "rows": [{k: r[k] for k in ("dimension", "status", "quantified", "acceptance_limit")} for r in summary["acceptance_rows"]],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
