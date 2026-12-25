# ruff: noqa: E501
"""Targeted closure tests for the CR v1 164-state assembly, convergence and release."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str) -> dict:
    return json.loads((ROOT / "docs" / name).read_text(encoding="utf-8"))


def test_crv1_assembly_164_states_and_single_rr_set() -> None:
    s = _load("CRV1_MODEL_ASSEMBLY_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert s["dataset"]["level_count"] == 164
    assert s["dataset"]["species_counts"]["ArII"] == 45
    assert s["dataset"]["species_counts"]["ArI"] == 114
    assert all(s["checks"].values())
    audit = s["assembly_audit"]
    assert audit["old_rr_removed_count"] == 226
    assert audit["new_rr_process_count"] == 228
    assert audit["rr_mapping_target_counts"] == {"explicit_high": 86, "superlevel": 13, "low": 15}
    for p in ("ArII:T01", "ArII:T02"):
        assert audit["rr_native_parent_channel_sums"][p]["max_relative_difference"] < 1e-12
    assert audit["akd87_new_level_count"] == 12
    assert audit["dense_override_count"] == 48
    assert audit["akd88_whitelist_transition_count"] == 21
    assert audit["akd88_whitelist_process_count"] == 80
    assert audit["physical_duplicate_count"] == 0
    assert audit["missing_provenance_count"] == 0
    assert audit["old_dr_removed_ids"] == ["dr:ArII:T01->ArI:T02", "dr:ArII:T02->ArI:T04"]
    assert audit["arnold_dr_process_count"] == 2
    miss = s["missing_A_target_line_audit"]
    assert miss["open_missing_A_count"] == 19
    assert miss["remaining_after_removed_high_impact_count"] == 16
    assert miss["target_band_priority_remaining_count"] >= 1
    assert len(miss["removed_akd104_fac_repairs"]) == 3
    s99 = _load("AKD_99_AR2_KEY_STATE_FAC_VERIFICATION_SUMMARY.json")
    expected_ids = {r["transition_id"] for r in s99["missing_A_repair"]["repair_rows"]}
    assert {r["transition_id"] for r in miss["rows"]} == expected_ids


def test_crv1_akd99_global_matching_ambiguity_preserved() -> None:
    s = _load("CRV1_MODEL_ASSEMBLY_SUMMARY.json")
    audit = s["akd99_global_matching_audit"]
    assert audit["available"] is True
    assert audit["state_count"] == 12
    assert audit["ambiguous_count"] >= 1
    assert "Do not inject AKD99 FAC" in audit["decision"]
    assert any(row["decision"].startswith("ambiguous_keep_AKD87") for row in audit["rows"])


def test_crv1_convergence_budget_and_tagged_survival() -> None:
    s = _load("CRV1_CONVERGENCE_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert len(s["conditions"]) == 12
    assert len(s["convergence_rows"]) == 12
    assert s["convergence_budget"]["charge_fraction_max_change_pp"] == 2.0
    assert s["convergence_budget"]["visible_NIR_radiance_relative_change"] == 0.10
    assert s["converged_condition_count"] == len(s["converged_conditions"])
    assert s["failed_conditions"]
    for r in s["convergence_rows"]:
        if not r["converged_at_this_condition"]:
            c01, c12 = r["extension_1_l_class_M0_to_M1"], r["extension_2_n_band_M1_to_M2"]
            assert any(not v for v in c01["criteria"].values()) or any(not v for v in c12["criteria"].values())
    ref = s["reference_condition_full"]["M2_full_CRv1"]
    surv = ref["tagged_RR_cascade_survival"]["total"]
    assert 0.0 < surv["survival_probability"] < 1.0
    assert abs(surv["balance_residual"]) < 1e-8
    assert abs(surv["survival_probability"] + surv["ionization_loss_probability"] - 1.0) < 1e-8
    assert s["rr_channel_sum_audit"]["M2_full_CRv1"]["parent_total_2eV_m3_s"]["ArII:T01"] == pytest.approx(5.026346225087157e-19, rel=1e-10, abs=0.0)
    assert s["rr_channel_sum_audit"]["M0_reduced"]["rr_process_count"] < s["rr_channel_sum_audit"]["M1_plus_fg"]["rr_process_count"] < s["rr_channel_sum_audit"]["M2_full_CRv1"]["rr_process_count"]


def test_crv1_release_manifest_domain_and_backup() -> None:
    s = _load("CRV1_MODEL_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE_CRV1"
    assert all(s["checks"].values())
    assert s["research_only"] is True and s["production_admission"] is False
    assert s["recommended_model"]["level_count"] == 164
    assert s["model_hash"]["dataset_sha256"] == s["recommended_model"]["dataset_sha256"]
    assert s["applicability_domain"]["converged_conditions"]
    assert s["applicability_domain"]["restricted_or_failed_conditions"]
    assert s["local_backup_verification"]["all_exist_hash_match_local_only"] is True
    assert s["independent_review_status"] == "PENDING_FIXED_COMMIT_REVIEW"
    assert "scripts.crv1_run" in s["runnable_entry"]["command"]
    ref = s["reference_metrics"]["tagged_RR_cascade_survival"]["total"]
    assert 0.0 < ref["survival_probability"] < 1.0
    dataset_path = ROOT / s["recommended_model"]["dataset_path"]
    if dataset_path.is_file():
        assert hashlib.sha256(dataset_path.read_bytes()).hexdigest() == s["model_hash"]["dataset_sha256"]


def test_crv1_runnable_entry_reproduces_reference_if_dataset_present() -> None:
    s = _load("CRV1_MODEL_SUMMARY.json")
    dataset_path = ROOT / s["recommended_model"]["dataset_path"]
    if not dataset_path.is_file():
        pytest.skip("local CR v1 dataset outputs not present in fresh clone")
    from scripts.crv1_run import run_condition

    out = run_condition("crv1_164state", mode="fixed_ne", te_eV=2.0, ne_m3=1e17, total_ar_m3=1e18)
    assert out["dataset_sha256"] == s["model_hash"]["dataset_sha256"]
    for sp in ("ArI", "ArII", "ArIII"):
        assert out["fractions"][sp] == pytest.approx(s["reference_metrics"]["fractions"][sp], rel=1e-10, abs=0.0)
    assert "populations_m3" in out and len(out["populations_m3"]) == 164
    assert out["tagged_RR_cascade_survival"]["total"]["survival_probability"] == pytest.approx(s["reference_metrics"]["tagged_RR_cascade_survival"]["total"]["survival_probability"], rel=1e-10, abs=0.0)
