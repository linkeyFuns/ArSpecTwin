# ruff: noqa: E501
"""ADH-12 source scenario tests and Data Hub status query smoke test."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from arspectwin.atomic.data_hub import DataWorkbench

ROOT = Path(__file__).resolve().parents[1]


def test_adh12_source_scenarios_summary() -> None:
    path = ROOT / "docs/ADH_12_IONIZATION_SOURCE_SCENARIOS_SUMMARY.json"
    if not path.is_file():
        pytest.skip("ADH-12 summary not generated locally")
    summary = json.loads(path.read_text(encoding="utf-8"))
    assert summary["research_only"] is True
    assert summary["production_admission"] is False
    rows = {row["scenario"]: row for row in summary["scenario_rows"]}
    assert set(rows) == {"baseline", "ar1_aladdin", "ar1_ieej", "ar2_aladdin", "both_aladdin", "ieej_ar1_plus_aladdin_ar2"}
    baseline = rows["baseline"]
    assert abs(baseline["fractions"]["ArI"] - 0.34709093214) < 1e-9
    assert abs(baseline["fractions"]["ArII"] - 0.61111192318) < 1e-9
    assert baseline["max_abs_fraction_change_vs_baseline"] == 0.0
    assert rows["ar1_aladdin"]["max_abs_fraction_change_vs_baseline"] > 0.1
    assert rows["ar1_ieej"]["max_abs_fraction_change_vs_baseline"] > 0.05
    assert rows["ar2_aladdin"]["fractions"]["ArIII"] > baseline["fractions"]["ArIII"]
    assert abs(rows["both_aladdin"]["residual"]) < 1e-12
    assert abs(rows["ar1_aladdin"]["ArII_ratio_480p74_over_434p93"] - baseline["ArII_ratio_480p74_over_434p93"]) < 1e-10
    assert "not written into the baseline" in summary["interpretation"].lower()


def test_data_hub_status_query(tmp_path: Path) -> None:
    workbench = DataWorkbench(ROOT)
    status = workbench.status(tmp_path / "missing_catalog.json")
    assert status["research_only"] is True
    assert status["production_admission"] is False
    assert status["external_resources"]["resource_count"] == 9
    assert status["gap_analysis"]["gap_count"] == 5
    assert status["gap_analysis"]["no_parameterized_rates_from_gaps"] is True
    assert "NOT CLOSED" in status["data_closure"]["data_closure"]
    assert status["data_closure"]["independent_review"].startswith("OPEN_PENDING")
    assert status["next_actions"]
