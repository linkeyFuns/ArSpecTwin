"""AKD-18 FAC autonomous convergence summary tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_akd18_fac_autonomous_summary() -> None:
    path = ROOT / "docs/AKD_18_FAC_AUTONOMOUS_SUMMARY.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    assert payload["evidence_level"].startswith("E2")
    assert set(payload["species"]) == {"ar1", "ar2", "ar3"}
    expected_levels = {
        "ar1": {"small": 29, "large": 55},
        "ar2": {"small": 64, "large": 121},
        "ar3": {"small": 86, "large": 162},
    }
    for species, expected in expected_levels.items():
        data = payload["species"][species]
        assert data["level_counts"] == expected
        assert data["excitation_rate_convergence"]["all_values_finite_nonnegative"] is True
        assert data["ionization_rate_convergence"]["all_values_finite_nonnegative"] is True
    summary_path = ROOT / payload["summary_path"]
    if summary_path.is_file():
        assert hashlib.sha256(summary_path.read_bytes()).hexdigest() == payload["summary_sha256"]
