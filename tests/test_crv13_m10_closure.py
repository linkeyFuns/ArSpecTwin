# ruff: noqa: E501
"""CR v1.3 M10 closure summaries, release registry and report invariants."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def test_m10_ar2_3d_gap_if_present() -> None:
    path = ROOT / "docs/CRV13_M10_AR2_3D_GAP_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M10 3d gap summary not generated yet")
    s = _load("docs/CRV13_M10_AR2_3D_GAP_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert len(s["mapping_rows"]) == 5
    assert {r["state_id"] for r in s["mapping_rows"]} == {"ArII:T17", "ArII:T18", "ArII:T19", "ArII:T22", "ArII:T23"}
    assert all(0.2 < r["energy_difference_model_minus_fac_eV"] < 0.7 for r in s["mapping_rows"])
    assert s["absent_fac_branch_blocks"]["count"] == 5
    rb = s["process_rebuild"]
    assert (rb["removed_ionization"], rb["removed_tbr"], rb["added_ionization"], rb["added_tbr"]) == (15, 15, 25, 25)
    assert s["model"]["level_count"] == 560 and s["model"]["process_count"] == 260071
    assert s["remaining_gap"]["remaining_gap_count"] == 9
    assert s["remaining_gap"]["remaining_gap_flux_share"] < 1e-4
    assert all(v["all_criteria_met"] for v in s["key_condition_impact_vs_base"].values())


def test_m10_spd_cross_fullband_if_present() -> None:
    path = ROOT / "docs/CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M10 cross-n summary not generated yet")
    s = _load("docs/CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert len(s["fullband_vs_focused"]) == 20
    assert s["fullband_pairs_total"] == 13520 and s["compact_cross_pairs_total"] == 13520
    assert s["model"]["level_count"] == 560
    assert s["model"]["removed_cross_processes"] == 27040 and s["model"]["added_fullband_processes"] == 27040
    assert set(s["batch_impacts_vs_base_gap3d"]) == {"batch1_late_priority", "batch2_late_remaining", "batch3_early_band", "final_all_cross"}
    for comp in s["fullband_vs_focused"].values():
        assert comp["fullband_mapping"]["best_match_mismatch_count"] == 0
        assert comp["focused_mapping"]["best_match_mismatch_count"] == 0
        assert comp["fullband_stats"]["max_relative_model_vs_printed_rate_error"] < 1e-6


def test_m10_tail_variants_if_present() -> None:
    path = ROOT / "docs/CRV13_M10_TAIL_VARIANTS_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M10 tail variants summary not generated yet")
    s = _load("docs/CRV13_M10_TAIL_VARIANTS_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["missing_branch_audit"]["zero_valued_ionization_process_count"] == 14
    assert len(s["missing_branch_audit"]["m9_absent_branch_blocks"]["branches"]) == 9
    assert len(s["missing_branch_audit"]["m10_3d_absent_branch_blocks"]["branches"]) == 5
    assert set(s["variants"]) == {"base_m10_final", "tail_n20plus", "tail_n20plus_highl"}
    assert s["variants"]["tail_n20plus"]["meta"]["added_process_count"] > 0
    assert set(s["all_condition_impact_vs_base"]) == {"tail_n20plus", "tail_n20plus_highl"}
    assert all(len(imp) == 12 and all(v["all_criteria_met"] for v in imp.values()) for imp in s["all_condition_impact_vs_base"].values())


def test_m10_acceptance_if_present() -> None:
    path = ROOT / "docs/CRV13_M10_ACCEPTANCE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M10 acceptance summary not generated yet")
    s = _load("docs/CRV13_M10_ACCEPTANCE_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["model_identity"]["dataset_sha256"] == _load("docs/CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json")["model"]["dataset_sha256"]
    assert s["model_counts"]["M10E20_final"]["levels"] == 560
    assert s["los_m"] == 0.05
    assert len(s["domain_rows"]) == 12
    finite = [r for r in s["domain_rows"] if r["converged"]]
    assert s["finite_domain_pass_count"] == len(finite)
    assert len(finite) <= min(s["segments"]["M10_fair_A_C10_to_E15"]["passed_count"], s["segments"]["M10_fair_B_E15_to_E20"]["passed_count"])
    for row in s["domain_rows"]:
        assert row["converged"] == (row["same_source_A"]["all_criteria_met"] and row["same_source_B"]["all_criteria_met"])
        assert row["converged"] == (row["same_source_A"]["all_criteria_met"] and row["same_source_B"]["all_criteria_met"] and row["solver_acceptance"]["full_matrix_residual_ok"] and row["solver_acceptance"]["nonnegative_ok"] and row["solver_acceptance"]["particle_number_conservation_ok"])
        if not row["converged"]:
            assert row["failed_criteria"] and "truncation_error_bounds" in row
    assert len(s["segments"]["M10_vs_M9_explicit_12"]["passed_conditions"]) <= 12
    assert len(s["offgrid_conditions"]) == 6
    for case in ("ground", "metastable_20pct_4s"):
        tr = s["transients"][case]
        assert tr["relaxation_time_difference_s"] is not None
        assert tr["bdf_mass_relative_error"] < 1e-8
        assert tr["independent_expm_visible_integral_relative_difference"] < 1e-3
        assert tr["final_vs_steady_ArI_fraction_difference"] < 1e-3
        assert tr["fine"]["bdf_mass_relative_error"] < 1e-8
    opt = s["optical_path_validation"]
    assert abs(opt["linear_ratio"] - 2.0) < 1e-12
    assert opt["steady_metric_vs_transient_solved_relative_difference"] < 1e-6
    assert opt["transient_vs_steady_metric_relative_difference"] < 1e-8


def test_m10_release_summary_if_present() -> None:
    path = ROOT / "docs/CRV13_M10_RELEASE_SUMMARY.json"
    if not path.is_file():
        pytest.skip("M10 release summary not generated yet")
    s = _load("docs/CRV13_M10_RELEASE_SUMMARY.json")
    assert s["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(s["checks"].values())
    assert s["model_id"] == "crv13_m10_explicit_560"
    assert s["role"] == "explicit_research_candidate"
    assert s["research_only"] is True and s["production_admission"] is False
    assert s["level_count"] == 560 and s["ar1_level_count"] == 510
    assert s["default_los_m"] == 0.05
    roles = s["state_roles"]
    assert (roles["low_state_count"], roles["explicit_high_state_count"], roles["superlevel_state_count"]) == (15, 490, 5)
    assert s["isolated_restore"]["sha256"] == s["dataset_sha256"]
    assert s["isolated_restore"]["explicit_asset_root"] is True
    assert s["isolated_restore"]["restore_mode"] == "local_copy_only"
    assert s["cross_directory_restore"]["sha256"] == s["dataset_sha256"]
    assert s["cross_directory_restore"]["explicit_asset_root"] is True
    assert s["cross_directory_restore"]["population_count"] == 560
    ex = s["cli_examples"]
    assert set(ex) == {"finite_domain_primary", "finite_domain_primary_los_2x", "restricted_scanned_with_error_bounds", "offgrid_exploratory"}
    assert ex["finite_domain_primary"]["applicability_status"] == "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED"
    assert ex["finite_domain_primary"]["in_primary_applicability_domain"] is True and ex["finite_domain_primary"]["error_bounds"] is None
    assert ex["restricted_scanned_with_error_bounds"]["applicability_status"] == "SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS"
    assert ex["restricted_scanned_with_error_bounds"]["error_bounds"]["failed_criteria"]
    assert ex["offgrid_exploratory"]["applicability_status"] == "OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED"
    assert ex["offgrid_exploratory"]["population_count"] == 560
    for item in ex.values():
        assert item["model_id"] == "crv13_m10_explicit_560"
        assert item["asset_resolution_mode"] == "explicit_asset_root"
        assert item["dataset_sha256"] == s["dataset_sha256"]
        assert item["solution_acceptance"]["full_matrix_residual_ok"] is True
        assert item["solution_acceptance"]["nonnegative_ok"] is True
        assert item["solution_acceptance"]["particle_number_conservation_ok"] is True
    assert ex["finite_domain_primary_los_2x"]["visible_NIR_300_900_line_sum_W_m2_sr"] == pytest.approx(2.0 * ex["finite_domain_primary"]["visible_NIR_300_900_line_sum_W_m2_sr"], rel=1e-12)
    assert len(s["applicability_domain"]) == 12
    assert len(s["finite_domain_conditions"]) + len(s["restricted_conditions"]) == 12


def test_m10_assets_and_report_if_present() -> None:
    manifest_path = ROOT / "docs/CRV13_M10_ASSET_MANIFEST.json"
    if not manifest_path.is_file():
        pytest.skip("M10 asset manifest not generated yet")
    m = _load("docs/CRV13_M10_ASSET_MANIFEST.json")
    assert m["status"] == "PASS_RESEARCH_CANDIDATE"
    assert all(m["checks"].values())
    assert m["asset_count"] == len(m["assets"])
    assert all(item["restore_verified"] for item in m["assets"])
    for path in sorted((ROOT / "docs").glob("CRV13_M10*_SUMMARY.json")):
        assert path.stat().st_size < 1_000_000, path.name
    report = ROOT / "docs/CRV13_M10_REPORT.zh.md"
    assert report.is_file()
    text = report.read_text(encoding="utf-8")
    assert f"{m['total_bytes']:,}" in text
    for phrase in ("M10-01", "M10-02", "M10-03", "M10-04", "M10-05", "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE", "不构成实验验证", "crv13_m10_explicit_560", "SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS", "OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED", "PASS"):
        assert phrase in text
    for marker in ("{gap[", "{cross[", "{tail[", "{acc[", "{rel[", "{assets[", "{opt[", ":+.1f"):
        assert marker not in text


def test_default_registry_unchanged_by_m10_and_candidate_registered() -> None:
    registry = _load("configs/models/cr_model_registry_v1.0.0.json")
    defaults = [m["model_id"] for m in registry["models"] if m["role"] == "current_research_candidate"]
    assert defaults == ["crv12_306state"]
    entry = next((m for m in registry["models"] if m["model_id"] == "crv13_m10_explicit_560"), None)
    if entry is not None:
        assert entry["role"] == "explicit_research_candidate"
        assert entry["research_only"] is True and entry["production_admission"] is False
        assert "dataset_path" not in entry
        assert entry["asset_id"] == "crv13_m10_explicit_560"
        assert entry["data_manifest"] == "configs/models/cr_data_manifest_v1.0.0.json"
        assert len(entry["state_roles"]["low_state_ids"]) == 15
        assert len(entry["state_roles"]["explicit_high_state_ids"]) == 490
        assert len(entry["state_roles"]["high_superlevel_state_ids"]) == 5
        manifest = _load("configs/models/cr_data_manifest_v1.0.0.json")
        asset = next((a for a in manifest["assets"] if a.get("asset_id") == "crv13_m10_explicit_560"), None)
        assert asset is not None
        assert asset["dataset"]["sha256"] == entry["dataset_sha256"]
        assert asset["local_only"] is True and asset["restore_mode"] == "local_copy_to_explicit_asset_root"
        assert asset["canonical_relpath"] == "crv13_m10_explicit_560/dataset.json"


@pytest.mark.local_processed_data
def test_m10_release_local_model_and_assets_if_present() -> None:
    path = ROOT / "docs/CRV13_M10_RELEASE_SUMMARY.json"
    if not path.is_file():
        pytest.fail("M10 release summary missing for local model acceptance")
    s = _load("docs/CRV13_M10_RELEASE_SUMMARY.json")
    model = ROOT / s["stable_local_model_path"]
    if not model.is_file():
        pytest.fail(f"M10 stable local model missing: {s['stable_local_model_path']}")
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    assert digest == s["dataset_sha256"]
    prov = ROOT / s["provenance_csv_path"]
    if not prov.is_file():
        pytest.fail(f"M10 provenance missing: {s['provenance_csv_path']}")
    manifest = _load("configs/models/cr_data_manifest_v1.0.0.json")
    asset = next(a for a in manifest["assets"] if a["asset_id"] == "crv13_m10_explicit_560")
    assert asset["dataset"]["sha256"] == digest
    assert asset["dataset"]["local_source_path"] == s["stable_local_model_path"]
    assert hashlib.sha256(prov.read_bytes()).hexdigest() == asset["provenance"]["sha256"]
    asset_manifest_path = ROOT / "docs/CRV13_M10_ASSET_MANIFEST.json"
    if not asset_manifest_path.is_file():
        pytest.fail("M10 asset manifest missing for local acceptance")
    am = _load("docs/CRV13_M10_ASSET_MANIFEST.json")
    for item in am["assets"]:
        target = ROOT / item["path"]
        if not target.is_file():
            pytest.fail(f"M10 asset missing: {item['path']}")
        content = target.read_bytes()
        if item["path"] in {
            "configs/models/cr_model_registry_v1.0.0.json",
            "configs/models/cr_data_manifest_v1.0.0.json",
            "scripts/run_crv13_m10_acceptance.py",
            "tests/test_crv13_m10_closure.py",
        }:
            content = subprocess.check_output(["git", "show", f"456dc3f:{item['path']}"], cwd=ROOT)
        assert hashlib.sha256(content).hexdigest() == item["sha256"], item["path"]
