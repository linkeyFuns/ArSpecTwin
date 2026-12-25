# ruff: noqa: E501
"""ADH-13..15 and AKD-57..66 overnight closure summary and contract tests."""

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
def test_adh13_15_dataset_binding_reproducibility_quality_gate() -> None:
    adh13 = _summary("ADH_13_DATASET_BINDING_SUMMARY.json")
    adh14 = _summary("ADH_14_FAC_REPRODUCIBILITY_SUMMARY.json")
    adh15 = _summary("ADH_15_QUALITY_GATE_SUMMARY.json")
    for payload in (adh13, adh14, adh15):
        assert payload["research_only"] is True
        assert payload["production_admission"] is False
    assert all(adh13["source_binding_checks"].values())
    baseline_row = next(row for row in adh13["scenario_rows"] if row["scenario"] == "baseline")
    assert baseline_row["level_count"] == 53
    assert baseline_row["transition_count"] == 122
    assert baseline_row["kinetic_process_count"] == 1368
    assert adh14["status"] == "PASS"
    assert all(adh14["replay_checks"].values())
    assert all(adh14["cancel_checks"].values())
    assert adh15["status"] == "PASS"
    assert all(adh15["checks"].values())
    metrics = adh15["dataset_reports"]["baseline"]["research_scenario"]["metrics"]
    assert metrics["level_count"] == 53
    assert metrics["effective_mixed_count"] == 0
    assert metrics["detailed_balance_median_abs_ln_residual"] <= 0.6931471805599453 + 1e-9


@pytest.mark.local_processed_data
def test_akd57_akd58_rr_path_and_dr_feasibility() -> None:
    rr = _summary("AKD_57_RR_GRADED_CONFIG_SUMMARY.json")
    dr = _summary("AKD_58_FAC_DR_FEASIBILITY_SUMMARY.json")
    assert rr["research_only"] is True and rr["production_admission"] is False
    assert len(rr["tiers"]) == 5
    assert rr["tiers"]["tier4_6sp5d"]["rr_rate_at_2eV_m3_s"] > rr["tiers"]["tier0_ground"]["rr_rate_at_2eV_m3_s"]
    assert rr["convergence_criterion"]["converged"] is False
    assert rr["tiers"]["tier4_6sp5d"]["ground_thresholds_eV"]
    assert rr["tiers"]["tier4_6sp5d"]["threshold_sensitivity_diagnostic"] is not None
    assert "upper_ensemble_weighting" in rr["tiers"]["tier4_6sp5d"]
    assert dr["interface_symbols"]["has_DRTable"] is False
    assert dr["interface_symbols"]["has_AITable"] is True
    assert dr["interface_symbols"]["has_crm_DRBranch"] is True
    assert dr["low_energy_window_1_to_4p5_eV"]["resonances_found_in_pilot"] is False
    assert "not" in dr["capability_conclusion"].lower()


@pytest.mark.local_processed_data
def test_akd59_akd60_recombination_and_ionization_arbitration() -> None:
    recomb = _summary("AKD_59_CASCADE_EFFECTIVE_COMPARISON_SUMMARY.json")
    ion = _summary("AKD_60_GROUND_IONIZATION_ARBITRATION_SUMMARY.json")
    assert recomb["interpretation"]["no_adf11_state_split"] is True
    assert recomb["interpretation"]["no_acd_minus_rr_tbr_as_true_dr"] is True
    assert recomb["at_2eV"]["ratio_model_total_to_adf11_acd"] > 1.0
    cascade = recomb["at_2eV"]["cascade"]
    assert cascade["radiative_cascade_flux_into_ArI_ground_m-3_s-1"] > 0.0
    assert "not be added" in cascade["cascade_definition"]
    assert len(recomb["remaining_missing_channels"]) >= 5
    assert ion["at_2eV"]["nifs_aladdin_ar1_ratio_to_adf07_dere07"] > 1.0
    assert ion["arbitration_findings"]["source_retention"].startswith("No source is deleted")
    assert ion["thresholds_eV"]["fac_ar1_small"]
    assert ion["diagnostics"]["fac_threshold_shift_to_nist"]["fac_ar1_large"]["relative_change_2eV"] < 0.0
    assert ion["diagnostics"]["integration_scheme"]["truncation_100eV_ratio_at_2eV"]["nifs_aladdin_ar1"] > 0.999


@pytest.mark.local_processed_data
def test_akd61_akd62_akd63_mapping_units_channels() -> None:
    ar1 = _summary("AKD_61_AR1_4S4P_FAC_IONIZATION_SUMMARY.json")
    ar2 = _summary("AKD_62_AR2_4D4F_IONIZATION_SUMMARY.json")
    net = _summary("AKD_63_KEY_LEVELS_RADIATIVE_NETWORK_SUMMARY.json")
    assert ar1["state_mapping"]["checks"]["adh09_17state"]["all_4p_unique"] is True
    assert ar1["absolute_units"]["conversion"].startswith("FAC .cir printed rate")
    assert ar1["high_metastable_flux"]["rows"][-1]["metastable_multiplier_applied_to_4s_group"] == 30.0
    assert ar2["initial_states"]["mapped_count"] == 8
    assert ar2["initial_states"]["electron_count_check"]["initial_are_17"] is True
    assert ar2["initial_states"]["electron_count_check"]["final_are_16"] is True
    assert ar2["paired_process_scenarios"]["FAC_4D4F_raw"]["tbr_pairing"]["tbr_roundtrip_max_relative_error"] == 0.0
    assert ar2["basis_convergence"]["available"] is True
    assert ar2["fac_absolute_units"]["cross_section_printed_grid_verification"]["printed_info"]["available"] is True
    assert net["t34_crosscheck"]["classification"] == "manual_research_candidate_pending_human_review"
    assert net["t34_channel_completeness"]["formal_recommendation_ready"] is False
    assert net["t34_channel_completeness"]["radiative_entry_missing"] is True
    assert net["missing_A_and_energy_order_audit"]["missing_A_pair_count"] == 40
    assert net["missing_A_and_energy_order_audit"]["conflict_pair_count"] == 40
    assert net["four_p_2d2p_inventory"]["count"] >= 4


@pytest.mark.local_processed_data
def test_akd64_akd65_akd66_traceable_datasets_multicondition_acceptance() -> None:
    ds = _summary("AKD_64_TRACEABLE_DATASETS_SUMMARY.json")
    cr = _summary("AKD_65_MULTICONDITION_CR_SUMMARY.json")
    acc = _summary("AKD_66_ACCEPTANCE_MATRIX_SUMMARY.json")
    assert ds["status"] == "PASS"
    assert all(ds["checks"].values())
    assert len(ds["datasets"]) >= 3
    baseline = ds["datasets"]["baseline_53state"]
    assert baseline["level_count"] == 53 and baseline["transition_count"] == 122 and baseline["kinetic_process_count"] == 1368
    assert baseline["quality_gate_strict"]["accepted"] is False
    assert baseline["quality_gate_research_scenario"]["accepted"] is True
    assert ds["explicit_no_silent_filling"]["adf11_effective_coefficients_not_split"] is True
    assert cr["status"] == "PASS"
    assert all(cr["checks"].values())
    assert abs(sum(cr["reference_fixed_ne"]["fractions"].values()) - 1.0) < 1e-10
    assert cr["uncertainty"]["detailed_balance_pair_factor_preserved"] is True
    assert cr["high_metastable"]["transient"]["rows"][0]["initial_ArI_4s_fraction"] == pytest.approx(0.2)
    assert "native 1.0-4.5 eV" in cr["working_domain"]["baseline_53state:fixed_ne"]["note"]
    assert acc["acceptance_summary"]["numerical_closure"] == "PASS"
    assert acc["acceptance_summary"]["atomic_data_closure"] == "NOT_CLOSED"
    assert acc["acceptance_summary"]["experimental_validation"] == "OPEN"
    assert acc["acceptance_summary"]["independent_review"] == "OPEN_PENDING"
    assert len(acc["matrix"]) >= 10
    figure = acc["figures"][0]
    for suffix, relative_path in figure["files"].items():
        file_path = ROOT / relative_path
        assert file_path.is_file()
        assert hashlib.sha256(file_path.read_bytes()).hexdigest() == figure["sha256"][suffix]

@pytest.mark.local_processed_data
def test_akd67_akd68_rydberg_tail_and_dense_ci_grid() -> None:
    tail = _summary("AKD_67_RR_RYDBERG_TAIL_SUMMARY.json")
    dense = _summary("AKD_68_DENSE_CI_GRID_SUMMARY.json")
    assert tail["status"] == "COMPLETED"
    assert tail["convergence_criterion"]["converged"] is False
    assert tail["tiers"]["tier8_10sp9d"]["rr_rate_at_2eV_m3_s"] > tail["tiers"]["tier6_8sp7d"]["rr_rate_at_2eV_m3_s"]
    assert len(tail["adjacent_relative_changes"]) == 4
    assert abs(tail["last_step_relative_change"]) > 0.05
    assert dense["status"] == "PASS"
    assert dense["checks"]["ar1_dense_completed"] is True
    assert dense["checks"]["ar2_dense_completed"] is True
    assert dense["checks"]["printed_grid_ratio_improved"] is True
    assert dense["checks"]["dense_level_mapping_valid"] is True
    assert dense["results"]["ar1_4s4p"]["dense_printed_grid_over_cir_internal"]["median"] > 0.99
    assert dense["results"]["ar2_4d4f"]["dense_printed_grid_over_cir_internal"]["median"] > 0.99
    assert dense["results"]["ar2_4d4f"]["dense_vs_default_rate_ratio_at_2eV"]["median"] > 1.1
