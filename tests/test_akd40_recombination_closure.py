"""AKD-40 recombination closure tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.local_processed_data
def test_akd40_recombination_closure_summary() -> None:
    path = ROOT / "docs/AKD_40_RECOMBINATION_CLOSURE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("AKD-40 summary not present locally")
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    milne = next(row for row in payload["nifs_milne_rr"]["rows_data"] if row["te_eV"] == 2.0)
    assert 1.0e-20 < milne["milne_rr_factor1_m3_s"] < 1.0e-19
    assert milne["ratio_milne_factor1_to_ADF11"] < 1.0
    calibrated = payload["te_dependent_adf11_calibrated"]
    assert calibrated["max_relative_mismatch_ArII_to_ArI"] < 1.0e-9
    assert calibrated["max_relative_mismatch_ArIII_to_ArII"] < 1.0e-9
    assert calibrated["max_key_line_relative_change_vs_baseline"] > 0.5
    rows = {row["te_eV"]: row for row in calibrated["rows"]}
    assert rows[2.0]["final_RR_DR_scale_ArII_to_ArI"] < 0.05
    assert rows[3.0]["final_RR_DR_scale_ArII_to_ArI"] > rows[2.0]["final_RR_DR_scale_ArII_to_ArI"]
    figure = payload["figures"][0]
    for suffix, relative_path in figure["files"].items():
        file_path = ROOT / relative_path
        assert file_path.is_file()
        assert hashlib.sha256(file_path.read_bytes()).hexdigest() == figure["sha256"][suffix]
