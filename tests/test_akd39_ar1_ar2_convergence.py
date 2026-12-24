"""AKD-39 Ar I / Ar II focused convergence summary tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.local_processed_data
def test_akd39_ar1_ar2_convergence_summary() -> None:
    path = ROOT / "docs/AKD_39_AR1_AR2_CONVERGENCE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("AKD-39 summary not present locally")
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    assert "Ar I" in payload["scope"] and "Ar II" in payload["scope"]
    budget = payload["recombination_budget_and_scenarios"]["budget"]
    assert budget["ratio_explicit_to_ADF11_ArII_to_ArI"] > 40.0
    assert 0.0 < budget["scaling_factor_RR_DR_ArII_to_ArI_to_match_ACD_stage1_minus_TBR"] < 0.05
    recomb = payload["recombination_budget_and_scenarios"]
    assert recomb["max_scenario_ArIII_fraction_change"] > 100.0
    fac = payload["ar1_metastable_FAC_calibrated_ionization"]
    assert fac["rate_ratio_summary"]["ArI:T02"]["ratio_at_2eV"] > 50.0
    assert 0.0 < fac["max_ArII_fraction_change"] < 0.02
    layers = payload["ar1_ar2_layered_convergence"]["rows"]
    assert len(layers) == 10
    layer7 = next(row for row in layers if row["layer"].startswith("ArII_config_layer_7"))
    assert layer7["key_lines_present"] == 6
    assert layer7["max_relative_change_all_required_lines"] < 0.01
    figure = payload["figures"][0]
    for suffix, relative_path in figure["files"].items():
        file_path = ROOT / relative_path
        assert file_path.is_file()
        assert hashlib.sha256(file_path.read_bytes()).hexdigest() == figure["sha256"][suffix]
