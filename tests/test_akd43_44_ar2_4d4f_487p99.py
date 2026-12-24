"""AKD-43/44 Ar II 4D/4F FAC scenario and 4p 2D*5/2 adjudication tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.local_processed_data
def test_akd43_4d4f_scenario_and_487p99_adjudication() -> None:
    path = ROOT / "docs/AKD_43_AR2_4D4F_487P99_SUMMARY.json"
    if not path.is_file():
        pytest.skip("AKD-43 summary not present locally")
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    fac = payload["fac_4d4f_scenario"]
    assert len(fac["mapped_4d4f_states"]) == 8
    assert fac["max_ArIII_fraction_relative_change_vs_baseline"] > 0.5
    rows = { (r["scenario"], r["te_eV"]): r for r in fac["rows"] }
    fac_ar3 = rows[("FAC_4D4F_scenario", 2.0)]["fraction_ArIII"]
    base_ar3 = rows[("baseline", 2.0)]["fraction_ArIII"]
    assert fac_ar3 < base_ar3
    adj = payload["ar2_487p99_adjudication"]
    assert adj["adf_candidate_count"] == 2
    assert adj["nist_candidate_count"] == 1
    assert "manual" in adj["decision"].lower()
    figure = payload["figures"][0]
    for suffix, relative_path in figure["files"].items():
        file_path = ROOT / relative_path
        assert file_path.is_file()
        assert hashlib.sha256(file_path.read_bytes()).hexdigest() == figure["sha256"][suffix]


@pytest.mark.local_processed_data
def test_akd44_54state_candidate_scenario() -> None:
    path = ROOT / "docs/AKD_44_AR2_4P2D5P_SUMMARY.json"
    if not path.is_file():
        pytest.skip("AKD-44 summary not present locally")
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    assert payload["state_id"] == "ArII:T34"
    assert payload["adf_level_index"] == 35
    assert len(payload["new_radiative_processes"]) == 9
    assert payload["new_collisional_process_count"] > 50
    at2 = payload["at_2eV"]
    assert 0.0 < at2["fraction_ArII_T34"] < 1.0e-6
    assert at2["line_488p12_W_m2_sr"] > 1.0e-4
    assert 0.3 < at2["line_ratio_488p12_over_480p74"] < 0.5
    evidence = {row["adf_index"]: row for row in payload["adjudication_evidence"]}
    assert evidence[35]["decision"] == "selected_candidate"
    assert evidence[49]["decision"].startswith("rejected")
    figure = payload["figures"][0]
    for suffix, relative_path in figure["files"].items():
        file_path = ROOT / relative_path
        assert file_path.is_file()
        assert hashlib.sha256(file_path.read_bytes()).hexdigest() == figure["sha256"][suffix]
