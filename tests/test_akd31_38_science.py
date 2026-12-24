"""AKD-31..38 science convergence summary and numerical helper tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_gaussian_pixel_matrix_conserves_line_flux() -> None:
    from scripts.run_akd31_38_science_convergence import _gaussian_pixel_matrix

    centers = 400.0 + (np.arange(128) + 0.5) * (500.0 / 128.0)
    line_centers = np.array([434.93, 480.74, 811.75])
    matrix = _gaussian_pixel_matrix(centers, 500.0 / 128.0, line_centers, 0.25)
    assert matrix.shape == (128, 3)
    assert np.all(matrix >= 0.0)
    assert np.allclose(matrix.sum(axis=0), 1.0, rtol=1e-12, atol=1e-12)


@pytest.mark.local_processed_data
def test_akd31_38_tracked_summary_and_consistency() -> None:
    summary_path = ROOT / "docs/AKD_31_38_SCIENCE_SUMMARY.json"
    if not summary_path.is_file():
        pytest.skip("AKD-31..38 summary not present locally")
    payload = json.loads(summary_path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    akd31 = payload["akd31_radiative_integration"]
    assert akd31["conservation_status"] == "PASS"
    assert akd31["corrected_fine_energy_relative_error"] <= 1e-6
    assert akd31["corrected_fine_photon_relative_error"] <= 1e-6
    assert akd31["old_coarse_relative_error_energy"] > 0.5
    assert akd31["max_analytic_vs_old_line_radiance_relative_difference"] < 1e-12
    assert akd31["ideal_instrument_convolved_single_line_relative_error"] <= 1e-6
    checks = {row["check_id"]: row for row in payload["akd32_data_consistency"]["checks"]}
    assert checks["degeneracy_2J_plus_1"]["status"] == "PASS"
    assert checks["detailed_balance_self_consistency"]["status"] == "PASS"
    assert checks["ionization_tbr_pairing"]["status"] == "PASS"
    assert checks["adf04_energy_order_conflicts"]["status"] == "PASS"
    assert checks["nist_missing_A_pairs"]["status"] == "PASS"
    assert payload["akd32_data_consistency"]["detailed_balance_pair_count"] > 500
    assert len(payload["akd33_missing_data_assessment"]["fac_crosscheck_rows"]) >= 5
    assert payload["akd34_level_convergence"]["cr_level_set_converged"] is False
    assert payload["akd34_level_convergence"]["full_model_key_line_max_change"] == 0.0
    ar4 = payload["akd34_level_convergence"]["ar4_boundary_sensitivity"]
    assert ar4["scenario_only"] is True
    assert ar4["converged_row_count"] == 18
    assert 0.0 < ar4["max_ar4_fraction"] < 0.25
    assert len(payload["akd35_benchmark_uncertainty"]["interval_rows"]) > 10
    assert payload["akd36_instrument_forward"]["ideal_reference"]["relative_error"] <= 1e-6
    scan = payload["akd36_instrument_forward"]["scanning_monochromator"]
    assert scan["relative_difference_vs_analytic_sum"] <= 1e-6
    diagnostics = payload["akd37_identifiability_diagnostics"]
    assert diagnostics["grid_points"] == 35
    assert diagnostics["nonlinear_inversion_summary"]["fits"] == 18
    assert len(diagnostics["multitime_window_rows"]) == 35
    assert diagnostics["multitime_window_regime_counts"]
    assert len(payload["figures"]) == 6
    for figure in payload["figures"]:
        for suffix, relative_path in figure["files"].items():
            path = ROOT / relative_path
            assert path.is_file(), relative_path
            expected = figure["sha256"][suffix]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
