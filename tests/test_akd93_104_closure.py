# ruff: noqa: E501
"""Targeted closure tests for the AKD-93..104 research series."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.ar1_4s_classification import (
    AR1_4S_METASTABLE_IDS,
    AR1_4S_RESONANCE_IDS,
    classify_ar1_4s_levels,
)

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str) -> dict:
    return json.loads((ROOT / "docs" / name).read_text(encoding="utf-8"))


def test_arnold_table_b1_curve_units_and_minus_sign() -> None:
    s = _load("AKD_93_ARNOLD_DR_SOURCE_SUMMARY.json")
    parent = s["curves"]["ArII:T01"]["fit_transcription"]
    te = 2.0
    rate_cm3 = sum(float(c) * __import__("math").exp(-float(e) / te) for c, e in zip(parent["c_cm3_s_eV3_2"], parent["E_eV"], strict=True)) / (te ** 1.5)
    rate_m3 = rate_cm3 * 1e-6
    assert rate_m3 == pytest.approx(s["curves"]["ArII:T01"]["rate_at_2eV_m3_s"], rel=1e-12, abs=0.0)
    assert s["curves"]["ArII:T01"]["rate_at_2eV_m3_s"] == pytest.approx(3.6489180844649176e-20, rel=1e-10, abs=0.0)
    assert s["curves"]["ArII:T02"]["rate_at_2eV_m3_s"] == pytest.approx(2.2702283001855866e-20, rel=1e-10, abs=0.0)
    assert s["curves"]["ArII:T01"]["all_nonnegative_on_valid_grid"] is True
    assert s["curves"]["ArII:T01"]["minus_over_plus_ratio_at_15eV"] < 0.2
    assert s["status"] == "PASS"


def test_dr_total_flux_constraint_and_allocation_sensitivity() -> None:
    s = _load("AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json")
    b_name = next(k for k in s["datasets"] if k.startswith("B_Arnold_total_ground"))
    c_name = next(k for k in s["datasets"] if k.startswith("C_Arnold_total_4s"))
    b, c = s["datasets"][b_name], s["datasets"][c_name]
    assert abs(b["DR_flux_total_m-3_s-1"] - c["DR_flux_total_m-3_s-1"]) / b["DR_flux_total_m-3_s-1"] < 1e-5
    assert b["DR_flux_relative_error_vs_parent_weighted"] < 1e-12
    assert c["DR_flux_relative_error_vs_parent_weighted"] < 1e-12
    assert b["DR_flux_total_m-3_s-1"] < 0.2 * s["datasets"]["A_baseline_empirical_DR"]["DR_flux_total_m-3_s-1"]
    assert s["checks"]["legacy_empirical_DR_replaced_not_added"] is True
    assert s["production_admission"] is False


def test_rr_high_l_completion_and_superlevel_consistency() -> None:
    s97 = _load("AKD_97_RR_HIGH_L_N_SUMMARY.json")
    s98 = _load("AKD_98_HIGH_RYDBERG_SUPERLEVEL_SUMMARY.json")
    assert s97["status"] == "PASS"
    assert s97["tier15"]["rr_rate_at_2eV_m3_s"] > s97["isolated_atom_RR"]["tier14_n20_2eV_m3_s"]
    assert {"g", "h", "i"}.issubset(set(s97["orbitals"]["l_values_present"]))
    assert "10f-20f" in s97["high_l_completion_boundary"]["not_yet_included"]
    assert "20d" in s97["high_l_completion_boundary"]["not_yet_included"]
    assert any("n>=10 f/g" in item for item in s97["limitations"])
    assert s98["status"] == "PASS"
    assert s98["dataset"]["level_count"] == 152
    assert all(check is True for check in s98["checks"].values())
    assert len(s98["net_effective_recombination_vs_density"]) == 3
    assert s98["isolated_vs_density_note"]
    assert "cascade_survival_probability_definition" in s98
    assert s98["net_effective_recombination_vs_density"][1]["isolated_RR_reference"] != s98["net_effective_recombination_vs_density"][1]["superlevel_net_k_eff_m3_s"]


def test_ar2_key_state_fac_identity_topology_and_repair() -> None:
    s = _load("AKD_99_AR2_KEY_STATE_FAC_VERIFICATION_SUMMARY.json")
    assert s["status"].startswith("PASS")
    rows = [r for r in s["identity_mapping"] if "fac_index" in r]
    assert len(rows) == 12
    assert all(r["term_parity_consistent"] and r["fac_two_j"] == r["nist_two_j"] for r in rows)
    assert all(r["topology_verified"] for r in s["radiative_topology"])
    assert s["missing_A_repair"]["open_count"] == 19
    assert s["missing_A_repair"]["high_impact_repaired_count"] >= 1
    assert all(r["catalog_value_fabricated"] is False for r in s["missing_A_repair"]["repair_rows"])


def test_canonical_4s_metastable_resonance_classification() -> None:
    levels = [
        {"level_id": "ArI:T02", "species": "ArI", "configuration": "3s2.3p5.(2P*<3/2>).4s"},
        {"level_id": "ArI:T03", "species": "ArI", "configuration": "3s2.3p5.(2P*<3/2>).4s"},
        {"level_id": "ArI:T04", "species": "ArI", "configuration": "3s2.3p5.(2P*<1/2>).4s"},
        {"level_id": "ArI:T05", "species": "ArI", "configuration": "3s2.3p5.(2P*<1/2>).4s"},
    ]
    classes = classify_ar1_4s_levels(levels)
    assert tuple(classes["metastable"]) == AR1_4S_METASTABLE_IDS == ("ArI:T02", "ArI:T04")
    assert tuple(classes["resonance"]) == AR1_4S_RESONANCE_IDS == ("ArI:T03", "ArI:T05")
    s = _load("AKD_100_METASTABLE_RESONANCE_UNIFICATION_SUMMARY.json")
    assert s["status"] == "PASS"
    assert all(r["consistent_with_classification"] for r in s["selection_rule_rows"])
    assert s["checks"]["regenerated_summaries_consistent"] is True


def test_factor_controlled_factorial_decomposition() -> None:
    s = _load("AKD_101_FACTOR_CONTROLLED_NETWORK_SUMMARY.json")
    assert s["status"] == "PASS"
    variants = s["variants"]
    base = variants["A_baseline"]["fractions"]
    d_dr = {k: variants["F_DR_Arnold_total"]["fractions"][k] - base[k] for k in ("ArI", "ArII", "ArIII")}
    d_rr = {k: variants["F_RR_tier15_total"]["fractions"][k] - base[k] for k in ("ArI", "ArII", "ArIII")}
    d_both = {k: variants["C_DR_RR"]["fractions"][k] - base[k] for k in ("ArI", "ArII", "ArIII")}
    interaction = s["factorial_effects"]["DR_RR_interaction"]
    for sp in ("ArI", "ArII", "ArIII"):
        assert interaction[sp] == pytest.approx(d_both[sp] - d_dr[sp] - d_rr[sp], abs=1e-12)
    assert all(v["finite_nonnegative"] for v in variants.values())
    assert "no_confidence_interval_claim" in s["factorial_effects"]


def test_independent_implicit_euler_conservation_and_qssa_domain() -> None:
    s = _load("AKD_102_TRANSIENT_PULSE_NUMERICS_SUMMARY.json")
    assert s["status"] == "PASS"
    for study in s["datasets"].values():
        euler = study["pulse_implicit_euler_independent"]
        assert euler["euler_preserves_nonnegativity_and_mass_structurally"] is True
        assert euler["euler_max_mass_relative_error"] < 1e-10
        assert euler["euler_min_population_over_total"] >= 0.0
        assert euler["max_abs_fraction_difference_vs_exact"] < 5e-3
        exact = study["pulse_exact_expm_unprojected"]
        assert exact["positive_within_numerical_tolerance"] is True
        assert exact["unprojected_raw_mass_relative_error_max"] < 1e-5
        domain = study["qssa_timescale_domain"]
        assert domain["tau_slow_s"] > 5.0
        assert domain["full_steady_qssa_applicable_for_pulse_segments"] is False
        assert domain["full_steady_qssa_invalid_for_1s_pulse_segments_due_to_slow_mode"] is True


def test_scientific_acceptance_and_unified_dataset_manifest() -> None:
    s103 = _load("AKD_103_SCIENTIFIC_ACCEPTANCE_TABLE_SUMMARY.json")
    s104 = _load("AKD_104_REPLAYABLE_RELEASE_SUMMARY.json")
    assert s103["status"] == "PASS_RESEARCH_CANDIDATE"
    assert s104["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s104["checks"].values())
    rec = s104["recommended_dataset"]
    assert rec["level_count"] == 152 and rec["process_count"] > 12000
    assert rec["quality_research_accepted"] is True and rec["quality_strict_accepted"] is False
    assert "arnold_dr:ArII:T01->ArI:T01" in rec["ArII_DR_process_ids"]
    assert all(not pid.startswith("dr:ArII:") for pid in rec["ArII_DR_process_ids"])
    assert s104["pr_stack_audit"]["stack_chain_consistent"] is True
    assert s104["independent_review_status"] == "PENDING_HUMAN_BOUND_FINAL_COMMIT"
    assert s104["fac_manifest_summary"]["input_script_count"] > 0
    dataset_path = ROOT / rec["dataset_path"]
    if dataset_path.is_file():
        import hashlib

        assert hashlib.sha256(dataset_path.read_bytes()).hexdigest() == rec["dataset_sha256"]
