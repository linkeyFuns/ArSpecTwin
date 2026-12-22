"""Lightweight checks for the ATM-03 inversion study helpers and design."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.run_atm03_inversion_study import (
    EEDF_MISMATCH_CASE,
    RATE_MISMATCH_CASE,
    SAME_MODEL_CASES,
    _error_metrics,
    _parameter_pair,
    write_json,
    write_table,
)


def test_inversion_study_design_has_distinct_same_and_cross_cases() -> None:
    assert len(SAME_MODEL_CASES) == 4
    assert len({item[0] for item in SAME_MODEL_CASES}) == 4
    assert RATE_MISMATCH_CASE[0] != EEDF_MISMATCH_CASE[0]
    assert RATE_MISMATCH_CASE[0] not in {item[0] for item in SAME_MODEL_CASES}
    assert EEDF_MISMATCH_CASE[0] not in {item[0] for item in SAME_MODEL_CASES}


def test_inversion_parameter_initial_is_inside_bounds() -> None:
    te_spec, ne_spec = _parameter_pair(
        2.0, 1.0e17, te_initial=2.0, ne_initial=9.0e16,
    )
    assert te_spec.name == "electron_temperature_eV"
    assert ne_spec.name == "electron_density_m3"
    assert te_spec.transform == "log" and ne_spec.transform == "log"
    assert te_spec.lower == pytest.approx(1.5)
    assert te_spec.upper == pytest.approx(4.0)
    assert te_spec.value == pytest.approx(2.0)
    assert ne_spec.lower == pytest.approx(5.0e16)
    assert ne_spec.upper == pytest.approx(1.0e18)
    assert ne_spec.value == pytest.approx(9.0e16)
    clipped_te, clipped_ne = _parameter_pair(
        2.0, 1.0e17, te_initial=0.1, ne_initial=1.0e19,
    )
    assert clipped_te.value == pytest.approx(1.5 * 1.001)
    assert clipped_ne.value == pytest.approx(1.0e18 * 0.999)


def test_inversion_error_metrics_handles_missing_estimate() -> None:
    missing = _error_metrics(
        {"electron_temperature_eV": 2.0, "electron_density_m3": 1.0e17}, None,
    )
    assert missing["estimated_temperature_eV"] is None
    assert missing["temperature_relative_error"] is None
    present = _error_metrics(
        {"electron_temperature_eV": 2.0, "electron_density_m3": 1.0e17},
        {"electron_temperature_eV": 2.1, "electron_density_m3": 0.9e17},
    )
    assert present["temperature_relative_error"] == pytest.approx(0.05)
    assert present["density_relative_error"] == pytest.approx(0.1)


def test_inversion_writers_emit_finite_serializable_outputs(tmp_path: Path) -> None:
    table = tmp_path / "rows.csv"
    write_table(table, [
        {"case_id": "case-a", "value": 1.25e-7, "ok": True, "note": None},
    ])
    lines = table.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "case_id,value,ok,note"
    _, value_text, ok_text, note_text = lines[1].split(",")
    assert float(value_text) == pytest.approx(1.25e-7)
    assert ok_text == "true"
    assert note_text == ""
    payload = tmp_path / "summary.json"
    write_json(payload, {"run_id": "0123456789ab", "elapsed_s": 1.5})
    assert json.loads(payload.read_text(encoding="utf-8"))["run_id"] == "0123456789ab"
