"""AKD-41 RR/DR decomposition tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.local_processed_data
def test_akd41_rr_dr_decomposition_summary() -> None:
    path = ROOT / "docs/AKD_41_RR_DR_DECOMPOSITION_SUMMARY.json"
    if not path.is_file():
        pytest.skip("AKD-41 summary not present locally")
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    rows = payload["scenario_rows"]
    assert len(rows) == 10
    two_ev = [row for row in rows if row["te_eV"] == 2.0]
    assert len(two_ev) == 2
    for row in two_ev:
        assert row["total_relative_mismatch_to_ADF11"] < 1.0e-9
        assert row["f_rr"] < 0.05
        assert row["f_dr"] < 0.5
    high = next(row for row in two_ev if row["scenario"] == "NIFS_RR_high")
    low = next(row for row in two_ev if row["scenario"] == "NIFS_RR_low")
    assert abs(high["fraction_ArII"] - low["fraction_ArII"]) / low["fraction_ArII"] < 1e-5
    ion = payload["ar2_ionization_decomposition"]
    assert abs(ion["ground_rate_m3_s"] / ion["ADF11_SCD_stage2_m3_s"] - 0.7585) < 1e-3
    assert ion["group_flux_fractions"]["ArII_ionization_ADF07_C"] > 0.8
    figure = payload["figures"][0]
    for suffix, relative_path in figure["files"].items():
        file_path = ROOT / relative_path
        assert file_path.is_file()
        assert hashlib.sha256(file_path.read_bytes()).hexdigest() == figure["sha256"][suffix]
