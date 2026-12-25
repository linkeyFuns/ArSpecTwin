# ruff: noqa: E501
"""Targeted tests for CR v1.1 P0 key-line correction, P1 attribution, P2 audit and version hash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str) -> dict:
    return json.loads((ROOT / "docs" / name).read_text(encoding="utf-8"))


def test_crv11_key_line_registry_exact_ids_and_species() -> None:
    s = _load("CRV11_MODEL_SUMMARY.json")
    reg = s["key_line_registry"]
    assert reg["ArI_811p75"]["transition_id"] == "rad:ArI:T07->ArI:T02"
    assert reg["ArI_750p59"]["transition_id"] == "rad:ArI:T15->ArI:T05"
    assert reg["ArII_480p74"]["transition_id"] == "rad:ArII:T24->ArII:T08"
    assert reg["ArII_434p93"]["transition_id"] == "rad:ArII:T27->ArII:T08"
    assert reg["ArII_434p93"]["species"] == "ArII"
    assert 434.9 < reg["ArII_434p93"]["vacuum_nm"] < 435.0
    assert 434.7 < reg["ArII_434p93"]["air_approx_nm"] < 434.9
    assert "no nearest-wavelength" in s["key_line_policy"] or "no nearest-wavelength substitution" in s["key_line_policy"]
    assert s["before_after"]["key_line_ratio_failure_conditions_before_p0"] == 5
    assert s["before_after"]["key_line_ratio_failure_conditions_after_p0"] == 0


def test_crv11_version_hash_and_domain_not_expanded() -> None:
    s = _load("CRV11_MODEL_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE_DOMAIN_NOT_EXPANDED"
    assert all(s["checks"].values())
    payload = s["model_hash"]["version_payload"]
    expected = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    assert s["model_hash"]["version_sha256"] == expected
    assert s["model_hash"]["atomic_dataset_sha256"] == "0300b66c0dd507499373f53526e22d0aca7b097c835150dcf78f515b30e92e0d"
    assert s["pass_rate"]["strict_full_budget_pass"] == 5
    assert s["pass_rate"]["total_conditions"] == 12
    assert len(s["applicability_domain"]["converged_conditions"]) == 5
    assert len(s["applicability_domain"]["restricted_or_failed_conditions"]) == 7
    assert s["research_only"] is True and s["production_admission"] is False
    assert s["independent_review_status"] == "PENDING_FIXED_COMMIT_REVIEW"


def test_crv11_p1_attribution_and_p2_audit() -> None:
    p1 = _load("CRV11_P1_FAILURE_ATTRIBUTION_SUMMARY.json")
    p2 = _load("CRV11_P2_SUPERLEVEL_EXPLICIT_AUDIT_SUMMARY.json")
    assert p1["status"] == "PASS_RESEARCH_CANDIDATE"
    assert p1["failed_condition_count"] == 7
    assert p1["only_net_high_rate_failure_count"] == 5
    assert p1["serious_charge_or_line_failure_count"] == 2
    assert set(p1["serious_conditions"]) == {"fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"}
    by_cond = {r["condition"]: r for r in p1["rows"]}
    assert "moderate" in by_cond["fixed_Te1_ne1e+18"]["dominant_blocker_class"]
    assert by_cond["fixed_Te1_ne1e+18"]["max_abs_net_delta_over_gross_RR_high"] > 0.10
    assert by_cond["fixed_Te1_ne1e+17"]["max_abs_net_delta_over_gross_RR_high"] <= 0.10
    for row in p1["rows"]:
        assert "abs_net_delta_over_gross_RR_high" in row["net_high_component_attribution_M0_M1"]
        assert "tagged_cascade_k_rel_M0_M1" in row["strict_relative_changes"]
    assert p2["status"] == "PASS_RESEARCH_CANDIDATE"
    assert p2["superlevel_collision_detailed_balance"]["max_relative_error"] < 1e-8
    assert p2["explicit_family_spread"]["f_g:exc_in_2eV_m3_s"]["max_over_min"] > 10.0
    assert p2["checks"]["no_new_fac_data_claimed"] is True


def test_crv11_runnable_domain_flags_if_dataset_present() -> None:
    s = _load("CRV11_MODEL_SUMMARY.json")
    ds_path = ROOT / s["recommended_model"]["dataset_path"]
    if not ds_path.is_file():
        pytest.skip("local CR v1 dataset outputs not present in fresh clone")
    from scripts.crv1_run import run_model

    manifest = ROOT / "docs/CRV11_MODEL_SUMMARY.json"
    primary = run_model(ds_path, s["model_hash"]["atomic_dataset_sha256"], 2.0, 1e17, "fixed_ne", 1e18, manifest_path=manifest)
    assert primary["applicability_status"] == "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED"
    assert primary["in_primary_applicability_domain"] is True
    restricted = run_model(ds_path, s["model_hash"]["atomic_dataset_sha256"], 1.5, 1e18, "fixed_ne", 1e18, manifest_path=manifest)
    assert restricted["applicability_status"] == "SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS"
    assert restricted["in_primary_applicability_domain"] is False
    assert restricted["error_bounds"] and restricted["error_bounds"]["failed_criteria"]
    out = run_model(ds_path, s["model_hash"]["atomic_dataset_sha256"], 3.0, 1e17, "fixed_ne", 1e18, manifest_path=manifest)
    assert out["applicability_status"] == "OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED"
    assert out["scanned_condition"] is False
    assert out["applicability_warning"]


def test_crv11_fg_explicit_candidate_and_m0_blocker() -> None:
    s = _load("CRV11_FG_EXPLICIT_CANDIDATE_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["dataset"]["level_count"] == 212
    assert s["mapping"]["new_states"] == 48
    assert s["mapping"]["rr_parent_total_rel_change_at_2eV"]["ArII:T01"] < 1e-12
    assert s["mapping"]["rr_parent_total_rel_change_at_2eV"]["ArII:T02"] < 1e-12
    assert s["old_vs_new_all_criteria_met"] is True
    assert s["m0_vs_new_all_criteria_met"] is False
    for row in s["old_vs_new_conditions"]:
        if row["condition"] in ("fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"):
            assert row["all_criteria_met"] is True
            assert row["m0_vs_new"]["all_criteria_met"] is False
            assert row["m0_vs_new"]["charge_fraction_max_change_pp"] > 2.0
    assert s["research_only"] is True and s["production_admission"] is False


def test_crv11_fg_baseline_convergence_protocol() -> None:
    s = _load("CRV11_FG_CONVERGENCE_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["converged_condition_count"] == 5
    assert s["comparison_to_old_protocol"]["old_pass_count"] == 5
    assert s["comparison_to_old_protocol"]["new_pass_count"] == 5
    by = {r["condition"]: r for r in s["convergence_rows"]}
    assert by["quasineutral_Te1"]["converged_at_this_condition"] is True
    for cond in ("fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"):
        assert by[cond]["converged_at_this_condition"] is False
        assert by[cond]["extension_1_remaining_fg_superlevels"]["charge_fraction_max_change_pp"] > 2.0
        assert by[cond]["extension_1_remaining_fg_superlevels"]["all_criteria_met"] is False
    assert s["research_only"] is True and s["production_admission"] is False


def test_crv11_allfg_explicit_candidate_and_convergence() -> None:
    c = _load("CRV11_ALLFG_EXPLICIT_CANDIDATE_SUMMARY.json")
    g = _load("CRV11_ALLFG_CONVERGENCE_SUMMARY.json")
    assert c["status"] == "PASS_RESEARCH_CANDIDATE" and all(c["checks"].values())
    assert c["dataset"]["level_count"] == 306
    assert c["mapping"]["new_states"] == 144
    assert c["mapping"]["rr_parent_total_rel_change_at_2eV"]["ArII:T01"] < 1e-12
    assert c["mapping"]["rr_parent_total_rel_change_at_2eV"]["ArII:T02"] < 1e-12
    assert g["status"] == "PASS_RESEARCH_CANDIDATE" and all(g["checks"].values())
    assert g["converged_condition_count"] == 6
    assert "fixed_Te1_ne1e+18" in g["converged_conditions"]
    assert "fixed_Te1.5_ne1e+18" in g["failed_conditions"]
    assert "quasineutral_Te1.5" in g["failed_conditions"]
    assert g["research_only"] is True and g["production_admission"] is False


def test_crv12_baseline_domain_and_error_accounting() -> None:
    s = _load("CRV12_MODEL_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE_CRV12"
    assert all(s["checks"].values())
    assert s["recommended_model"]["level_count"] == 306
    assert s["model_hash"]["atomic_dataset_sha256"] == "9666e6d2de63515e00a23f889b7272249f52afe8916d794775ea1bf2885e72dd"
    assert s["applicability_domain"]["converged_conditions"] == ["fixed_Te1_ne1e+16", "fixed_Te1_ne1e+18", "fixed_Te1.5_ne1e+16", "fixed_Te2_ne1e+16", "fixed_Te2_ne1e+17", "quasineutral_Te1"]
    assert len(s["applicability_domain"]["restricted_or_failed_conditions"]) == 6
    by = {r["condition"]: r for r in s["domain_rows"]}
    assert by["fixed_Te1.5_ne1e+18"]["blocker_class"] == "true_highn_spd_superlevel_charge_coupling"
    assert by["quasineutral_Te1.5"]["blocker_class"] == "true_highn_spd_superlevel_charge_coupling"
    for cond in ("fixed_Te1_ne1e+17", "fixed_Te1.5_ne1e+17", "fixed_Te2_ne1e+18", "quasineutral_Te2"):
        assert by[cond]["blocker_class"].startswith("net_high_rate_relative_amplification")
        assert by[cond]["abs_net_error_accounting"]
    assert s["baseline_shift_from_CRv11"]["fixed_Te1.5_ne1e+18"]["delta_fractions"]["ArI"] > 0.02
    assert s["research_only"] is True and s["production_admission"] is False
