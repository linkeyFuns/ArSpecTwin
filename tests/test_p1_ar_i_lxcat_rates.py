"""Tests for P1 Ar I LXCat data review and candidate-rate impact assessment."""

from __future__ import annotations

from pathlib import Path

import pytest

from arspectwin.simulate.ar_coupled_theory import ATM01Assumptions, build_aligned_atm01_dataset
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from scripts.audit_p1_ar_i_lxcat_rates import (
    _aligned_id_map,
    _ngfsrdw_inventory,
    _puech_inventory,
    run_audit,
)

_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.local_raw_data
@pytest.mark.local_reports
def test_p1_source_inventory_and_coverage_match_aligned_topology() -> None:
    repo = M2PublicSourceRepository.for_project_root(_ROOT)
    loaded = repo.load_public_inputs()
    atomic = loaded.atomic_loaded.snapshot
    dataset = build_aligned_atm01_dataset(ATM01Assumptions())
    aligned_ids = _aligned_id_map(atomic, dataset)
    assert len(aligned_ids) == 14
    assert aligned_ids["ar-i-level-6d4b0125ffa8"] == "ArI:4s1"
    assert aligned_ids["ar-i-level-e598463391b3"] == "ArI:4p10"

    puech = _puech_inventory(_ROOT, atomic, aligned_ids)
    assert puech["total_processes"] == 42
    assert puech["process_counts"] == {"ELASTIC": 1, "EXCITATION": 40, "IONIZATION": 1}
    assert len(puech["mapped_rows"]) == 14
    assert puech["unused_excitation_count"] == 26
    assert puech["threshold_max_abs_minus_gap_eV"] < 0.002
    assert puech["ionization_identity"]["process_id"] == "lxcat-cb3f2db771db9778"
    assert puech["ionization_identity"]["threshold_eV"] == 15.8
    assert puech["rights"]["redistribution_allowed"] is False

    ngfsrdw = _ngfsrdw_inventory(_ROOT, atomic, aligned_ids)
    assert ngfsrdw["stepwise_mapped_count"] == 39
    assert ngfsrdw["stepwise_supported_count"] == 34
    assert ngfsrdw["stepwise_unsupported_count"] == 5
    assert len(ngfsrdw["stepwise_missing_rows"]) == 6
    statuses = {row["status"] for row in ngfsrdw["stepwise_missing_rows"]}
    assert statuses == {"absent_from_export", "missing_threshold_interval"}
    assert len(ngfsrdw["mixing_rows"]) == 6
    assert len(ngfsrdw["mixing_conflicts"]) == 1
    conflict = ngfsrdw["mixing_conflicts"][0]
    assert conflict["energy_eV"] == 5.0
    assert conflict["first_sigma_m2"] == pytest.approx(6.34e-20)
    assert conflict["last_sigma_m2"] == pytest.approx(6.34425e-20)
    assert ngfsrdw["stepwise_human_review_granted"] is False
    assert ngfsrdw["threshold_model_physically_validated"] is False


@pytest.mark.local_raw_data
@pytest.mark.local_reports
def test_p1_run_audit_rates_and_counterfactual_impact(tmp_path: Path) -> None:
    output = tmp_path / "p1-audit"
    results = run_audit(output)
    assert results["production_modified"] is False
    assert results["coverage"]["total_pairs_covered"] == 54
    assert results["coverage"]["total_pairs_inventory"] == 60
    assert results["coverage"]["stepwise_pairs_covered"] == 34
    assert results["coverage"]["stepwise_pairs_missing"] == 6
    summary = results["rate_summary"]
    assert set(summary) == {"ground_to_4s", "ground_to_4p", "stepwise_4s_to_4p", "mixing_4s"}
    assert summary["ground_to_4s"]["pair_count"] == 4
    assert summary["ground_to_4p"]["pair_count"] == 10
    assert summary["stepwise_4s_to_4p"]["pair_count"] == 34
    assert summary["mixing_4s"]["pair_count"] == 6
    assert summary["stepwise_4s_to_4p"]["ratio_at_2eV_max"] > 10.0
    assert summary["mixing_4s"]["ratio_at_2eV_max"] > 10.0
    assert results["ionization_comparison_summary"]["puech_threshold_eV"] == 15.8
    at_2 = results["ionization_comparison_summary"]["at_2eV_zero_onset"]
    assert at_2["puech_over_baseline"] > 1.0
    assert results["candidate_dataset"]["zero_onset"]["updated_process_count"] == 108
    assert results["candidate_dataset"]["zero_onset"]["updated_pair_count"] == 54
    assert results["candidate_dataset"]["clipped_table"]["updated_process_count"] == 108
    assert results["candidate_dataset"]["admitted"] is False
    impact = results["steady_state_impact"]
    assert impact["baseline"]["residual_relative"] < 1e-15
    assert impact["zero_onset_candidate"]["residual_relative"] < 1e-12
    assert impact["clipped_table_candidate"]["residual_relative"] < 1e-12
    assert impact["zero_onset_candidate"]["ar_ii_fraction"] < impact["baseline"]["ar_ii_fraction"]
    states = {row["state_id"]: row for row in impact["state_rows"]}
    assert states["ArI:4s1"]["zero_over_baseline"] < 0.1
    assert states["ArI:4p1"]["zero_over_baseline"] < 0.5
    assert impact["max_abs_clipped_vs_zero_line_relative_difference"] > 0.01
    assert results["mixing_duplicate_sensitivity_summary"] is not None
    assert (
        results["mixing_duplicate_sensitivity_summary"]["max_relative_difference"] < 1e-4
    )
    assert results["mixing_duplicate_sensitivity_summary"]["affected_pairs"] == [["1s3", "1s2"]]
    assert (output / "p1_ar_i_lxcat_audit.json").is_file()
    assert (output / "ar_i_coverage.csv").is_file()
    coverage_lines = (output / "ar_i_coverage.csv").read_text(encoding="utf-8").splitlines()
    assert len(coverage_lines) == 61
