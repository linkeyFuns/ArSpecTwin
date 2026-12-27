# ruff: noqa: E501
"""CR v1.3 M7 closure summaries and report invariants (skip when local artifacts are absent)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def test_m7_model_control_if_present() -> None:
    path = ROOT / "docs/CRV13_M7_MODEL_CONTROL_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M7 model control summary not generated yet")
    s = _load("docs/CRV13_M7_MODEL_CONTROL_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["flipped_pair_repair"]["pair_count"] == 38
    common = s["common_data_checks"]
    for key in ("C10_in_E15", "E15_in_E20", "C10_in_E20"):
        assert common[key]["levels_subset"] and common[key]["processes_subset"] and common[key]["transitions_subset"]
        assert common[key]["process_values_identical"] and common[key]["transition_values_identical"]
    assert common["C10_in_E20"]["level_count"] == 300 and common["C10_in_E20"]["process_count"] == 61993
    assert common["E15_in_E20"]["level_count"] == 430 and common["E15_in_E20"]["process_count"] == 101513
    assert s["models"]["M7E20_fliprepaired"]["level_count"] == 560
    assert s["models"]["M7E15_fromM7E20"]["level_count"] == 430
    assert s["models"]["M7C10_fromM7E20"]["level_count"] == 300
    for label in ("old38_repair_explicit_M6E20_to_M7E20", "old38_repair_explicit_M6E15_to_M7E15"):
        impact = s["repair_impact"][label]
        assert impact["passed_conditions_count"] == 12
        assert impact["max_fraction_diff_pp_over_12"] < 0.01
        assert impact["max_visible_abs_relative_change_over_12"] < 1e-4
        for item in impact["key_conditions"].values():
            assert item["all_criteria_met"] is True


def test_m7_line_blocking_if_present() -> None:
    path = ROOT / "docs/CRV13_M7_LINE_BLOCKING_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M7 line blocking summary not generated yet")
    s = _load("docs/CRV13_M7_LINE_BLOCKING_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["worst_line"]["transition_id"] == "rad:ArI:T12->ArI:T04"
    assert 0.36 < s["worst_line"]["signed_relative_change"] < 0.37
    assert s["worst_line_transition"]["upper"] == "ArI:T12" and s["worst_line_transition"]["lower"] == "ArI:T04"
    dec = s["linear_response_decomposition"]
    top_process = dec["top_processes"][0]
    assert top_process["process_id"] == "crv13_m6_fac_excitation:ArI:T04->ArI:T12"
    assert "delta_frequency_s-1_at_Te1p5" in top_process
    assert "delta_rate_m3_s_at_Te1p5" not in top_process
    assert abs(sum(dec["group_contributions_m3"].values()) - dec["population_change_total_m3"]) < 1e-6 * abs(dec["population_change_total_m3"])
    assert dec["group_contributions_m3"]["m6_low"] > 0
    assert abs(dec["adjoint_response_total_m3"] - dec["population_change_total_m3"]) < 1e-6 * abs(dec["population_change_total_m3"])


def test_m7_ar2_tail_preparation_if_present() -> None:
    path = ROOT / "docs/CRV13_M7_AR2_TAIL_PREPARATION_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M7 Ar II tail preparation summary not generated yet")
    s = _load("docs/CRV13_M7_AR2_TAIL_PREPARATION_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    ion = s["ar2_ionization_coverage"]
    assert ion["ar2_level_count"] == 45
    assert ion["states_with_ionization_count"] == 45
    assert ion["dedicated_cross_section_states"]["count"] == 10
    assert ion["scenario_or_fit_only_states"]["count"] == 35
    rec = s["ar2_to_ar1_recombination_and_tail"]
    assert rec["parents_with_any_recombination_to_ar1"] == ["ArII:T01", "ArII:T02"]
    assert rec["excited_ar2_gap_count"] == 43
    assert rec["by_mechanism"]["radiative"]["process_count"] == 1011
    assert rec["by_mechanism"]["dielectronic"]["process_count"] == 2
    assert rec["by_mechanism"]["three_body"]["process_count"] == 1005
    assert ion["ionization_process_count"] == 135
    assert rec["explicit_n_limit"] == 20
    assert rec["tail_status"]["n_gt_20_explicit_states_present"] is False


def test_m7_unified_assembly_if_present() -> None:
    path = ROOT / "docs/CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M7 unified assembly summary not generated yet")
    s = _load("docs/CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    exp = s["expected_sets"]
    assert exp["fgspd_remaining"]["computed_pairs"] == exp["fgspd_remaining"]["expected_pairs"] == 24960
    assert exp["spd_internal_cross"]["computed_pairs"] == 13520 and exp["spd_internal_cross"]["missing_unexpected_all_involve_fast_j0_assigned_states"]
    assert exp["spd_internal_within"]["computed_pairs"] == 3250 and exp["spd_internal_within"]["missing_unexpected_all_involve_fast_j0_assigned_states"]
    assert exp["fg_same_config"]["computed_pairs"] == exp["fg_same_config"]["expected_pairs"] == 792
    assert exp["low_gap"]["added_pairs"] == 45 and exp["low_gap"]["remaining_after_m7"] == 15
    assert exp["low_gap"]["source_added_pairs"] == {"low_pp": 45, "low_fg": 0}
    assert exp["low_gap"]["residual_breakdown"]["residual_low_fg_pairs"] == 14
    assert exp["low_gap"]["residual_breakdown"]["residual_low_low_pairs"] == 1
    counts = s["new_pair_class_counts"]
    assert s["new_pairs_total"] == sum(counts.values()) == 42567
    assert counts == {"fgspd_remaining": 24960, "spd_internal_cross": 13520, "spd_internal_within": 3250, "fg_same_config": 792, "low_missing": 45}
    assert s["flipped_pair_audit"]["total_flipped"] == 68
    assert s["flipped_pair_audit"]["max_backreconstruction_relative_error"] < 1e-12
    assert all(st["best_match_mismatch_count"] == 0 and st["min_self_overlap"] > 0.7 for st in s["mapping_stats"].values())
    assert all(item["max_relative_formula_error"] < 2e-4 and item["max_relative_model_vs_printed_rate_error"] < 1e-6 for item in s["source_stats"])
    m = s["models"]
    assert (m["M7E20_unified_explicit"]["level_count"], m["M7E15_unified_explicit"]["level_count"], m["M7R20_unified_reduced"]["level_count"], m["M7R15_unified_reduced"]["level_count"], m["M7C10_sliced"]["level_count"]) == (560, 430, 306, 303, 300)
    assert m["M7E20_unified_explicit"]["process_count"] == 259967
    assert s["reduced_process_preservation"]["M7R20"]["preserved_count"] == s["reduced_process_preservation"]["M7R20"]["explicit_unmapped_count"] == 63667
    assert s["reduced_process_preservation"]["M7R20"]["m4_hh_retained_count"] == 24768
    assert s["reduced_process_preservation"]["M7R20"]["m6_retained_count"] == 19018
    assert s["reduced_process_preservation"]["M7R20"]["m7_retained_count"] == 1674


def test_m7_reduction_and_highprec_if_present() -> None:
    path = ROOT / "docs/CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json"
    if path.is_file():
        s = _load("docs/CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json")
        assert s["status"] == "PASS_RESEARCH_CANDIDATE"
        assert all(s["checks"].values())
        assert s["exact_reduction_reference"]["status"] == "PASS_RESEARCH_CANDIDATE"
        assert all(v["max_rel_population_diff_vs_explicit"] < 1e-8 for v in s["exact_reduction_reference"]["conditions"].values())
        assert set(s["reduction_error_key_conditions"]) == {"fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"}
        assert s["reduction_error_key_conditions"]["fixed_Te1.5_ne1e+17"]["all_criteria_met"] is False
        assert s["reduction_error_key_conditions"]["fixed_Te1.5_ne1e+17"]["net_high_effective_rate_abs_relative_change"] > 0.1
        assert s["reduction_error_key_conditions"]["fixed_Te1.5_ne1e+18"]["all_criteria_met"] is True
        assert s["reduction_error_key_conditions"]["quasineutral_Te1.5"]["all_criteria_met"] is True
        assert len(s["lost_exchange_flux_key_conditions"]) == 4
        assert all(v["internal_processes_dropped_count"] == 12740 for v in s["lost_exchange_flux_key_conditions"])
        lost_shares = {v["condition"]: v["total_lost_exchange_flux_share"] for v in s["lost_exchange_flux_key_conditions"]}
        assert all(value < 3e-3 for value in lost_shares.values())
        assert lost_shares["fixed_Te1.5_ne1e+17"] == pytest.approx(0.0010394632657595585, rel=1e-6)
        assert lost_shares["fixed_Te1.5_ne1e+18"] == pytest.approx(0.0027144139735461167, rel=1e-6)
        assert lost_shares["quasineutral_Te1.5"] == pytest.approx(0.002407784145386269, rel=1e-6)
        assert s["decision"] == "KEEP_EXPLICIT_AS_PRIMARY_EVIDENCE_REDUCED_NOT_FOR_LOW_DENSITY_ACCEPTANCE"
    hp_path = ROOT / "docs/CRV13_M7_HIGHPREC_CHECK_SUMMARY.json"
    if hp_path.is_file():
        h = _load("docs/CRV13_M7_HIGHPREC_CHECK_SUMMARY.json")
        assert h["status"] == "PASS_RESEARCH_CANDIDATE"
        assert all(h["checks"].values())
        assert h["samples"]["0"]["hp_pairs_observed"] == 120 and h["samples"]["1"]["hp_pairs_observed"] == 40
        for row in h["samples"].values():
            assert row["missing_from_m6"] == 0 and row["missing_from_hp"] == 0
            assert row["overall_grid_difference_hp_vs_m6"]["count"] > 0
        top_rows = h.get("pair_rows", [])
        assert top_rows
        top = max(top_rows, key=lambda r: r["max_abs_rel_diff_over_grid"])
        assert top["gap_eV"] > 0.01
        for sid in ("0", "1"):
            assert h["samples"][sid]["near_degenerate_max_abs_rel_diff_over_grid"] < h["samples"][sid]["overall_grid_difference_hp_vs_m6"]["max_abs_rel_diff"]


    nds_path = ROOT / "docs/CRV13_M7_NEAR_DEGENERATE_SENSITIVITY_SUMMARY.json"
    if nds_path.is_file():
        n = _load("docs/CRV13_M7_NEAR_DEGENERATE_SENSITIVITY_SUMMARY.json")
        assert n["status"] == "PASS_RESEARCH_CANDIDATE"
        assert all(n["checks"].values())
        assert n["model_counts"]["M7E20_gapcut_0p01"]["processes"] < n["model_counts"]["M7E20_full"]["processes"]
        assert n["removed_excitation_deexcitation_process_count"] == 8584
        assert n["removed_pair_count"] == 4292
        assert set(n["key_conditions"]) == {"fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"}
        k17 = n["key_conditions"]["fixed_Te1.5_ne1e+17"]
        assert abs(k17["gapcut_M7E20_vs_M6E20"]["fraction_delta_signed_pp"]["ArI"]) < abs(k17["full_M7E20_vs_M6E20"]["fraction_delta_signed_pp"]["ArI"])
        cut_criteria = k17["gapcut_M7E20_vs_M6E20"]["criteria"]
        assert cut_criteria["main_nonweak_line_change_le_10pct"] is True
        assert cut_criteria["charge_fraction_max_change_pp_le_2"] is False
        assert cut_criteria["net_high_effective_rate_change_le_10pct"] is False
        assert k17["gapcut_M7E20_vs_M6E20"]["all_criteria_met"] is False
        assert n["key_conditions"]["fixed_Te1.5_ne1e+18"]["gapcut_M7E20_vs_M6E20"]["all_criteria_met"] is True
        assert n["key_conditions"]["quasineutral_Te1.5"]["gapcut_M7E20_vs_M6E20"]["all_criteria_met"] is True


def test_m7_regression_if_present() -> None:
    path = ROOT / "docs/CRV13_M7_REGRESSION_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M7 regression summary not generated yet")
    s = _load("docs/CRV13_M7_REGRESSION_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["checks"]["budget_unchanged"] is True
    for key in ("fair_A_explicit_M7C10_to_M7E15", "fair_B_explicit_M7E15_to_M7E20", "fair_B_reduced_M7R15_to_M7R20", "M6_to_M7_explicit_M6E15_to_M7E15", "M6_to_M7_explicit_M6E20_to_M7E20", "M6_to_M7_reduced_M6R15_to_M7R15", "M6_to_M7_reduced_M6R20_to_M7R20"):
        assert key in s["segments"]
    assert set(s["domain_sequences"]) == {"fair_explicit_M7C10_M7E15_M7E20"}
    assert set(s["marginal_channel_groups_key_conditions"]) == {"base_M6E20", "plus_old38_repair", "plus_low_gap", "plus_spd_internal", "plus_fgspd", "plus_fg_same", "plus_all_M7E20"}
    for label in ("M6_to_M7_explicit_M6E20_to_M7E20", "M6_to_M7_reduced_M6R20_to_M7R20"):
        assert label in s["relative_vs_absolute_net_flux_diagnosis"]
    for label in ("M6_to_M7_explicit_M6E20_to_M7E20", "M6_to_M7_reduced_M6R20_to_M7R20", "fair_A_explicit_M7C10_to_M7E15", "fair_B_explicit_M7E15_to_M7E20"):
        row = next(r for r in s["comparisons"][label] if r["condition"] == "fixed_Te1.5_ne1e+17")
        for key in ("fraction_delta_signed_pp", "charge_fraction_max_abs_change_pp", "visible_NIR_abs_relative_change", "net_high_effective_rate_abs_relative_change", "net_high_flux_abs_delta_m-3_s-1", "net_high_flux_delta_over_gross_exchange", "all_criteria_met"):
            assert key in row
        assert row["all_criteria_met"] == all(row["criteria"].values())


def test_m7_assets_and_report_if_present() -> None:
    manifest_path = ROOT / "docs/CRV13_M7_ASSET_MANIFEST.json"
    if not manifest_path.is_file():
        pytest.skip("M7 asset manifest not generated yet")
    m = _load("docs/CRV13_M7_ASSET_MANIFEST.json")
    assert m["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(m["checks"].values())
    assert m["asset_count"] == len(m["assets"])
    assert all(item["restore_verified"] for item in m["assets"])
    for path in sorted((ROOT / "docs").glob("CRV13_M7*_SUMMARY.json")):
        assert path.stat().st_size < 1_000_000, path.name
    report = ROOT / "docs/CRV13_M7_REPORT.zh.md"
    assert report.is_file()
    text = report.read_text(encoding="utf-8")
    assert f"{m['total_bytes']:,}" in text
    for phrase in ("M7-01", "M7-02", "M7-03", "M7-04", "M7-05", "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE", "不构成实验验证", "42,567", "rad:ArI:T12->ArI:T04", "近简并敏感性"):
        assert phrase in text
    for marker in ("{key17", "{asm[", "{reg[", "{red[", "{control[", ":+.1f"):
        assert marker not in text


def test_default_registry_unchanged_by_m7() -> None:
    registry = _load("configs/models/cr_model_registry_v1.0.0.json")
    defaults = [m["model_id"] for m in registry["models"] if m["role"] == "current_research_candidate"]
    assert defaults == ["crv12_306state"]
