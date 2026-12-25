# ruff: noqa: E501
"""CR v1.3 M1 controlled physics checks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_crv13_m1_controls_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_M1_CONTROLS_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M1 controls summary not generated yet")
    s = _load("docs/CRV13_M1_CONTROLS_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["research_only"] is True and s["production_admission"] is False
    counts = s["model_counts"]
    assert counts["C10_base_cutoff"]["levels"] == 300
    assert counts["S15_explicit_same_cutoff"]["levels"] == 430
    assert counts["E20_explicit_same_cutoff"]["levels"] == 560
    assert counts["R15_reduced_same_source"]["levels"] == 303
    assert counts["R20_reduced_same_source"]["levels"] == 306
    assert s["decision"]["baseline_converged_count"] == 6
    assert s["decision"]["better_than_v1_2_baseline"] is False
    assert s["decision"]["decision"] == "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE"
    assert set(s["domain_sequences"]) == {"explicit_same_source_C10_S15_E20", "reduced_same_source_C10_R15_R20"}
    for rows in s["quasineutral_density_feedback_separation"].values():
        for name in ("E20_explicit_same_cutoff", "R20_reduced_same_source"):
            r = rows[name]
            assert "atomic_dynamics_at_fixed_baseline_ne" in r
            assert "electron_density_feedback" in r
            assert "total_change_vs_baseline_quasineutral" in r
            assert r["baseline_quasineutral_ne_m3"] > 0 and r["model_quasineutral_ne_m3"] > 0
    # Default registry must remain CR v1.2; M1 does not register a v1.3 default.
    registry = _load("configs/models/cr_model_registry_v1.0.0.json")
    assert [m["model_id"] for m in registry["models"] if m["role"] == "current_research_candidate"] == ["crv12_306state"]


def test_crv13_m1_report_if_present() -> None:
    path = ROOT / "docs/CRV13_M1_CONTROLS_REPORT.zh.md"
    if not path.is_file():
        pytest.skip("M1 controls report not generated yet")
    text = path.read_text(encoding="utf-8")
    for phrase in ("同源同截断", "准中性电子密度反馈", "开放边界", "不构成实验验证"):
        assert phrase in text
    assert "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE" in text
