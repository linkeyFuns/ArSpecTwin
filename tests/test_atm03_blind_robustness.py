"""Lightweight checks for the ATM-03 blind robustness study helpers."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from scripts.run_atm03_blind_robustness import (
    NE_BOUNDS,
    NOISE_CASE_ID,
    NOISE_SEEDS,
    PARAMETER_STARTS,
    RESULT_COLUMNS,
    TE_BOUNDS,
    _append_result_row,
    _cell_text,
    _parameter_specs,
    _recovery_metrics,
)


def test_blind_study_design_covers_perturbation_and_noise_settings() -> None:
    assert TE_BOUNDS == (1.0, 4.5)
    assert NE_BOUNDS == (1.0e15, 1.0e22)
    assert len(PARAMETER_STARTS) == 4
    assert PARAMETER_STARTS[0] == ("start-center", 2.0, 1.0e18)
    assert PARAMETER_STARTS[0][1:] != PARAMETER_STARTS[1][1:]
    assert NOISE_CASE_ID.endswith("0020")
    assert NOISE_SEEDS == (101, 102)


def test_blind_parameter_specs_respect_bounds_and_log_transform() -> None:
    te_spec, ne_spec = _parameter_specs(2.0, 1.0e18)
    assert te_spec.name == "electron_temperature_eV"
    assert ne_spec.name == "electron_density_m3"
    assert te_spec.transform == "log" and ne_spec.transform == "log"
    assert te_spec.lower == pytest.approx(1.0)
    assert te_spec.upper == pytest.approx(4.5)
    assert ne_spec.lower == pytest.approx(1.0e15)
    assert ne_spec.upper == pytest.approx(1.0e22)
    clipped_te, clipped_ne = _parameter_specs(0.01, 1.0e30)
    assert clipped_te.value == pytest.approx(1.0 * 1.001)
    assert clipped_ne.value == pytest.approx(1.0e22 * 0.999)


def test_blind_recovery_metrics_distinguish_missing_and_bias() -> None:
    truth = {"electron_temperature_eV": 2.0, "electron_density_m3": 1.0e18}
    missing = _recovery_metrics(truth, None)
    assert missing["estimated_temperature_eV"] is None
    assert missing["recovery_within_5pct"] is None
    recovered = _recovery_metrics(
        truth,
        {"electron_temperature_eV": 2.04, "electron_density_m3": 1.04e18},
    )
    assert recovered["temperature_relative_error"] == pytest.approx(0.02)
    assert recovered["density_relative_error"] == pytest.approx(0.04)
    assert recovered["recovery_within_5pct"] is True
    biased = _recovery_metrics(
        truth,
        {"electron_temperature_eV": 1.5, "electron_density_m3": 1.2e18},
    )
    assert biased["recovery_within_5pct"] is False


def test_blind_result_rows_use_fixed_columns_and_finite_formatting(tmp_path: Path) -> None:
    row = {column: None for column in RESULT_COLUMNS}
    row.update({
        "case_id": "blind-core-test",
        "study_group": "blind_core_same_model",
        "status": "converged",
        "local_full_rank": True,
        "temperature_relative_error": 1.0e-8,
        "engine_accepted": False,
    })
    path = tmp_path / "results.csv"
    _append_result_row(path, row)
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == list(RESULT_COLUMNS)
        parsed = list(reader)
    assert len(parsed) == 1
    assert parsed[0]["case_id"] == "blind-core-test"
    assert parsed[0]["local_full_rank"] == "true"
    assert parsed[0]["engine_accepted"] == "false"
    assert float(parsed[0]["temperature_relative_error"]) == pytest.approx(1.0e-8)
    assert _cell_text(None) == ""
    assert _cell_text(True) == "true"
    assert _cell_text(1) == "1"
