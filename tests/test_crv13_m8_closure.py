# ruff: noqa: E501
"""CR v1.3 M8 closure summaries and report invariants (skip when local artifacts are absent)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def test_m8_ar2_ionization_if_present() -> None:
    path = ROOT / "docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M8 Ar II ionization summary not generated yet")
    s = _load("docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert len(s["closed_states"]) == 21 and len(s["remaining_gap_states"]) == 14
    assert len(set(s["closed_states"])) == 21
    assert len(s["mapping"]["rows"]) == 21
    assert s["inputs"]["t03_probe_rejected"]["used_in_model"] is False
    ratio = s["rate_ratio_dense_fac_over_baseline_Te2"]
    assert ratio["count"] == 21 and ratio["median"] > 1.0 and ratio["min"] > 1.0
    assert s["process_rebuild"]["replaced_ionization_processes"] == 63
    assert s["process_rebuild"]["replaced_tbr_processes"] == 63
    assert s["process_rebuild"]["missing_inverse_tbr_branches"] == []
    assert s["process_rebuild"]["baseline_tbr_roundtrip_max_relative_error"] < 1e-8
    assert s["process_rebuild"]["new_tbr_scaling_max_error"] < 1e-8
    assert s["process_rebuild"]["branch_frac_max_error"] < 1e-12
    assert s["model"]["level_count"] == 560 and s["model"]["process_count"] == 259967
    impact = s["key_condition_impact_vs_M7E20"]
    assert set(impact) == {"fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"}
    assert all(v["all_criteria_met"] is True for v in impact.values())
    assert max(abs(v["charge_fraction_max_abs_change_pp"]) for v in impact.values()) < 0.01
    assert "ArII:T03" in s["remaining_gap_states"]
    assert s["extra_1D_1S_final_shares_Te2"]["ArII:T33"] > 0.99
    assert s["extra_1D_1S_final_shares_Te2"]["ArII:T21"] > 0.6


def test_m8_rr_tail_if_present() -> None:
    path = ROOT / "docs/CRV13_M8_RR_TAIL_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M8 RR tail summary not generated yet")
    s = _load("docs/CRV13_M8_RR_TAIL_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["positive_shells"] == [21, 22, 23, 24, 25, 26]
    assert s["missing_shells_n27_30"] == [27, 28, 29, 30]
    assert len(s["tail_n21_26"]["per_config_at_2eV_m3_s"]) == 18
    assert all(v > 0 for v in s["tail_n21_26"]["per_config_at_2eV_m3_s"].values())
    assert s["tail_n21_26"]["total_rr_rate_at_2eV_m3_s"] > 0
    assert 0.0 < s["tail_over_tier15_2eV"] < 0.05
    assert s["upper_degeneracy_sum_normalization"] == 6
    assert "n19" in s["akd97_n19_n20_shell_reference_2eV"]
    assert s["shell_power_law_fit_n21_26"]["n_points"] == 6


def test_m8_dr_terminal_if_present() -> None:
    path = ROOT / "docs/CRV13_M8_DR_TERMINAL_CONSTRAINTS_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M8 DR terminal constraint summary not generated yet")
    s = _load("docs/CRV13_M8_DR_TERMINAL_CONSTRAINTS_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert set(s["scenarios"]) == {"A_ground_baseline", "B_low_4s_stat", "C_low_4p_stat"}
    for name in ("B_low_4s_stat", "C_low_4p_stat"):
        meta = s["scenarios"][name]["meta"]
        assert meta["conservation_max_relative_error"]
        assert max(meta["conservation_max_relative_error"].values()) <= 1e-12
    assert s["adf09_local_state_resolved_data_present"] is False
    for name in ("B_low_4s_stat", "C_low_4p_stat"):
        assert set(s["key_condition_impact_vs_ground_baseline"][name]) == {"fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"}
        assert all(v["all_criteria_met"] is True for v in s["key_condition_impact_vs_ground_baseline"][name].values())


def test_m8_assets_and_report_if_present() -> None:
    manifest_path = ROOT / "docs/CRV13_M8_ASSET_MANIFEST.json"
    if not manifest_path.is_file():
        pytest.skip("M8 asset manifest not generated yet")
    m = _load("docs/CRV13_M8_ASSET_MANIFEST.json")
    assert m["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(m["checks"].values())
    assert m["asset_count"] == len(m["assets"])
    assert all(item["restore_verified"] for item in m["assets"])
    for path in sorted((ROOT / "docs").glob("CRV13_M8*_SUMMARY.json")):
        assert path.stat().st_size < 1_000_000, path.name
    report = ROOT / "docs/CRV13_M8_REPORT.zh.md"
    assert report.is_file()
    text = report.read_text(encoding="utf-8")
    assert f"{m['total_bytes']:,}" in text
    for phrase in ("M8-01", "M8-02", "M8-03", "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE", "不构成实验验证", "21/35", "n=21..26", "adf09_local_state_resolved_data_present=false", "T03"):
        assert phrase in text
    for marker in ("{ion[", "{rr[", "{dr[", "{assets[", ":+.1f"):
        assert marker not in text


def test_default_registry_unchanged_by_m8() -> None:
    registry = _load("configs/models/cr_model_registry_v1.0.0.json")
    defaults = [m["model_id"] for m in registry["models"] if m["role"] == "current_research_candidate"]
    assert defaults == ["crv12_306state"]


@pytest.mark.local_processed_data
def test_m8_ionization_dataset_local_model_if_present() -> None:
    """Local model/asset verification separated from portable summary assertions (CI deselected by marker)."""
    path = ROOT / "docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json"
    if not path.is_file():
        pytest.fail("M8 ionization summary missing for local model acceptance")
    s = _load("docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json")
    dataset = ROOT / s["model"]["dataset_path"]
    if not dataset.is_file():
        pytest.fail(f"M8 local ionization dataset missing: {s['model']['dataset_path']}")
    import hashlib
    digest = hashlib.sha256(dataset.read_bytes()).hexdigest()
    assert digest == s["model"]["dataset_sha256"]
    manifest_path = ROOT / "docs/CRV13_M8_ASSET_MANIFEST.json"
    if not manifest_path.is_file():
        pytest.fail("M8 asset manifest missing for local acceptance")
    m = _load("docs/CRV13_M8_ASSET_MANIFEST.json")
    assert all(item["restore_verified"] for item in m["assets"])
    for item in m["assets"]:
        target = ROOT / item["path"]
        if not target.is_file():
            pytest.fail(f"M8 asset missing: {item['path']}")
        assert hashlib.sha256(target.read_bytes()).hexdigest() == item["sha256"]
