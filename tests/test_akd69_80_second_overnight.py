# ruff: noqa: E501
"""AKD-69..80 second overnight atomic-data closure tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _summary(name: str) -> dict:
    path = ROOT / "docs" / name
    if not path.is_file():
        pytest.skip(f"{name} summary not present locally")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.local_processed_data
def test_akd69_akd70_rr_definition_and_tail_convergence() -> None:
    s69 = _summary("AKD_69_RR_DEFINITION_INTEGRATION_SUMMARY.json")
    s70 = _summary("AKD_70_RR_HIGH_NL_CONVERGENCE_SUMMARY.json")
    assert s69["status"] == "PASS"
    assert s69["channel_count"] == 352
    assert s69["structure_checks"]["all_lower_states_bound_below_lowest_target_threshold"] is True
    assert s69["structure_checks"]["autoionizing_or_nonbound_lower_indices"] == []
    assert s69["milne_relation"]["median_relative_residual"] < 1e-4
    assert s69["integration_verification"]["channel_shared_vs_robust_max_relative_difference"] < 1e-6
    assert s69["integration_verification"]["rr_zero_point_count_total"] == 0
    assert all(r["robust_relative_error_vs_analytic"] < 1e-6 for r in s69["integration_verification"]["analytic_benchmarks"])
    assert s70["status"] == "COMPLETED"
    assert len(s70["convergence_rows"]) == 4
    assert s70["convergence_criterion"]["converged"] is False
    assert s70["last_step_relative_change_at_2eV"] > 0.05
    assert s70["tiers"]["tier11_n15"]["rr_rate_at_2eV_m3_s"] > s70["tiers"]["tier10_n12"]["rr_rate_at_2eV_m3_s"]
    assert s70["adjacent_relative_changes"][0]["from_tier"] == "tier8_10sp9d"
    assert "4f" in s70["l_convergence"]["included_l"][-1]


@pytest.mark.local_processed_data
def test_akd71_state_resolved_rr_cr_model() -> None:
    s71 = _summary("AKD_71_STATE_RESOLVED_RR_CR_SUMMARY.json")
    assert s71["status"] == "PASS"
    assert all(s71["checks"].values())
    assert s71["state_mapping"]["mapping_valid"] is True
    assert s71["state_mapping"]["mapped_bound_levels"] == 15
    assert s71["process_replacement"]["old_RR_process_count"] == 2
    assert s71["process_replacement"]["new_FAC_state_resolved_process_count"] == 29
    assert s71["process_replacement"]["candidate_kinetic_process_count"] == 1395
    diff = s71["at_2eV_comparison"]["difference"]
    assert diff["fractions_delta_ArI"] < -0.2
    assert diff["relative_change_gross_recomb_flux"] < -0.5
    assert diff["relative_change_visible_NIR_radiance"] > 0.2
    assert s71["datasets"]["FAC_state_resolved_RR_candidate"]["quality_research_accepted"] is True
    assert s71["datasets"]["FAC_state_resolved_RR_candidate"]["quality_strict_accepted"] is False
    assert s71["high_rydberg_boundary"]["unresolved_channel_count"] > 300


@pytest.mark.local_processed_data
def test_akd72_akd73_dr_and_literature_boundaries() -> None:
    s72 = _summary("AKD_72_LOW_ENERGY_DR_PROBE_SUMMARY.json")
    s73 = _summary("AKD_73_RECOMBINATION_LITERATURE_OCR_SUMMARY.json")
    assert s72["status"] == "PROBED"
    assert s72["autoionization"]["record_count"] > 1000
    assert s72["autoionization"]["count_below_1eV"] == 0
    assert s72["autoionization"]["count_1_to_4p5eV"] == 0
    assert s72["autoionization"]["resonance_energy_min_max_eV"][0] > 4.5
    assert s72["radiative_stabilization"]["dr_count_below_4p5eV"] == 0
    assert s73["documents"][0]["ocr_pages"] == 129
    assert s73["documents"][1]["ocr_pages"] == 210
    assert s73["nifs_data_054"]["numeric_data_extracted"] == 0
    assert s73["nifs_data_072"]["scope_exclusion_of_argon_ions_verified"] is True
    assert s73["nifs_data_072"]["numeric_data_extracted"] == 0


@pytest.mark.local_processed_data
def test_akd74_akd75_ionization_and_dense_grid_dataset() -> None:
    s74 = _summary("AKD_74_GROUND_IONIZATION_ARBITRATION_SUMMARY.json")
    s75 = _summary("AKD_75_DENSE_IONIZATION_DATASET_SUMMARY.json")
    assert s74["ratio_ca09_over_dere07_1_to_4p5eV"]["at_2eV"] > 10.0
    assert s74["ratio_ca09_over_dere07_1_to_4p5eV"]["min"] > 5.0
    assert "dere07" in s74["arbitration"]["recommendation"] and "ca09" in s74["arbitration"]["recommendation"]
    assert s75["status"] == "PASS"
    assert all(s75["checks"].values())
    ratio = s75["ar2_4d4f_dense"]["ratio_dense_fac_over_adf07_term_at_2eV"]
    assert 0.95 < ratio["min"] <= ratio["max"] < 1.06
    assert s75["process_rebuild"]["tbr_roundtrip_max_relative_error"] == 0.0
    assert s75["dataset"]["quality_research_accepted"] is True
    assert s75["dataset"]["quality_strict_accepted"] is False


@pytest.mark.local_processed_data
def test_akd78_akd79_akd80_unified_datasets_cr_and_acceptance() -> None:
    s78 = _summary("AKD_78_UNIFIED_DATASETS_SUMMARY.json")
    s79 = _summary("AKD_79_MULTICONDITION_CR_SUMMARY.json")
    s80 = _summary("AKD_80_SECOND_OVERNIGHT_ACCEPTANCE_SUMMARY.json")
    assert s78["status"] == "PASS"
    assert all(s78["checks"].values())
    assert len(s78["datasets"]) == 5
    assert s78["datasets"]["D_RR_plus_dense_ionization_combined"]["kinetic_process_count"] == 1395
    assert s78["datasets"]["D_RR_plus_dense_ionization_combined"]["source_counts"].get("fac-akd68-dense-ci-ar2-4d4f", 0) > 0
    assert s78["datasets"]["D_RR_plus_dense_ionization_combined"]["source_counts"].get("fac_akd69_rr_state_resolved", 0) > 0
    assert s79["status"] == "PASS"
    assert all(s79["checks"].values())
    ref = s79["reference_fixed"]
    assert ref["D_RR_plus_dense_ionization_combined"]["fraction_ArI"] < 0.1
    assert ref["A_baseline_53state"]["fraction_ArI"] > 0.3
    assert ref["D_RR_plus_dense_ionization_combined"]["visible_NIR_300_900_line_sum_W_m2_sr"] > ref["A_baseline_53state"]["visible_NIR_300_900_line_sum_W_m2_sr"]
    assert {"full_band_line_sum_W_m2_sr", "visible_NIR_300_900_line_sum_W_m2_sr"} <= set(ref["D_RR_plus_dense_ionization_combined"])
    assert s80["status"] == "PARTIAL_CLOSED_WITH_EXPLICIT_GAPS"
    acc = s80["acceptance_summary"]
    assert acc["rr_definition_units_integration"] == "PASS"
    assert acc["rr_n_l_grid_convergence"] == "NOT_CONVERGED"
    assert acc["state_resolved_rr_cr_dataset"] == "RESEARCH_CANDIDATE_PASS"
    assert acc["low_energy_dr"] == "OPEN_UNRESOLVED"
    assert acc["experimental_validation"] == "OPEN"
    assert acc["independent_review"] == "OPEN_PENDING"
    figure = s80["figures"][0]
    for suffix, relative_path in figure["files"].items():
        file_path = ROOT / relative_path
        assert file_path.is_file()
        assert hashlib.sha256(file_path.read_bytes()).hexdigest() == figure["sha256"][suffix]
