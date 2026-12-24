"""AKD-19..23 Ar CR-Full v1.0 research prototype tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_akd19_23_cr_full_summary() -> None:
    path = ROOT / "docs/AKD_19_23_CR_FULL_SUMMARY.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    assert payload["state_count"] == 53
    assert payload["state_counts_by_species"] == {"ArI": 15, "ArII": 33, "ArIII": 5}
    assert payload["process_count"] == 1490
    assert payload["grade_counts"] == {"B": 230, "C": 1260}
    assert payload["acceptance"]["steady_model_runs"] is True
    assert payload["acceptance"]["transient_model_runs"] is True
    assert payload["acceptance"]["particle_conservation"] is True
    assert payload["acceptance"]["radiative_line_list_generated_for_pairs_with_A"] is True
    review = payload["acceptance"]["independent_scientific_review"]
    assert review.startswith("pending_independent_review")
    assert payload["line_count"] == 122
    meta = payload["construction_metadata"]
    policy = meta["temperature_policy"]
    assert policy["model_grid_eV"] == [1.0, 4.5, 15]
    assert "extrapolation forbidden" in policy["adf07"]
    assert "extrapolation forbidden" in policy["adf04"]
    audit = meta["ionization_reference_audit"]
    assert audit["puech_ionization_process_count"] == 1
    assert audit["puech_integration_max_uncovered_probability"] is not None
    assert audit["puech_integration_max_uncovered_probability"] < 1e-6
    assert audit["puech_ionization_vs_dere07_ratio_median"] is not None
    assert 0.5 < audit["puech_ionization_vs_dere07_ratio_median"] < 1.0
    assert audit["fac_convergence_reference"]["available"] is True
    assert all(row["initial_charge"] == 1 for row in audit["adf07_szd97_reactions"])
    assert meta["ar3_unresolved_final_branch_mode"] == "statistical_3p"
    assert abs(sum(meta["ar3_unresolved_final_branch_fractions"].values()) - 1.0) < 1e-12
    assert len(payload["ionization_branch_sensitivity"]) == 4
    branch_rows = payload["ionization_branch_sensitivity"]
    branch_modes = {row["ar3_unresolved_final_branch_mode"] for row in branch_rows}
    assert "all_T01" in branch_modes
    recombination = payload["recombination_audit"]
    assert recombination["all_ionization_channels_paired"] is True
    assert recombination["adf11_effective_coefficients_used"] is False
    assert recombination["arnold_literature_fit_used"] is False
    qn_rows = payload["quasineutral_scan"]
    assert len(qn_rows) == 60
    assert sum(row["status"] == "converged" for row in qn_rows) >= 59
    conservation_diag = payload["transient_conservation_diagnostics"]
    assert conservation_diag["unprojected_segmented_200step_mass_relative_error"] > 0.0
    assert payload["radiative_topology_audit"]["branching_ratio_max_abs_sum_error"] < 1e-12
    assert payload["missing_A_error_budget"]["missing_A_pair_count"] == 40
    assert payload["conflict_scenario"]["scenario_process_count"] == 80
    assert payload["unified_atomic_kinetic_dataset"]["level_count"] == 53
    assert payload["unified_atomic_kinetic_dataset"]["transition_count"] == 122
    assert payload["unified_atomic_kinetic_dataset"]["kinetic_process_count"] == 1368
    spectrum_validation = payload["synthetic_forward_spectrum"]["validation"]
    assert (
        spectrum_validation["atomic_cr_spectrum_max_relative_line_radiance_difference_vs_line_list"]
        < 1e-12
    )
    assert spectrum_validation["instrument_energy_area_conservation_relative_error"] < 1e-12
    assert payload["provenance"]["input_sha256"]["target_states_csv"]["sha256"]
    review_status = payload["acceptance"]["independent_scientific_review"]
    assert review_status.startswith("pending_independent_review")
    assert "akd30_run_manifest.json" in payload["outputs"]
    closure_groups = {row["process_group"]: row for row in payload["closure_matrix"]}
    assert closure_groups["omitted_nist_radiative_no_A"]["process_count"] == 40
    assert closure_groups["omitted_adf04_energy_order_conflict"]["process_count"] == 40
    assert all(
        not row["production_admission"] for row in payload["closure_matrix"]
    )
    assert all(
        row["particle_conservation_relative_error"] < 1e-9
        for row in payload["steady_state_validation"]
    )
    assert all(row["rate_matrix_rank"] == 52 for row in payload["steady_state_validation"])
    assert all(
        row["particle_conservation_relative_error"] < 1e-9
        for row in payload["transient_validation"]
    )
    assert payload["transient_validation"][-1]["relative_difference_to_steady"] < 1e-4
    adf_formula = payload["construction_metadata"]["adf04_ar_ii"]["conversion_formula"]
    assert "exp(-gap_adf/Te)" in adf_formula
    assert payload["construction_metadata"]["adf04_ar_ii"]["energy_order_conflict_count"] == 40
    assert len(payload["construction_metadata"]["nist_radiative"]["pairs_omitted_no_A"]) == 40
    top8 = payload["baseline_top8_by_radiance"]
    assert len(top8) == 8
    radiances = [row["line_radiance_W_m2_sr"] for row in top8]
    assert radiances == sorted(radiances, reverse=True)
    summary_path = ROOT / payload["outputs"]["summary.json"]["path"]
    if summary_path.is_file():
        assert (
            hashlib.sha256(summary_path.read_bytes()).hexdigest()
            == payload["outputs"]["summary.json"]["sha256"]
        )
        for output in payload["outputs"].values():
            local_path = ROOT / output["path"]
            assert hashlib.sha256(local_path.read_bytes()).hexdigest() == output["sha256"]
