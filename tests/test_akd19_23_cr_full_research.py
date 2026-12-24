"""AKD-19..23 Ar CR-Full v1.0 research prototype tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_akd19_23_cr_full_summary() -> None:
    path = ROOT / "docs/AKD_19_23_CR_FULL_SUMMARY.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    assert payload["state_count"] == 53
    assert payload["state_counts_by_species"] == {"ArI": 15, "ArII": 33, "ArIII": 5}
    assert payload["process_count"] == 1358
    assert payload["grade_counts"] == {"B": 1226, "C": 132}
    assert payload["acceptance"]["steady_model_runs"] is True
    assert payload["acceptance"]["transient_model_runs"] is True
    assert payload["acceptance"]["particle_conservation"] is True
    assert payload["acceptance"]["complete_emission_line_list_generated"] is True
    assert payload["acceptance"]["independent_scientific_review"] == "pending"
    assert all(
        row["particle_conservation_relative_error"] < 1e-9
        for row in payload["steady_state_validation"]
    )
    assert payload["transient_validation"][-1]["relative_difference_to_steady"] < 1e-4
    summary_path = ROOT / payload["outputs"]["summary.json"]["path"]
    if summary_path.is_file():
        assert (
            hashlib.sha256(summary_path.read_bytes()).hexdigest()
            == payload["outputs"]["summary.json"]["sha256"]
        )
