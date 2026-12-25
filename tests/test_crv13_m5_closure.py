# ruff: noqa: E501
"""CR v1.3 M5 closure summaries and report invariants (skip when local artifacts are absent)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def test_m5_corrected_assembly_if_present() -> None:
    path = ROOT / "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M5 corrected assembly summary not generated yet")
    s = _load("docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["pairs_total"] == s["expected_pairs_total"] == 12384
    assert len(s["collection"]["identity_overrides"]) == 2
    assert all({item["new_mapping"]["70"], item["new_mapping"]["71"]} == {"ArI:CRV11_G9_tj8_r2", "ArI:CRV11_G9_tj8_r3"} for item in s["collection"]["identity_overrides"])
    m = s["models"]
    assert (m["M5E20_hh_explicit"]["level_count"], m["M5E20_hh_explicit"]["process_count"]) == (560, 97055)
    assert (m["M5E15_hh_explicit"]["level_count"], m["M5E15_hh_explicit"]["process_count"]) == (430, 70015)
    assert (m["M5R20_hh_reduced"]["level_count"], m["M5R20_hh_reduced"]["process_count"]) == (306, 44223)
    assert (m["M5R15_hh_reduced"]["level_count"], m["M5R15_hh_reduced"]["process_count"]) == (303, 43599)
    for item in s["old_vs_corrected_diff"].values():
        assert item["changed_pair_count"] == 96 and item["changed_process_count"] == 192
        assert item["max_relative_rate_change_old_vs_corrected"] > 0.9
    assert s["collection"]["flipped_non_positive_gap_blocks"] == 38


def test_m5_fair_cutoff_if_present() -> None:
    path = ROOT / "docs/CRV13_M5_FAIR_CUTOFF_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M5 fair cutoff summary not generated yet")
    s = _load("docs/CRV13_M5_FAIR_CUTOFF_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    c = s["c10_hh_construction"]
    assert (c["level_count"], c["process_count"]) == (300, 42975)
    assert (c["c10_process_count"], c["m4_hh_process_count"], c["m4_hh_pair_count"]) == (18207, 24768, 12384)
    assert c["endpoint_levels_identical_to_m4"] is True and c["process_id_overlap_with_c10"] == 0
    seg = s["segments"]
    assert seg["fair_A_explicit_C10hh_to_M5E15"]["passed_count"] == 3
    assert seg["fair_A_reduced_C10hh_to_M5R15"]["passed_count"] == 3
    assert seg["old_A_explicit_C10_to_M5E15"]["passed_count"] == 0
    assert seg["old_A_reduced_C10_to_M5R15"]["passed_count"] == 0
    assert seg["fair_B_explicit_M5E15_to_M5E20"]["passed_count"] == 8
    assert seg["fair_B_reduced_M5R15_to_M5R20"]["passed_count"] == 12
    dom = s["domain_sequences"]
    assert dom["fair_explicit_C10hh_M5E15_M5E20"]["converged_count"] == 3
    assert dom["fair_reduced_C10hh_M5R15_M5R20"]["converged_count"] == 3
    assert s["fair_vs_old_A"]["fixed_Te1.5_ne1e+18"]["explicit_fair_minus_old_ArI_pp"] == pytest.approx(14.9144, abs=0.01)
    assert s["fair_vs_old_A"]["quasineutral_Te1.5"]["explicit_fair_minus_old_ArI_pp"] == pytest.approx(21.9379, abs=0.01)
    assert s["budget_reference"]["charge_fraction_max_change_pp"] == 2.0


def test_m5_level_identity_if_present() -> None:
    path = ROOT / "docs/CRV13_M5_LEVEL_IDENTITY_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M5 level identity summary not generated yet")
    s = _load("docs/CRV13_M5_LEVEL_IDENTITY_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    actual = sorted(s["structures"])
    assert actual == ["chunk0_full", "chunk1_full", "chunk2_split_group0", "chunk2_split_group1", "chunk2_split_group2", "chunk3_split_group0", "chunk3_split_group1", "chunk3_split_group2"]
    assert s["raw_actual_source_mapping_mismatch_total"] == 4
    assert s["actual_source_mapping_mismatch_total"] == 0
    assert s["all_structure_mapping_mismatch_total_after_correction"] == 0
    assert all(item["best_match_mismatch_count"] == 0 and item["bijection_best_matches"] for item in s["structures"].values())
    assert all(item["best_match_mismatch_count"] == 0 and item["bijection_best_matches"] for item in s["supplementary_split_structures"].values())
    assert s["actual_source_min_self_overlap"] > 0.5
    corrections = s["mapping_identity_corrections"]
    assert len(corrections) == 3
    assert sum(1 for item in corrections if item["structure_type"] == "actual") == 2
    assert sum(1 for item in corrections if item["structure_type"] == "supplementary") == 1
    assert all(item["raw_mismatch_count"] == 2 and item["corrected_mismatch_count"] == 0 for item in corrections)
    supp = next(item for item in corrections if item["structure_type"] == "supplementary")
    assert supp["structure"] == "chunk1_split_group2" and supp["swap_indices"] == [68, 69]
    assert s["supplementary_split_structures"]["chunk1_split_group2"]["best_match_mismatch_count"] == 0
    assert s["supplementary_split_structures"]["chunk1_split_group2"]["swap_indices_applied"] == [68, 69]
    for item in corrections:
        assert set(item["raw_best_matches"].values()) <= {"ArI:CRV11_G9_tj8_r2", "ArI:CRV11_G9_tj8_r3"}
    flipped = s["flipped_non_positive_gap_blocks"]
    assert flipped["count"] == 38 and flipped["all_endpoints_identity_verified"] is True
    assert len(s["formula_checks"]) == 8
    assert all(item["max_relative_formula_error"] < 2e-4 and item["max_relative_model_vs_printed_rate_error"] < 1e-6 for item in s["formula_checks"])
    directions = {item["structure"]: item for item in s["direction_checks"]}
    assert directions["chunk3_split_group0"]["bf"]["zero_blocks"] == 1152 and directions["chunk3_split_group0"]["fb"]["pairs"] == 1152
    assert all(item["comparison"]["common_pairs"] == item["comparison"]["left_pairs"] == item["comparison"]["right_pairs"] for item in s["direction_checks"] if item["comparison"]["left_pairs"] > 0)
    cross = s["chunk1_cross_structure_rate_check"]["comparison"]
    assert cross["common_pairs"] == 3168 and cross["left_pairs"] == cross["right_pairs"] == 3168
    assert cross["only_left_pairs"] == 0 and cross["only_right_pairs"] == 0
    assert cross["total_abs_diff_over_total_reference"] == pytest.approx(0.007357, abs=0.0005)
    assert cross["pairs_rel_diff_gt_10pct"] == 399
    assert cross["median_max_rel_diff_over_grid"] < 0.05


def test_m5_exact_reduction_if_present() -> None:
    path = ROOT / "docs/CRV13_M5_EXACT_REDUCTION_M4_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M5 exact reduction summary not generated yet")
    s = _load("docs/CRV13_M5_EXACT_REDUCTION_M4_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["explicit_model"] == "M5E20_hh_explicit" and s["reduced_model"] == "M5R20_hh_reduced"
    assert s["assembly_summary"] == "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json"
    for row in s["conditions"].values():
        exact = row["exact_reduction_eliminated_n11_20"]
        assert exact["population_difference_vs_explicit"]["max_rel_to_peak"] < 1e-8
        assert exact["metrics_max_fraction_diff_pp_vs_explicit"] < 1e-6
        assert row["ne_relative_difference_exact_vs_explicit"] < 1e-8


def test_m5_detailed_balance_if_present() -> None:
    path = ROOT / "docs/CRV13_M5_DETAILED_BALANCE_M4_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M5 detailed balance summary not generated yet")
    s = _load("docs/CRV13_M5_DETAILED_BALANCE_M4_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    pairing = s["pairing_info"]
    assert pairing["M5E20_hh_explicit"]["consistent_pair_count"] == 46382
    assert pairing["M5R20_hh_reduced"]["consistent_pair_count"] == 20122
    assert pairing["M5E20_hh_explicit"]["excluded_pair_count"] == 498
    assert pairing["M5R20_hh_reduced"]["excluded_pair_count"] == 1104
    assert pairing["M5R20_hh_reduced"]["excluded_by_category"] == {"aggregated_superlevel_effective": 606, "pre_existing_pair": 498}
    assert pairing["M5R20_hh_reduced"]["aggregated_superlevel_pairs_reconstructed"] == 0
    assert s["m2_vs_m4_comparison"]["M5E20_hh_explicit"]["added_consistent_pairs"] == 12384
    assert s["m2_vs_m4_comparison"]["M5R20_hh_reduced"]["added_consistent_pairs"] == 12384
    assert s["summary_by_model"]["M5E20_hh_explicit"]["grid_node_Te1p5_max_abs_fraction_change_pp"] < 1e-6
    assert 0.001 < s["summary_by_model"]["M5E20_hh_explicit"]["max_abs_fraction_change_pp_offgrid"] < 0.2
    assert 0.001 < s["summary_by_model"]["M5R20_hh_reduced"]["max_abs_fraction_change_pp_offgrid"] < 0.2


def test_m5_dr_audit_if_present() -> None:
    path = ROOT / "docs/CRV13_M5_DR_AUDIT_M4_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M5 DR audit summary not generated yet")
    s = _load("docs/CRV13_M5_DR_AUDIT_M4_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["decision"] == "KEEP_ARNOLD_TOTAL_DR_CONSTRAINT_NO_FINAL_STATE_ALLOCATION"
    for name in ("M5E20_hh_explicit", "M5R20_hh_reduced", "M2E20_ce11_explicit"):
        counts = s["dr_process_summary_by_model"][name]["dr_species_transition_counts"]
        assert counts == {"ArII->ArI": 2, "ArIII->ArII": 1, "other": 0}
    for per in s["recombination_audit_by_model_condition"].values():
        for row in per.values():
            a = row["recombination_audit"]
            assert a["DR_ArII_to_ArI_flux"] > 0 and a["DR_ArIII_to_ArII_flux"] > 0
            assert a["DR_ArII_to_ArI_flux"] + a["DR_ArIII_to_ArII_flux"] == pytest.approx(a["mechanism_totals"]["DR"], rel=1e-12)
            assert "ArII->ArI" in a["by_mechanism_species"]["RR"] and "ArIII->ArII" in a["by_mechanism_species"]["RR"]
            assert 0 < a["DR_share_of_total_recombination_flux"] < 0.1
    fixed = s["recombination_audit_by_model_condition"]["M5E20_hh_explicit"]["fixed_Te1.5_ne1e+18"]["recombination_audit"]
    assert fixed["DR_ArII_to_ArI_flux"] == pytest.approx(1.302e16, rel=0.01)
    assert fixed["DR_ArIII_to_ArII_flux"] == pytest.approx(4.226e13, rel=0.01)


def test_m5_assets_and_report_if_present() -> None:
    manifest_path = ROOT / "docs/CRV13_M5_ASSET_MANIFEST.json"
    if not manifest_path.is_file():
        pytest.skip("M5 asset manifest not generated yet")
    m = _load("docs/CRV13_M5_ASSET_MANIFEST.json")
    assert m["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(m["checks"].values())
    assert m["asset_count"] == 40 and len(m["assets"]) == 40
    assert all(item["restore_verified"] for item in m["assets"])
    for path in sorted((ROOT / "docs").glob("CRV13_M5*_SUMMARY.json")):
        assert path.stat().st_size < 1_000_000, path.name
    report = ROOT / "docs/CRV13_M5_REPORT.zh.md"
    assert report.is_file()
    text = report.read_text(encoding="utf-8")
    for phrase in ("M5-01", "M5-02", "M5-03", "G9_tj8_r2/r3", "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE", "不构成实验验证", "507 行"):
        assert phrase in text
    for marker in ("{key_fair", ":+.1f", "{db[", "{fair[", "{ctrl["):
        assert marker not in text


def test_default_registry_unchanged_by_m5() -> None:
    registry = _load("configs/models/cr_model_registry_v1.0.0.json")
    defaults = [m["model_id"] for m in registry["models"] if m["role"] == "current_research_candidate"]
    assert defaults == ["crv12_306state"]
