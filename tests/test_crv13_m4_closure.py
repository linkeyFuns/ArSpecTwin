# ruff: noqa: E501
"""CR v1.3 M4 closure summaries and report invariants (skip when local artifacts are absent)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def test_m4_missing_channel_priority_if_present() -> None:
    path = ROOT / "docs/CRV13_M4_MISSING_CHANNEL_PRIORITY_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M4 missing-channel priority summary not generated yet")
    s = _load("docs/CRV13_M4_MISSING_CHANNEL_PRIORITY_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["existing_excitation_pairs"] == 33405
    assert s["dataset_excitation_process_count_all_species"] == 34496
    assert s["existing_excitation_pairs"] + s["missing_excitation_pairs_total"] == 505 * 504 // 2 == 127260
    assert s["missing_excitation_pairs_total"] == 93855
    assert s["checks"]["pair_enumeration_closes"] is True
    summary = {(r["from_class"], r["to_class"]): r for r in s["missing_class_pair_summary"]}
    assert summary[("HI_BASE", "HI_FG")]["missing_pairs"] == 11732
    assert summary[("HI_FG", "HI_BASE")]["missing_pairs"] == 652
    assert summary[("HI_BASE", "HI_FG")]["missing_pairs"] + summary[("HI_FG", "HI_BASE")]["missing_pairs"] == 12384
    cond = s["conditions"]["fixed_Te1.5_ne1e+18"]
    assert cond["class_pair_priority"][0]["from_class"] == "HI_BASE" and cond["class_pair_priority"][0]["to_class"] == "HI_FG"
    assert len(cond["top_30_missing_pairs"]) == 30
    assert "NOT a measured" in " ".join(s["limitations"])


def test_m4_highhigh_assembly_if_present() -> None:
    path = ROOT / "docs/CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M4 high-high assembly summary not generated yet")
    s = _load("docs/CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["pairs_total"] == s["expected_pairs_total"] == 12384
    assert (s["hi_base_state_count"], s["hi_fg_state_count"]) == (86, 144)
    m = s["models"]
    assert (m["M4E20_hh_explicit"]["level_count"], m["M4E20_hh_explicit"]["process_count"]) == (560, 97055)
    assert (m["M4E15_hh_explicit"]["level_count"], m["M4E15_hh_explicit"]["process_count"]) == (430, 70015)
    assert (m["M4R20_hh_reduced"]["level_count"], m["M4R20_hh_reduced"]["process_count"]) == (306, 44223)
    assert (m["M4R15_hh_reduced"]["level_count"], m["M4R15_hh_reduced"]["process_count"]) == (303, 43599)
    assert len(s["fac_inputs"]["input_files"]) == 16
    assert all(len(item["sha256"]) == 64 for item in s["fac_inputs"]["input_files"])
    assert s["collection"]["duplicates"] == 0 and s["collection"]["skipped"].get("unmapped", 0) == 0


def test_m4_control_sixgroup_if_present() -> None:
    path = ROOT / "docs/CRV13_M4_CONTROL_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M4 control summary not generated yet")
    s = _load("docs/CRV13_M4_CONTROL_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    counts = s["model_counts"]
    assert counts["OldE20_5groupCE"]["processes"] == 35825
    assert counts["ControlE20_sixgroupAdd"]["processes"] == 72287
    assert counts["M2E20_unified11group"]["processes"] == 72287
    assert counts["OldR20_5groupCE"]["processes"] == 18615
    assert counts["ControlR20_sixgroupAdd"]["processes"] == 19455
    assert counts["M2R20_unified11group"]["processes"] == 19455
    cmeta = s["control_construction"]["explicit"]
    assert cmeta["added_processes"] == 36462 and cmeta["added_six_group_processes"] == 36400 and cmeta["added_other_old_group_to_new_20p_processes"] == 62
    assert s["checks"]["unified_minus_control_replaces_only_overlap"] is True
    missing_effect = s["key_condition_summary"]["explicit_missing_process_effect_control_minus_old"]["quasineutral_Te1.5"]
    structure_effect = s["key_condition_summary"]["explicit_structure_replacement_effect_unified_minus_control"]["quasineutral_Te1.5"]
    total_effect = s["key_condition_summary"]["explicit_total_unified_minus_old"]["quasineutral_Te1.5"]
    assert missing_effect["charge_fraction_max_abs_change_pp"] > 0.5
    assert structure_effect["charge_fraction_max_abs_change_pp"] > 0.5
    assert total_effect["fraction_delta_signed_pp"]["ArI"] == pytest.approx(
        missing_effect["fraction_delta_signed_pp"]["ArI"] + structure_effect["fraction_delta_signed_pp"]["ArI"], abs=1e-6
    )


def test_m4_exact_reduction_on_m2_if_present() -> None:
    path = ROOT / "docs/CRV13_M4_EXACT_REDUCTION_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M4 exact reduction summary not generated yet")
    s = _load("docs/CRV13_M4_EXACT_REDUCTION_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["explicit_model"] == "M2E20_ce11_explicit" and s["reduced_model"] == "M2R20_ce11_reduced"
    for row in s["conditions"].values():
        exact = row["exact_reduction_eliminated_n11_20"]
        assert exact["population_difference_vs_explicit"]["max_rel_to_peak"] < 1e-8
        assert exact["metrics_max_fraction_diff_pp_vs_explicit"] < 1e-6
        assert row["ne_relative_difference_exact_vs_explicit"] < 1e-8


def test_m4_reduction_audit_if_present() -> None:
    path = ROOT / "docs/CRV13_M4_REDUCTION_AUDIT_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M4 reduction audit summary not generated yet")
    s = _load("docs/CRV13_M4_REDUCTION_AUDIT_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    table = {r["superlevel"]: r for r in s["superlevel_degeneracy_and_effective_energy"]}
    assert table["ArI:AKD98_S11_15_p"]["base_degeneracy"] == 181 and table["ArI:AKD98_S11_15_p"]["explicit_degeneracy_sum"] == 180
    assert table["ArI:AKD98_S16_20_d"]["base_degeneracy"] == 240 and table["ArI:AKD98_S16_20_d"]["explicit_degeneracy_sum"] == 300
    assert all(r["effective_energy_shift_eV"] < 0 for r in table.values())
    dropped = s["dropped_transition_stats"]
    assert len(dropped["aggregated_super_pairs"]) == 28 and dropped["dropped_explicit_transition_count"] == 6953
    assert dropped["dropped_weighted_a_share_of_highhigh_band"] == pytest.approx(
        dropped["dropped_both_super_weighted_a_sum"] / (dropped["representable_both_super_weighted_a_sum"] + dropped["dropped_both_super_weighted_a_sum"]), rel=1e-9
    )
    assert dropped["dropped_unweighted_a_share_of_highhigh_band"] == pytest.approx(
        dropped["dropped_both_super_unweighted_a_sum"] / (dropped["representable_both_super_unweighted_a_sum"] + dropped["dropped_both_super_unweighted_a_sum"]), rel=1e-9
    )
    assert dropped["dropped_weighted_a_share_of_highhigh_band"] == pytest.approx(0.4320, abs=0.002)
    assert dropped["dropped_unweighted_a_share_of_highhigh_band"] == pytest.approx(0.3886, abs=0.002)
    for row in s["dropped_transition_flux_share"]:
        assert 0 <= row["dropped_flux_over_high_state_total_radiative"] < 0.01
    variant = s["variant_summary"]["M2R20_degbase_variant"]
    assert variant["max_fraction_diff_pp_over_12"] < 1e-3


def test_m4_detailed_balance_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_M4_DETAILED_BALANCE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M4 detailed balance summary not generated yet")
    s = _load("docs/CRV13_M4_DETAILED_BALANCE_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["pairing_info"]["M2E20_explicit"]["consistent_pair_count"] > 0
    assert s["pairing_info"]["M2R20_reduced"]["excluded_pair_count"] > 0
    reduced_pairing = s["pairing_info"]["M2R20_reduced"]
    assert reduced_pairing["excluded_by_category"] == {"aggregated_superlevel_effective": 606, "pre_existing_pair": 498}
    assert reduced_pairing["aggregated_superlevel_pairs_reconstructed"] == 0
    assert s["pairing_info"]["M2E20_explicit"]["excluded_by_category"] == {"pre_existing_pair": 498}
    explicit = s["summary_by_model"]["M2E20_explicit"]
    assert explicit["grid_node_Te1p5_max_abs_fraction_change_pp"] < 1e-6
    assert 0.001 < explicit["max_abs_fraction_change_pp_offgrid"] < 0.2
    assert explicit["reconstructed_deexcitation_processes_fixed_ne"] == s["pairing_info"]["M2E20_explicit"]["consistent_pair_count"]


def test_m4_dr_low_energy_audit_if_present() -> None:
    path = ROOT / "docs/CRV13_M4_DR_LOW_ENERGY_AUDIT_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M4 DR audit summary not generated yet")
    s = _load("docs/CRV13_M4_DR_LOW_ENERGY_AUDIT_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["decision"] == "KEEP_ARNOLD_TOTAL_DR_CONSTRAINT_NO_FINAL_STATE_ALLOCATION"
    assert len(s["dr_process_rows"]) == 3
    assert s["local_source_search"]["state_resolved_sources_found"] == []
    for row in s["dr_flux_share_by_condition"].values():
        assert 0 < row["flux_budget"]["DR_share_of_total_recombination_flux"] < 0.1


def test_m4_regression_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_M4_REGRESSION_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M4 regression summary not generated yet")
    s = _load("docs/CRV13_M4_REGRESSION_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["checks"]["budget_unchanged"] is True
    assert set(s["domain_sequences"]) == {"explicit_C10_M4E15_M4E20", "reduced_C10_M4R15_M4R20"}
    for seg in ("A_explicit_C10_to_M4E15", "B_explicit_M4E15_to_M4E20", "A_reduced_C10_to_M4R15", "B_reduced_M4R15_to_M4R20"):
        assert seg in s["segments"]
    assert "D_added_hh_ce_explicit_M2E20_to_M4E20" in s["comparisons"]
    row = next(r for r in s["comparisons"]["B_explicit_M4E15_to_M4E20"] if r["condition"] == "fixed_Te1.5_ne1e+18")
    for key in ("fraction_delta_signed_pp", "charge_fraction_max_abs_change_pp", "visible_NIR_signed_relative_change", "visible_NIR_abs_relative_change", "net_high_flux_abs_delta_m-3_s-1", "net_high_flux_delta_over_gross_exchange", "prev_flux_budget_m-3_s-1", "next_flux_budget_m-3_s-1", "ne_signed_relative_change"):
        assert key in row
    assert row["all_criteria_met"] == all(row["criteria"].values())
    assert set(s["quasineutral_feedback_vs_C10"]) == {"M4E15_hh_explicit", "M4E20_hh_explicit", "M4R15_hh_reduced", "M4R20_hh_reduced"}


def test_default_registry_unchanged_by_m4() -> None:
    registry = _load("configs/models/cr_model_registry_v1.0.0.json")
    defaults = [m["model_id"] for m in registry["models"] if m["role"] == "current_research_candidate"]
    assert defaults == ["crv12_306state"]


def test_tracked_m4_summaries_under_one_megabyte() -> None:
    for path in sorted((ROOT / "docs").glob("CRV13_M4*_SUMMARY.json")):
        assert path.stat().st_size < 1_000_000, path.name


def test_crv13_m4_report_if_present() -> None:
    path = ROOT / "docs/CRV13_M4_REPORT.zh.md"
    if not path.is_file():
        pytest.skip("CR v1.3 M4 report not generated yet")
    text = path.read_text(encoding="utf-8")
    for phrase in ("M4-01", "M4-02", "M4-03", "M4-04", "M4-05", "M4-06", "不构成实验验证", "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE"):
        assert phrase in text
