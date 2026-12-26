# ruff: noqa: E501
"""CR v1.3 M6 closure summaries and report invariants (skip when local artifacts are absent)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def test_m6_missing_priority_if_present() -> None:
    path = ROOT / "docs/CRV13_M6_MISSING_PRIORITY_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M6 missing-priority summary not generated yet")
    s = _load("docs/CRV13_M6_MISSING_PRIORITY_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["explicit_state_count"] == 505
    assert s["existing_excitation_pairs_within_505_states"] == 45789
    assert s["missing_excitation_pairs_total"] == 81471
    assert s["existing_excitation_pairs_within_505_states"] + s["missing_excitation_pairs_total"] == 127260
    assert s["dataset_excitation_process_count_all_species"] == 46880
    common = s["truncation_common_data_check"]
    assert common["shared_levels_identical"] and common["common_process_values_identical"] and common["m5e15_processes_all_in_m5e20"]
    assert common["c10hh_vs_m5e20_common_highhigh_process_count"] == 24768 and common["c10hh_vs_m5e20_common_highhigh_identical"]


def test_m6_deviation_repair_if_present() -> None:
    path = ROOT / "docs/CRV13_M6_DEVIATION_REPAIR_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M6 deviation repair summary not generated yet")
    s = _load("docs/CRV13_M6_DEVIATION_REPAIR_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    audit = s["audit_by_model"]["M5E20_hh_explicit"]
    assert audit["excluded_pair_count"] == 498
    assert audit["species_pair_counts"] == {"ArII->ArII": 488, "ArIII->ArIII": 10}
    meta = s["repaired_models_meta"]
    assert meta["M5E20_hh_explicit"]["consistent_pair_count_after"] == 46880
    assert meta["M5E20_hh_explicit"]["excluded_pair_count_after"] == 0
    assert meta["M5R20_hh_reduced"]["excluded_pair_count_after"] == 606
    assert meta["M5R20_hh_reduced"]["excluded_by_category_after"] == {"aggregated_superlevel_effective": 606}
    assert meta["M5E20_hh_explicit"]["max_grid_relative_error_after"] < 1e-12
    rank = s["flux_ranking_by_condition"]["fixed_Te1.5_ne1e+18"]
    assert rank["top_1_flux_share"] > 0.999
    assert rank["top_15"][0]["low"] == "ArII:T01" and rank["top_15"][0]["high"] == "ArII:T02"
    for ct in ("explicit", "reduced"):
        for row in s["repair_impact_vs_m5"][ct].values():
            assert abs(row["fraction_delta_signed_pp"]["ArI"]) < 0.01
            assert row["all_criteria_met"] is True
    assert set(s["repaired_models"]) == {"M6A_E20_hh_explicit", "M6A_E15_hh_explicit", "M6A_R20_hh_reduced", "M6A_R15_hh_reduced"}


def test_m6_unified_assembly_if_present() -> None:
    path = ROOT / "docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M6 unified assembly summary not generated yet")
    s = _load("docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    exp = s["expected_sets"]
    assert exp["spd_cross"]["computed_pairs"] == exp["spd_cross"]["expected_pairs"] == 16900
    assert exp["fg_internal"]["computed_pairs"] == exp["fg_internal"]["expected_pairs"] == 9504
    assert exp["fg_internal"]["residual_same_config_pairs_not_computed"] == 792
    assert exp["fgspd_selected"]["computed_pairs"] == exp["fgspd_selected"]["expected_pairs"] == 12480
    assert exp["low"]["missing_low_baseline_pairs_total"] == 51
    assert exp["low"]["low_missing_pairs_remaining_after_fac"] == 51 - s["low_filter_stats"]["added_pairs"]
    counts = s["new_pair_class_counts"]
    assert s["new_pairs_total"] == sum(counts.values()) == 16900 + 9504 + 12480 + s["low_filter_stats"]["added_pairs"]
    assert all(stats["best_match_mismatch_count"] == 0 and stats["min_self_overlap"] > 0.7 for stats in s["mapping_stats"].values())
    assert all(item["max_relative_formula_error"] < 2e-4 and item["max_relative_model_vs_printed_rate_error"] < 1e-6 for item in s["source_stats"])
    m = s["models"]
    assert m["M6E20_unified_explicit"]["level_count"] == 560 and m["M6E15_unified_explicit"]["level_count"] == 430
    assert m["M6R20_unified_reduced"]["level_count"] == 306 and m["M6R15_unified_reduced"]["level_count"] == 303
    assert m["M6E20_unified_explicit"]["process_count"] > m["M6E15_unified_explicit"]["process_count"] > 70015
    assert s["flipped_pair_audit"]["total_flipped"] == 24
    assert s["flipped_pair_audit"]["max_backreconstruction_relative_error"] < 1e-12
    preservation = s["reduced_process_preservation"]
    assert preservation["M6R20"]["preserved_count"] == preservation["M6R20"]["explicit_unmapped_count"] == 61993
    assert preservation["M6R15"]["preserved_count"] == preservation["M6R15"]["explicit_unmapped_count"] == 61993
    assert preservation["M6R20"]["m4_hh_retained_count"] == 24768 and preservation["M6R15"]["m4_hh_retained_count"] == 24768
    assert preservation["M6R20"]["m6_retained_count"] == 19018 and preservation["M6R15"]["m6_retained_count"] == 19018
    assert m["M6R20_unified_reduced"]["process_count"] == 63835 and m["M6R15_unified_reduced"]["process_count"] == 62905
    nd = s["near_degenerate_rate_audit"]
    assert nd["new_excitation_pair_count"] == 38889
    assert nd["new_max_to_old_max_ratio"] > 20
    gap_row = next(r for r in nd["gap_threshold_screening"] if abs(r["gap_threshold_eV"] - 0.01) < 1e-12)
    assert gap_row["pair_count"] == 1566 and gap_row["rate_sum_share_at_Te1p5"] > 0.9


def test_m6_regression_if_present() -> None:
    path = ROOT / "docs/CRV13_M6_REGRESSION_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M6 regression summary not generated yet")
    s = _load("docs/CRV13_M6_REGRESSION_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["checks"]["budget_unchanged"] is True
    for key in ("fair_A_explicit_C10hh_to_M6E15", "fair_A_reduced_C10hh_to_M6R15", "fair_B_explicit_M6E15_to_M6E20", "fair_B_reduced_M6R15_to_M6R20", "M5_to_M6_explicit_M5E20_to_M6E20", "M5_to_M6_reduced_M5R20_to_M6R20"):
        assert key in s["segments"]
    assert set(s["domain_sequences"]) == {"fair_explicit_C10hh_M6E15_M6E20", "fair_reduced_C10hh_M6R15_M6R20"}
    assert set(s["marginal_channel_groups_key_conditions"]) == {"base_M6A_E20", "plus_spd_cross", "plus_spd_cross_fg_internal", "plus_spd_fg_fgspd", "plus_all_m6E20"}
    assert s["checks"]["near_degenerate_sensitivity_computed"] is True
    sens = s["near_degenerate_sensitivity"]
    assert sens["gap_cut_eV"] == 0.01 and sens["screened_model_process_count"] < sens["full_model_process_count"]
    assert set(sens["key_conditions"]) == {"fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"}
    for label in ("M5_to_M6_explicit_M5E20_to_M6E20", "M5_to_M6_reduced_M5R20_to_M6R20"):
        assert label in s["relative_vs_absolute_net_flux_diagnosis"]
    for label in ("M5_to_M6_explicit_M5E20_to_M6E20", "M5_to_M6_reduced_M5R20_to_M6R20", "fair_A_explicit_C10hh_to_M6E15", "fair_A_reduced_C10hh_to_M6R15"):
        row = next(r for r in s["comparisons"][label] if r["condition"] == "fixed_Te1.5_ne1e+17")
        for key in ("fraction_delta_signed_pp", "charge_fraction_max_abs_change_pp", "visible_NIR_abs_relative_change", "net_high_effective_rate_abs_relative_change", "net_high_flux_abs_delta_m-3_s-1", "net_high_flux_delta_over_gross_exchange", "all_criteria_met"):
            assert key in row
        assert row["all_criteria_met"] == all(row["criteria"].values())


def test_m6_assets_and_report_if_present() -> None:
    manifest_path = ROOT / "docs/CRV13_M6_ASSET_MANIFEST.json"
    if not manifest_path.is_file():
        pytest.skip("M6 asset manifest not generated yet")
    m = _load("docs/CRV13_M6_ASSET_MANIFEST.json")
    assert m["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(m["checks"].values())
    assert m["asset_count"] == 111 and len(m["assets"]) == 111
    assert all(item["restore_verified"] for item in m["assets"])
    for path in sorted((ROOT / "docs").glob("CRV13_M6*_SUMMARY.json")):
        assert path.stat().st_size < 1_000_000, path.name
    report = ROOT / "docs/CRV13_M6_REPORT.zh.md"
    assert report.is_file()
    text = report.read_text(encoding="utf-8")
    for phrase in ("M6-01", "M6-02", "M6-03", "M6-04", "M6-05", "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE", "不构成实验验证", "81,471"):
        assert phrase in text
    for marker in ("{key_fair", ":+.1f", "{prio[", "{asm[", "{reg[", "{repair["):
        assert marker not in text


def test_default_registry_unchanged_by_m6() -> None:
    registry = _load("configs/models/cr_model_registry_v1.0.0.json")
    defaults = [m["model_id"] for m in registry["models"] if m["role"] == "current_research_candidate"]
    assert defaults == ["crv12_306state"]
