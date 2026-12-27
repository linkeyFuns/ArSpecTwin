# ruff: noqa: E501
"""CR v1.3 M9 closure summaries, release registry and report invariants."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def test_m9_branch_ionization_if_present() -> None:
    path = ROOT / "docs/CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M9 ionization branch summary not generated yet")
    s = _load("docs/CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert len(s["closed_states"]) == 21 and len(set(s["closed_states"])) == 21
    assert len(s["final_state_mapping"]) == 5
    assert s["absent_fac_branch_blocks"]["count"] == 9
    assert s["branch_total_vs_m8"]["max_relative_difference"] < 0.05
    assert s["checks"]["branch_total_vs_summed_m8_branches_within_5pct"] is True
    assert s["checks"]["absent_fac_branch_blocks_disclosed"] is True
    assert {r["model_state_id"] for r in s["final_state_mapping"]} == {"ArIII:T01", "ArIII:T02", "ArIII:T03", "ArIII:T04", "ArIII:T05"}
    rebuild = s["process_rebuild"]
    assert (rebuild["removed_ionization"], rebuild["removed_tbr"], rebuild["added_ionization"], rebuild["added_tbr"]) == (63, 63, 105, 105)
    assert rebuild["branch_tbr_roundtrip_error"] == 0.0
    threshold = s["unified_threshold"]
    assert 27.0 < threshold["ar2_ground_ip_eV"] < 28.0
    assert threshold["ip_spread_eV"] < 1e-9
    assert threshold["baseline_tbr_roundtrip_max_relative_error"] < 1e-8
    assert s["model"]["level_count"] == 560 and s["model"]["process_count"] == 260051
    assert len(s["key_condition_impact_vs_M8"]) == 4
    assert all(v["all_criteria_met"] for v in s["key_condition_impact_vs_M8"].values())


def test_m9_spd_internal_if_present() -> None:
    path = ROOT / "docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M9 spd internal summary not generated yet")
    s = _load("docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    ranking = s["ranking"]
    assert ranking["spd_internal_process_count"] == 33540
    assert len(ranking["top_20_processes"]) == 10
    assert ranking["total_spd_internal_flux_m-3_s-1"] > 0
    assert 0 < ranking["top20_flux_share"] < 1
    for n in range(11, 21):
        row = s["fullband_vs_focused"][str(n)]
        assert row["fullband_pairs"] == row["focused_pairs"] == row["common_pairs"] == 325
        assert row["fullband_only_pairs"] == row["focused_only_pairs"] == 0
        assert row["fullband_stats"]["max_relative_model_vs_printed_rate_error"] < 1e-6
        assert row["focused_stats"]["max_relative_model_vs_printed_rate_error"] < 1e-6
    model = s["model"]
    assert model["level_count"] == 560 and model["process_count"] == 260051
    assert model["removed_within_processes"] == model["added_fullband_processes"] == 6500
    impact = s["key_condition_impact_vs_branch_model"]
    assert len(impact) == 4
    assert all(v["all_criteria_met"] for v in impact.values())
    assert max(abs(v["charge_fraction_max_abs_change_pp"]) for v in impact.values()) < 0.05
    assert any("cross-n" in item for item in s["limitations"])


def test_m9_tail_recombination_if_present() -> None:
    path = ROOT / "docs/CRV13_M9_TAIL_RECOMBINATION_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M9 tail recombination summary not generated yet")
    s = _load("docs/CRV13_M9_TAIL_RECOMBINATION_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    tail = s["rr_tail_empirical"]
    assert tail["fit_n10_19"]["n_points"] >= 8 and tail["fit_n10_19"]["slope"] < 0
    assert tail["predicted_tail_n21_30_m3_s_at_2eV"] > 0
    assert 0 < tail["tail_over_akd97_tier15_2eV"] < 0.05
    assert 0 < tail["missing_high_l_fraction_estimate_of_n10_19"] < 0.2
    assert tail["m8_focused_tail_m3_s_at_2eV"] > 0
    ion = s["remaining_ionization_gap_states"]
    assert ion["remaining_gap_count"] == 14 and len(ion["states"]) == 14
    assert 0 < ion["gap_ionization_flux_share"] < 1
    rec = s["excited_ar2_recombination_parents"]
    assert rec["parent_count"] == 43
    assert 0 < rec["bound_over_ground_flux"] < 1e-3
    assert s["local_adf09_state_resolved_data_present"] is False


def test_m9_acceptance_if_present() -> None:
    path = ROOT / "docs/CRV13_M9_ACCEPTANCE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M9 acceptance summary not generated yet")
    s = _load("docs/CRV13_M9_ACCEPTANCE_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["model_identity"]["dataset_sha256"] == _load("docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json")["model"]["dataset_sha256"]
    assert s["model_counts"]["M9E20_unified_explicit"]["levels"] == 560
    assert s["model_counts"]["M9E20_unified_explicit"]["processes"] == 260051
    assert len(s["domain_rows"]) == 12
    assert {r["condition"] for r in s["domain_rows"]} == {f"fixed_Te{t}_ne{n}" for t in ("1", "1.5", "2") for n in ("1e+16", "1e+17", "1e+18")} | {"quasineutral_Te1", "quasineutral_Te1.5", "quasineutral_Te2"}
    assert set(s["segments"]) >= {"M9_fair_A_C10_to_E15", "M9_fair_B_E15_to_E20", "M9_vs_M8_explicit_12"}
    assert len(s["offgrid_conditions"]) == 6
    for case in ("ground", "metastable_20pct_4s"):
        tr = s["transients"][case]
        assert tr["relaxation_time_difference_s"] is not None
        assert tr["visible_integral_relative_difference"] < 1e-3
        assert tr["final_vs_steady_ArI_fraction_difference"] < 1e-3


def test_m9_release_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_M9_RELEASE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M9 release summary not generated yet")
    s = _load("docs/CRV13_M9_RELEASE_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["model_id"] == "crv13_m9_explicit_560"
    assert s["role"] == "explicit_research_candidate"
    assert s["research_only"] is True and s["production_admission"] is False
    assert s["level_count"] == 560 and s["ar1_level_count"] == 510
    roles = s["state_roles"]
    assert (roles["low_state_count"], roles["explicit_high_state_count"], roles["superlevel_state_count"]) == (15, 490, 5)
    assert s["isolated_restore"]["sha256"] == s["dataset_sha256"]
    assert s["isolated_restore"]["explicit_asset_root"] is True
    assert set(s["cli_examples"]) == {"Te1p5_ne1e17", "Te2_ne1e17", "quasineutral_Te1p5"}
    for item in s["cli_examples"].values():
        assert item["model_id"] == "crv13_m9_explicit_560"
        assert item["asset_resolution_mode"] == "explicit_asset_root"
        assert item["dataset_sha256"] == s["dataset_sha256"]
        assert item["population_count"] == 560 and item["main_line_count"] > 0
        assert item["solution_acceptance"]["full_matrix_residual_ok"] is True
        assert item["solution_acceptance"]["nonnegative_ok"] is True
        assert item["solution_acceptance"]["particle_number_conservation_ok"] is True
    assert len(s["applicability_domain"]) == 12


def test_default_registry_unchanged_by_m9_and_candidate_registered() -> None:
    registry = _load("configs/models/cr_model_registry_v1.0.0.json")
    defaults = [m["model_id"] for m in registry["models"] if m["role"] == "current_research_candidate"]
    assert defaults == ["crv12_306state"]
    entry = next((m for m in registry["models"] if m["model_id"] == "crv13_m9_explicit_560"), None)
    if entry is not None:
        assert entry["role"] == "explicit_research_candidate"
        assert entry["research_only"] is True and entry["production_admission"] is False
        assert "dataset_path" not in entry
        assert entry["asset_id"] == "crv13_m9_explicit_560"
        assert entry["data_manifest"] == "configs/models/cr_data_manifest_v1.0.0.json"
        assert len(entry["state_roles"]["low_state_ids"]) == 15
        assert len(entry["state_roles"]["explicit_high_state_ids"]) == 490
        assert len(entry["state_roles"]["high_superlevel_state_ids"]) == 5
        manifest = _load("configs/models/cr_data_manifest_v1.0.0.json")
        asset = next((a for a in manifest["assets"] if a.get("asset_id") == "crv13_m9_explicit_560"), None)
        assert asset is not None
        assert asset["dataset"]["sha256"] == entry["dataset_sha256"]
        assert asset["local_only"] is True and asset["restore_mode"] == "local_copy_to_explicit_asset_root"
        assert asset["canonical_relpath"] == "crv13_m9_explicit_560/dataset.json"


def test_m9_assets_and_report_if_present() -> None:
    manifest_path = ROOT / "docs/CRV13_M9_ASSET_MANIFEST.json"
    if not manifest_path.is_file():
        pytest.skip("M9 asset manifest not generated yet")
    m = _load("docs/CRV13_M9_ASSET_MANIFEST.json")
    assert m["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(m["checks"].values())
    assert m["asset_count"] == len(m["assets"])
    assert all(item["restore_verified"] for item in m["assets"])
    for path in sorted((ROOT / "docs").glob("CRV13_M9*_SUMMARY.json")):
        assert path.stat().st_size < 1_000_000, path.name
    report = ROOT / "docs/CRV13_M9_REPORT.zh.md"
    assert report.is_file()
    text = report.read_text(encoding="utf-8")
    assert f"{m['total_bytes']:,}" in text
    for phrase in ("M9-01", "M9-02", "M9-03", "M9-04", "M9-05", "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE", "不构成实验验证", "crv13_m9_explicit_560", "33,540", "14", "43", "PASS", "FAIL"):
        assert phrase in text
    for marker in ("{branch[", "{spd[", "{tail[", "{acc[", "{rel[", "{assets[", ":+.1f"):
        assert marker not in text


def test_m9_dr_sensitivity_if_present() -> None:
    path = ROOT / "docs/CRV13_M9_DR_SENSITIVITY_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M9 additional DR sensitivity summary not generated yet")
    s = _load("docs/CRV13_M9_DR_SENSITIVITY_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["base_dataset_sha256"] == _load("docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json")["model"]["dataset_sha256"]
    d = s["scenario_D"]
    assert d["target_count"] == 490
    assert all(v <= 1e-12 for v in d["conservation_max_relative_error"].values())
    assert set(s["key_condition_impact_D_vs_A"]) == {"fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"}
    for row in s["key_condition_impact_D_vs_A"].values():
        assert "all_criteria_met" in row and "charge_fraction_max_abs_change_pp" in row
    assert s["adf09_local_state_resolved_data_present"] is False


@pytest.mark.local_processed_data
def test_m9_release_local_model_and_assets_if_present() -> None:
    path = ROOT / "docs/CRV13_M9_RELEASE_SUMMARY.json"
    if not path.is_file():
        pytest.fail("M9 release summary missing for local model acceptance")
    s = _load("docs/CRV13_M9_RELEASE_SUMMARY.json")
    model = ROOT / s["stable_local_model_path"]
    if not model.is_file():
        pytest.fail(f"M9 stable local model missing: {s['stable_local_model_path']}")
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    assert digest == s["dataset_sha256"]
    prov = ROOT / s["provenance_csv_path"]
    if not prov.is_file():
        pytest.fail(f"M9 provenance missing: {s['provenance_csv_path']}")
    manifest = _load("configs/models/cr_data_manifest_v1.0.0.json")
    asset = next(a for a in manifest["assets"] if a["asset_id"] == "crv13_m9_explicit_560")
    assert asset["dataset"]["sha256"] == digest
    assert asset["dataset"]["local_source_path"] == s["stable_local_model_path"]
    assert hashlib.sha256(prov.read_bytes()).hexdigest() == asset["provenance"]["sha256"]
    asset_manifest_path = ROOT / "docs/CRV13_M9_ASSET_MANIFEST.json"
    if not asset_manifest_path.is_file():
        pytest.fail("M9 asset manifest missing for local acceptance")
    am = _load("docs/CRV13_M9_ASSET_MANIFEST.json")
    for item in am["assets"]:
        target = ROOT / item["path"]
        if not target.is_file():
            pytest.fail(f"M9 asset missing: {item['path']}")
        content = target.read_bytes()
        if item["path"] in {
            "configs/models/cr_model_registry_v1.0.0.json",
            "configs/models/cr_data_manifest_v1.0.0.json",
            "tests/test_crv13_m9_closure.py",
        }:
            content = subprocess.check_output(["git", "show", f"456dc3f:{item['path']}"], cwd=ROOT)
        assert hashlib.sha256(content).hexdigest() == item["sha256"], item["path"]
