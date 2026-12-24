"""AKD-45/46 convergence closure tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.local_processed_data
def test_akd45_46_convergence_closure_summary() -> None:
    path = ROOT / "docs/AKD_45_46_CONVERGENCE_CLOSURE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("AKD-45/46 summary not present locally")
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    unc = payload["akd45_4d4f_uncertainty"]
    assert unc["draws"] == 80
    assert len(unc["factor_4d4f_bracket_at_2eV"]) == 2
    intervals = {row["quantity"]: row for row in unc["interval_rows"]}
    assert intervals["fraction_ArI"]["relative_halfwidth_p025_p975"] > 0.7
    assert intervals["ArII_ratio_480p74_over_434p93"]["relative_halfwidth_p025_p975"] < 1e-3
    gate = payload["akd46_convergence_gate_matrix"]
    assert len(gate) == 13
    statuses = {row["item"]: row["status"] for row in gate}
    assert any(status == "OPEN_BLOCKER" for status in statuses.values())
    assert any(status == "CLOSED_PASS" for status in statuses.values())
    verdict = payload["round_convergence_verdict"]["physical_population_absolute_intensity"]
    assert "NOT converged" in verdict
