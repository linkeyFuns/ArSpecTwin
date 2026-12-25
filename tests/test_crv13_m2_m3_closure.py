# ruff: noqa: E501
"""CR v1.3 M2-M3 closure summaries and report invariants (skip when local artifacts are absent)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def test_m2_channel_coverage_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_M2_CHANNEL_COVERAGE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M2 channel coverage summary not generated yet")
    summary = _load("docs/CRV13_M2_CHANNEL_COVERAGE_SUMMARY.json")
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(summary["checks"].values())
    assert {"B306", "S15", "E20", "R15", "R20"} <= set(summary["models"])
    assert summary["models"]["M2E20_ce11_explicit"]["level_count"] == 560
    assert summary["superlevel_replacement_audit_after_m2_ce11"]["removed_not_rebuilt_total"] == 0
    assert summary["models"]["E20"]["level_count"] == 560
    assert summary["models"]["B306"]["level_count"] == 306
    unmapped = summary["open_boundaries"]["unmapped_ce_19p_20p_j0"]
    assert unmapped["skipped_blocks"] == 31
    assert unmapped["skipped_by_unmapped_state"][0]["unmapped_state_id"] == "ArI:CRV13_19p_tj0_r1"
    assert summary["superlevel_replacement_audit"]["removed_not_rebuilt_total"] > 0


def test_m2_assembly_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M2 assembly summary not generated yet")
    summary = _load("docs/CRV13_M2_ASSEMBLY_SUMMARY.json")
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(summary["checks"].values())
    assert summary["research_only"] is True and summary["production_admission"] is False
    assert summary["ce_pairs_total"] == summary["expected_pairs_by_energy_order"]
    assert len(summary["lower_group_pair_counts"]) == 11
    models = summary["models"]
    assert models["M2E20_ce11_explicit"]["level_count"] == 560
    assert models["M2E15_ce11_explicit"]["level_count"] == 430
    assert models["M2R20_ce11_reduced"]["level_count"] == 306
    assert models["M2R15_ce11_reduced"]["level_count"] == 303
    comparison = summary["old_5group_vs_new_11group_common_pair_comparison"]
    assert comparison["common_pairs"] > 0
    assert 0.5 < comparison["ratio_median"] < 2.0
    assert len(summary["fac_inputs"]["input_file_sha256"]) == 15


def test_m3_ionization_tbr_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_M3_IONIZATION_TBR_AUDIT_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M3 ionization/TBR audit not generated yet")
    summary = _load("docs/CRV13_M3_IONIZATION_TBR_AUDIT_SUMMARY.json")
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(summary["checks"].values())
    assert summary["ci_process_count"] == 520 and summary["tbr_process_count"] == 520
    assert summary["threshold_audit"]["clamped_threshold_count"] == 0
    assert summary["threshold_audit"]["min_threshold_eV"] > 0
    assert summary["tbr_detailed_balance"]["max_relative_error"] < 1e-10
    assert summary["unit_counts"] == {"m3/s": 520, "m6/s": 520}
    assert len(summary["independent_integration_crosscheck"]) >= 4


def test_m3_radiative_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_M3_RADIATIVE_AUDIT_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M3 radiative audit not generated yet")
    summary = _load("docs/CRV13_M3_RADIATIVE_AUDIT_SUMMARY.json")
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(summary["checks"].values())
    assert summary["fac_tr_configuration_mismatches"] == []
    assert summary["rr_new_process_count"] == 520
    assert summary["dr_process_count"] == 3
    assert summary["new_state_radiative_lifetime_range_s"][0] > 0


def test_m3_exact_reduction_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_M3_EXACT_REDUCTION_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M3 exact reduction summary not generated yet")
    summary = _load("docs/CRV13_M3_EXACT_REDUCTION_SUMMARY.json")
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(summary["checks"].values())
    for row in summary["conditions"].values():
        exact = row["exact_reduction_eliminated_n11_20"]
        assert exact["population_difference_vs_explicit"]["max_rel_to_peak"] < 1e-8
        assert exact["metrics_max_fraction_diff_pp_vs_explicit"] < 1e-6
        assert row["statistical_weight_reduction_R20_vs_explicit_fixed_baseline_ne"]["charge_fraction_max_change_pp"] > 0


def test_m3_cutoff_regression_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_M3_REGRESSION_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M3 cutoff regression summary not generated yet")
    summary = _load("docs/CRV13_M3_REGRESSION_SUMMARY.json")
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(summary["checks"].values())
    assert summary["checks"]["budget_unchanged"] is True
    assert set(summary["domain_sequences"]) == {"explicit_C10_M2E15_M2E20", "reduced_C10_M2R15_M2R20"}
    for segment in ("A_explicit_C10_to_M2E15", "B_explicit_M2E15_to_M2E20", "A_reduced_C10_to_M2R15", "B_reduced_M2R15_to_M2R20"):
        assert segment in summary["segments"]
    key_row = summary["comparisons"]["B_explicit_M2E15_to_M2E20"][0]
    for key in (
        "fraction_delta_signed_pp", "charge_fraction_max_abs_change_pp",
        "visible_NIR_signed_relative_change", "visible_NIR_abs_relative_change_used_by_criterion",
        "net_high_flux_abs_delta_m-3_s-1", "net_high_flux_delta_over_gross_exchange",
        "prev_flux_budget_m-3_s-1", "next_flux_budget_m-3_s-1",
        "tagged_cascade_effective_rate_signed_relative_change", "tagged_cascade_abs_relative_change_used_by_criterion",
        "ne_signed_relative_change",
    ):
        assert key in key_row
    for row in summary["comparisons"]["B_explicit_M2E15_to_M2E20"]:
        assert row["undefined_relative_changes"] == {} or isinstance(row["undefined_relative_changes"], dict)
    assert set(summary["quasineutral_feedback_vs_C10"]) == {
        "M2E15_explicit_n11_15", "M2E20_explicit_n11_20", "M2R15_reduced_n11_15", "M2R20_reduced_n11_20"
    }


def test_default_registry_unchanged_by_m2_m3() -> None:
    registry = _load("configs/models/cr_model_registry_v1.0.0.json")
    defaults = [m["model_id"] for m in registry["models"] if m["role"] == "current_research_candidate"]
    assert defaults == ["crv12_306state"]


def test_crv13_m2_m3_report_if_present() -> None:
    path = ROOT / "docs/CRV13_M2_M3_REPORT.zh.md"
    if not path.is_file():
        pytest.skip("CR v1.3 M2-M3 report not generated yet")
    text = path.read_text(encoding="utf-8")
    for phrase in ("M2-01", "M2-02", "M2-03", "M3-01", "M3-02", "M3-03", "M3-04", "不构成实验验证", "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE"):
        assert phrase in text


def test_superlevel_reduction_reproduces_frozen_R20_counts() -> None:
    assembly_path = ROOT / "docs/CRV13_SPD_ASSEMBLY_SUMMARY.json"
    if not assembly_path.is_file():
        pytest.skip("CR v1.3 assembly summary absent")
    assembly = _load("docs/CRV13_SPD_ASSEMBLY_SUMMARY.json")
    e20_path = ROOT / assembly["models"]["E20_explicit_n11_20"]["dataset_path"]
    r20_path = ROOT / assembly["models"]["R20_reduced_n11_20"]["dataset_path"]
    if not e20_path.is_file() or not r20_path.is_file():
        pytest.skip("local CR v1.3 E20/R20 datasets absent")
    from arspectwin.atomic.kinetic_data import AtomicKineticDataset
    from arspectwin.simulate.cr_model_registry import (
        get_model_entry,
        load_registry,
        verify_model_dataset,
    )
    from arspectwin.simulate.cr_superlevel_reduction import aggregate_bands_to_superlevels

    e20 = AtomicKineticDataset.model_validate_json(e20_path.read_text(encoding="utf-8"))
    frozen_r20 = AtomicKineticDataset.model_validate_json(r20_path.read_text(encoding="utf-8"))
    base = verify_model_dataset(get_model_entry(load_registry(), "crv12_306state"))
    supers = {"ArI:AKD98_S11_15_s", "ArI:AKD98_S11_15_p", "ArI:AKD98_S11_15_d", "ArI:AKD98_S16_20_s", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_d"}
    rebuilt, meta = aggregate_bands_to_superlevels(e20, base, snapshot_id="reduction-parity-check", source_version="parity-check", selected_super_ids=supers)
    assert len(rebuilt.snapshot.levels) == len(frozen_r20.snapshot.levels) == 306
    assert len(rebuilt.snapshot.transitions) == len(frozen_r20.snapshot.transitions) == 22114
    assert len(rebuilt.processes) == len(frozen_r20.processes) == 18615
    assert meta["internal_transitions_dropped"] == 5789
    assert meta["nonpositive_superlevel_gap_transitions_dropped"] == 28
