# ruff: noqa: E501
"""CR v1.3 targeted high-n s/p/d closure tests (skip gracefully when local FAC assembly artifacts are absent)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_crv13_assembly_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_SPD_ASSEMBLY_SUMMARY.json"
    if not path.is_file():
        pytest.skip("CR v1.3 assembly summary not generated yet")
    s = _load("docs/CRV13_SPD_ASSEMBLY_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["research_only"] is True and s["production_admission"] is False
    assert s["base_dataset_sha256"] == "9666e6d2de63515e00a23f889b7272249f52afe8916d794775ea1bf2885e72dd"
    m15 = s["models"]["E15_explicit_n11_15"]
    m20 = s["models"]["E20_explicit_n11_20"]
    assert m15["level_count"] == 433 and m20["level_count"] == 560
    assert s["models"]["E20_explicit_n11_20"]["metadata"]["new_states"] == 260
    assert "20d" in s["mapping_reliability"] or "20d" in str(s["models"]["E20_explicit_n11_20"].get("metadata", {}))
    assert s["models"]["R15_reduced_n11_15"]["level_count"] == 306
    assert s["models"]["R20_reduced_n11_20"]["level_count"] == 306
    for name in ("F_RR", "F_radiative_cascade", "F_ion_TBR", "F_collisional"):
        assert s["models"][name]["level_count"] == 306
    assert s["fac_inputs"]["fac_version"] == "1.1.5"
    # Hash identity of all FAC inputs and each CE source when local files are present.
    fac_dir = ROOT / s["fac_inputs"]["fac_dir"]
    for key, fname in (("fast_lev_sha256", "spd.lev"), ("fast_tr_sha256", "spd.tr.txt"), ("fast_cir_sha256", "spd.cir"), ("rr_lev_sha256", "crv13_spd_rr.lev"), ("rr_rr_sha256", "crv13_spd_rr.rr")):
        f = fac_dir / fname
        if f.is_file():
            assert hashlib.sha256(f.read_bytes()).hexdigest() == s["fac_inputs"][key]
    ce_sources = s["fac_inputs"].get("ce_sources", [])
    assert ce_sources
    combined = hashlib.sha256("".join(item["cer_sha256"] for item in ce_sources).encode("utf-8")).hexdigest()
    assert combined == s["fac_inputs"]["ce_combined_sha256"]
    for item in ce_sources:
        for hash_key, path_key in (("lev_sha256", "lev"), ("cer_sha256", "cer")):
            f = ROOT / item[path_key]
            if f.is_file():
                assert hashlib.sha256(f.read_bytes()).hexdigest() == item[hash_key]


def test_crv13_convergence_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_CONVERGENCE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("CR v1.3 convergence summary not generated yet")
    s = _load("docs/CRV13_CONVERGENCE_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["research_only"] is True and s["production_admission"] is False
    assert s["base_dataset_sha256"] == "9666e6d2de63515e00a23f889b7272249f52afe8916d794775ea1bf2885e72dd"
    assert s["checks"]["budget_unchanged"] is True
    assert s["checks"]["baseline_6_of_12_reproduced"] is True
    for name in ("E15_explicit_n11_15", "E20_explicit_n11_20", "R15_reduced_n11_15", "R20_reduced_n11_20", "F_RR", "F_radiative_cascade", "F_ion_TBR", "F_collisional"):
        assert name in s["model_counts"]
    assert s["candidate_decision"]["baseline_domain_converged_count"] == 6
    if not s["candidate_decision"]["better_than_306_baseline"]:
        assert s["candidate_decision"]["decision"] == "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE"
        # Default reference model remains crv12_306state; explicit candidate must not silently replace it.
        registry = _load("configs/models/cr_model_registry_v1.0.0.json")
        default_models = [m["model_id"] for m in registry["models"] if m["role"] == "current_research_candidate"]
        assert default_models == ["crv12_306state"]
    else:
        assert s["candidate_decision"]["decision"] == "REGISTER_CR_V1_3_CANDIDATE_FOR_REVIEW"
    assert "structural_uncertainty_not_confidence_interval" in s
    assert s["structural_uncertainty_not_confidence_interval"]["note"].startswith("Structural sensitivities only")


def test_crv13_report_required_sections_if_present() -> None:
    path = ROOT / "docs/CRV13_REPORT.zh.md"
    if not path.is_file():
        pytest.skip("CR v1.3 report not generated yet")
    text = path.read_text(encoding="utf-8")
    for phrase in ("架构", "未收敛", "已收敛", "下一轮"):
        assert phrase in text
    assert "实验验证" in text
