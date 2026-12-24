"""AKD-42 Ar II FAC 4D/4F cross-check, classic lines, scenario robustness tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.local_processed_data
def test_akd42_crosschecks_summary() -> None:
    path = ROOT / "docs/AKD_42_AR1_AR2_CROSSCHECKS_SUMMARY.json"
    if not path.is_file():
        pytest.skip("AKD-42 summary not present locally")
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    fac = payload["fac_ar2_4d4f_crosscheck"]
    assert fac["mapped_states"] == 8
    assert 0.5 < fac["median_ratio_at_2eV"] < 0.7
    lines = payload["ar2_classic_line_mapping"]
    assert lines["480p60_air_match"]["target_state_complete"] is True
    assert lines["480p60_air_match"]["selected_target_transition_match"] == "ArII:T24->ArII:T08"
    assert lines["487p99_air_match"]["target_state_complete"] is False
    assert lines["487p99_air_match"]["upper_target_match"] == []
    robustness = {row["quantity"]: row for row in payload["scenario_robustness"]["robustness_rows"]}
    assert robustness["ArII_ratio_480p74_over_434p93"]["max_over_min"] < 1.001
    assert robustness["ArI_ratio_811p75_over_750p59"]["max_over_min"] > 1.1
    assert robustness["fraction_ArII"]["max_over_min"] > 1.2
