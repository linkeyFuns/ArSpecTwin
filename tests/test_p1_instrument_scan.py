"""P1-02 instrument design grid and reliability calibration tests."""

from __future__ import annotations

import pytest

from scripts.run_p1_instrument_information import (
    DEFAULT_CONFIG,
    _finite_cell,
    _pixel_count_for_design,
    _read_config,
    design_grid_rows,
    reliability_calibration,
    representative_designs,
)


def test_instrument_design_grid_covers_all_factor_levels() -> None:
    config = _read_config(DEFAULT_CONFIG)
    rows = design_grid_rows(config)
    assert len(rows) == 72
    bands = {row["band"] for row in rows}
    fwhms = {row["fwhm_nm"] for row in rows}
    ratios = {row["requested_sampling_ratio"] for row in rows}
    assert bands == {"full_research", "visible", "nir_ar_i"}
    assert fwhms == {0.05, 0.1, 0.2, 0.5, 1.0, 2.0}
    assert ratios == {0.25, 0.5, 1.0, 2.0}
    for row in rows:
        assert row["pixel_count"] >= 2
        assert row["feasible_pixel_budget"] == (
            row["pixel_count"] <= config["instrument_design"]["max_pixel_count"]
        )


def test_representative_designs_are_feasible_and_unique() -> None:
    config = _read_config(DEFAULT_CONFIG)
    rows = representative_designs(config)
    keys = [
        (row["band"], row["fwhm_nm"], row["requested_sampling_ratio"])
        for row in rows
    ]
    assert len(keys) == len(set(keys))
    assert all(row["feasible_pixel_budget"] for row in rows)
    assert any(
        row["fwhm_nm"] == 0.05
        and row["requested_sampling_ratio"] == 0.5
        for row in rows
    )
    assert any(
        row["band"] == "nir_ar_i"
        and row["fwhm_nm"] == 0.5
        and row["requested_sampling_ratio"] == 2.0
        for row in rows
    )


def test_pixel_count_scales_with_sampling_and_fwhm() -> None:
    coarse = _pixel_count_for_design(650.0, 0.5, 0.5)
    fine = _pixel_count_for_design(650.0, 0.5, 2.0)
    assert fine == 4 * coarse
    assert _pixel_count_for_design(250.0, 0.05, 2.0) == 10000


def test_reliability_calibration_keeps_gate_thresholds_and_detects_counterexamples() -> None:
    config = _read_config(DEFAULT_CONFIG)
    calibration = reliability_calibration(config, [], [])
    clustered = calibration["clustered_noisefree_small_residual"]
    assert clustered["verdict"] == "caution_elevated_residuals"
    assert "clustered_residual_signs" in clustered["caution_reasons"]
    mismatch = calibration["clustered_mismatch_amplitude"]
    assert mismatch["2.0"]["verdict"] in (
        "caution_elevated_residuals", "rejected_unreliable_diagnostic",
    )
    assert "rejected_unreliable_diagnostic" in {
        item["verdict"] for item in mismatch.values()
    }
    assert calibration["outlier_injection"]["verdict_counts"].get(
        "rejected_unreliable_diagnostic", 0,
    ) > 0
    assert calibration["local_linear_coverage"]["available"] is False


def test_instrument_finite_cell_rejects_non_finite() -> None:
    assert _finite_cell("x", 1.0) == "1.0"
    assert _finite_cell("x", None) == ""
    with pytest.raises(ValueError):
        _finite_cell("x", float("nan"))
