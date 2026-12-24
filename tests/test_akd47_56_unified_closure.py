# ruff: noqa: E501
"""AKD-47..56 unified closure and unified model API tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.local_processed_data
def test_akd47_56_closure_summary() -> None:
    path = ROOT / "docs/AKD_47_56_UNIFIED_CLOSURE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("AKD-47..56 summary not present locally")
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    assert payload["akd47_process_coverage"]["group_count"] >= 17
    assert len(payload["akd48_dual_route"]["rows"]) == 15
    assert payload["akd52_working_domain"]["domain_by_scenario"]["baseline_explicit"]["max_te_ArIII_below_10pct_eV"] == 2.0
    assert payload["akd52_working_domain"]["domain_by_scenario"]["adf11_recomb_calibrated"]["max_te_ArIII_below_10pct_eV"] == 1.75
    unc = payload["akd53_corrected_uncertainty"]
    assert unc["paired_same_random_numbers"] is True
    assert len(unc["paired_effect"]) >= 5
    rows = {(r["quantity"], r["case"]): r for r in unc["summary_rows"]}
    assert rows[("fraction_ArI", "with_4d4f")]["relative_halfwidth"] < 1.0
    assert rows[("ArII_ratio_480p74_over_434p93", "with_4d4f")]["relative_halfwidth"] < 0.3
    level = payload["akd54_level_convergence"]["level_rows"]
    assert any(r["model"] == "ArI_ground+4s_only_43" and r["within_5pct_budget"] is False for r in level)
    assert any(r["model"] == "ArII_52state_layer7" and r["within_5pct_budget"] is True for r in level)
    validation = {r["check"]: r for r in payload["akd56_validation"]["rows"]}
    assert validation["radiative_A_rate_and_emission_consistency"]["status"] == "PASS"
    assert validation["analytic_boltzmann_high_density"]["status"] == "PASS"
    assert validation["analytic_saha_independent"]["status"] == "PASS"
    assert validation["recombination_dual_route"]["status"] == "OPEN_DISAGREEMENT"
    assert payload["closed_loop_status"]["mathematical_numerical_closure"].startswith("closed")
    assert payload["closed_loop_status"]["data_closure"].startswith("NOT closed")
    for figure in payload["figures"]:
        for suffix, relative_path in figure["files"].items():
            file_path = ROOT / relative_path
            assert file_path.is_file()
            assert hashlib.sha256(file_path.read_bytes()).hexdigest() == figure["sha256"][suffix]


@pytest.mark.local_processed_data
@pytest.mark.local_raw_data
def test_unified_ar_i_ar_ii_model_api() -> None:
    path = ROOT / "docs/AKD_47_56_UNIFIED_CLOSURE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("AKD-47..56 summary not present locally")
    from scripts.ar_i_ii_cr_model import ArIArIICRModel

    model = ArIArIICRModel()
    fixed = model.solve_steady(2.0, ne_m3=1.0e17, total_ar_m3=1.0e18, mode="fixed_ne")
    assert fixed["status"] == "converged"
    assert abs(sum(fixed["fractions"].values()) - 1.0) < 1e-12
    assert abs(fixed["fractions"]["ArI"] - 0.34709) < 1e-3
    assert fixed["relative_residual"] < 1e-12
    qn = model.solve_steady(2.0, total_ar_m3=1.0e18, mode="quasineutral")
    assert qn["status"] == "converged" and qn["quasineutral"] is True
    assert abs(qn["electron_density_m3"] / 1.0e18 - 0.69535) < 0.05
    tr = model.solve_transient(2.0, 1.0e17, (1.0,), total_ar_m3=1.0e18, steps_per_interval=20)
    row = tr["rows"][0]
    assert row["mass_relative_error_post_projection"] < 1e-12
    assert row["pre_projection_max_relative_error"] >= 0.0
    grid = np.arange(300.0, 900.0001, 0.05)
    spec = model.spectrum_on_grid(fixed, grid, instrument_fwhm_nm=0.1)
    rel = abs(spec["integrated_energy_radiance_W_m2_sr"] - spec["analytic_line_sum_W_m2_sr"]) / spec["analytic_line_sum_W_m2_sr"]
    assert rel < 1e-4
    lines = model.line_products(fixed)
    assert len(lines) > 100 and all(row["energy_radiance_W_m2_sr"] >= 0 and row["photon_radiance_photons_m2_sr_s"] >= 0 for row in lines)
    fac = model.solve_steady(2.0, ne_m3=1.0e17, total_ar_m3=1.0e18, mode="fixed_ne", ionization_scenario="fac_4d4f_candidate")
    assert fac["status"] == "converged" and fac["fractions"]["ArIII"] < fixed["fractions"]["ArIII"]
