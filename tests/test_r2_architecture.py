# ruff: noqa: E501
"""R2 architecture contracts: registry-driven catalog, bundle roundtrip, explicit rejection and evidence binding."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_r1_architecture import _synthetic_dataset

from arspectwin.atomic.mcelroy_product import (
    default_raw_path,
    load_parsed_source,
    mapping_rows_from_audit,
)
from arspectwin.kinetics.coupled_cr import build_coupled_cr_system
from arspectwin.kinetics.detailed_balance_evaluation import find_detailed_balance_pairs
from arspectwin.kinetics.rate_evaluation import (
    MCELROY_SOURCE_ID,
    MCELROY_TEMPERATURE_POLICY,
    evaluate_kinetic_process,
)
from arspectwin.simulate import cr_research
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_asset_entry,
    get_model_entry,
    load_data_manifest,
    load_registry,
    match_condition,
    package_model_bundle,
    restore_model_bundle,
)
from backend.main import app

MC45 = "crv13_mcelroy45_explicit_560"
MC250 = "crv13_mcelroy250_internal_ar2"


def _load(path: str) -> dict[str, Any]:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_catalog_is_registry_driven_and_includes_mcelroy_models(tmp_path: Path) -> None:
    registry = load_registry()
    catalog = cr_research.list_cr_research_models(asset_root=tmp_path, verify_hashes=False)
    assert catalog.default_model_id == "crv12_306state"
    assert [item.model_id for item in catalog.models] == [entry["model_id"] for entry in registry["models"]]
    assert all(item.availability in {"missing", "hash_mismatch", "manifest_mismatch"} for item in catalog.models if item.availability != "available")
    by_id = {item.model_id: item for item in catalog.models}
    mc45 = by_id[MC45]
    assert mc45.role == "explicit_research_candidate"
    assert mc45.supported_modes == ["fixed_ne", "quasineutral"]
    assert mc45.model_scope == "full_coupled_cr"
    assert "10.1016/j.jqsrt.2024.109080" in mc45.license_access
    assert mc45.temperature_bounds_eV == [1.0, 4.5]
    assert mc45.temperature_nodes_eV == [round(1.0 + 0.25 * index, 2) for index in range(15)]
    assert mc45.scientific_warnings
    mc250 = by_id[MC250]
    assert mc250.role == "internal_comparison_only"
    assert mc250.model_scope == "internal_ar2_fixed_density_comparison"
    assert mc250.supported_modes == ["fixed_ne"]
    assert mc250.evidence_status == "internal_comparison_no_cross_charge_closure"
    assert mc250.temperature_domain_eV == [1.0, 2.0]
    assert mc250.temperature_nodes_eV == mc45.temperature_nodes_eV
    assert by_id["crv12_306state"].temperature_nodes_eV is None


def test_api_catalog_lists_models_and_research_rejects_explicitly(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.setenv("ARSPECTWIN_CR_ASSET_ROOT", str(tmp_path))
    client = TestClient(app)
    catalog = client.get("/api/scene-lab/virtual/coupled-cr/models")
    assert catalog.status_code == 200
    payload = catalog.json()
    assert payload["default_model_id"] == "crv12_306state"
    assert any(item["model_id"] == MC45 and item["availability"] == "missing" and len(item["temperature_nodes_eV"] or []) == 15 for item in payload["models"])
    expected_nodes = [round(1.0 + 0.25 * index, 2) for index in range(15)]
    assert any(item["model_id"] == MC250 and item["role"] == "internal_comparison_only" and item["temperature_nodes_eV"] == expected_nodes for item in payload["models"])
    unknown = client.post(
        "/api/scene-lab/virtual/coupled-cr/research",
        json={"model_id": "not_registered_model", "mode": "fixed_ne", "te_eV": 2.0, "ne_m3": 1e18},
    )
    assert unknown.status_code == 422
    assert "unknown CR research model id" in unknown.text
    missing = client.post(
        "/api/scene-lab/virtual/coupled-cr/research",
        json={"model_id": MC45, "mode": "fixed_ne", "te_eV": 2.0, "ne_m3": 1e18},
    )
    assert missing.status_code == 409
    assert "dataset missing" in missing.text and str(tmp_path) not in missing.text
    assert "crv12_306state" not in missing.text


def test_research_service_rejects_unsupported_mode_and_hard_temperature() -> None:
    registry = load_registry()
    internal_entry = get_model_entry(registry, MC250)
    dataset = _synthetic_dataset(("ArI:T07", "ArI:T15", "ArI:synthetic"))
    loaded = cr_research.LoadedCRResearchModel(internal_entry, dataset, "test-unit", 0.0)
    with pytest.raises(ValueError, match="not supported"):
        cr_research.run_cr_research_spectrum(
            cr_research.CRResearchRequest(model_id=MC250, mode="quasineutral", te_eV=1.5, total_ar_m3=1e18),
            loaded=loaded,
        )
    mc45_entry = get_model_entry(registry, MC45)
    loaded_mc45 = cr_research.LoadedCRResearchModel(mc45_entry, dataset, "test-unit", 0.0)
    with pytest.raises(ValueError, match="outside hard domain"):
        cr_research.run_cr_research_spectrum(
            cr_research.CRResearchRequest(model_id=MC45, mode="fixed_ne", te_eV=0.5, ne_m3=1e18),
            loaded=loaded_mc45,
        )


def test_registered_mcelroy250_is_internal_only_and_not_cross_charge_closed() -> None:
    registry = load_registry()
    entry = get_model_entry(registry, MC250)
    assert entry["role"] == "internal_comparison_only"
    assert entry["model_scope"] == "internal_ar2_fixed_density_comparison"
    assert entry["supported_modes"] == ["fixed_ne"]
    assert entry["research_only"] is True and entry["production_admission"] is False
    assert entry.get("evidence_summary") is None
    manifest = load_data_manifest()
    asset = get_asset_entry(manifest, MC250)
    assert asset["dataset"]["sha256"] == entry["dataset_sha256"]
    assert asset["canonical_relpath"] == f"{MC250}/dataset.json"
    assert asset["local_only"] is True
    matched = match_condition(entry, mode="fixed_ne", te_eV=1.5, ne_m3=1e17, total_ar_m3=1e18)
    assert matched["condition_match"] == "NO_EVIDENCE_BOUND"
    assert matched["in_primary_applicability_domain"] is False


def test_mcelroy45_acceptance_evidence_bound_to_current_registry_hash() -> None:
    summary_path = ROOT / "docs/R2_MCELROY_ACCEPTANCE_SUMMARY.json"
    if not summary_path.is_file():
        pytest.skip("R2 McElroy45 acceptance summary not generated yet")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    entry = get_model_entry(load_registry(), MC45)
    assert entry["applicability_basis"] == "same_source_cutoff_and_solver"
    assert entry["evidence_summary"] == "docs/R2_MCELROY_ACCEPTANCE_SUMMARY.json"
    assert entry["evidence_status"] == "same_source_cutoff_evidence_bound"
    assert summary["model_identity"]["dataset_sha256"] == entry["dataset_sha256"]
    assert summary["model_identity"]["model_id"] == MC45
    assert len(summary["domain_rows"]) == 12
    assert summary["budget_reference"] == {
        "charge_fraction_max_change_pp": 2.0, "visible_NIR_radiance_relative_change": 0.10,
        "main_nonweak_line_relative_change": 0.10, "key_line_ratio_relative_change": 0.10,
        "high_state_effective_rate_relative_change": 0.10,
    }
    row = summary["domain_rows"][0]
    matched = match_condition(
        entry, mode=row["mode"], te_eV=row["te_eV"], ne_m3=row["ne_m3"], total_ar_m3=row["total_ar_m3"],
    )
    assert matched["condition_match"] == "MATCHED_STRUCTURED_CONDITION"
    flux = _load(entry["net_flux_evidence_summary"])
    assert flux["model_identity"] == summary["model_identity"]
    assert flux["rate_evaluation_policy"] == MCELROY_TEMPERATURE_POLICY
    for evidence, point in zip(summary["domain_rows"], flux["domain_rows"], strict=True):
        assert evidence["condition"] == point["condition"]
        applicability = match_condition(
            entry, mode=evidence["mode"], te_eV=evidence["te_eV"], ne_m3=evidence["ne_m3"],
            total_ar_m3=evidence["total_ar_m3"],
        )
        assert applicability["in_primary_applicability_domain"] is evidence["converged"]
        assert applicability["observed_net_flux_abs_differences_m3_s"] == point["net_flux_abs_differences_m3_s"]
        assert sorted(point["net_flux_abs_differences_m3_s"]) == ["A", "B"]
    assert matched["truncation_passed"] is bool(row["same_source_A"]["all_criteria_met"] and row["same_source_B"]["all_criteria_met"])
    assert matched["in_primary_applicability_domain"] is bool(row["converged"])
    assert matched["applicability_basis"] == "same_source_cutoff_and_solver"


def test_bundle_package_and_restore_roundtrip_portable(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / "source").mkdir(parents=True)
    dataset_bytes = b'{"schema_version":"atomic-kinetics/1","synthetic":true}\n'
    dataset_path = root / "source/dataset.json"
    dataset_path.write_bytes(dataset_bytes)
    provenance_bytes = b"state,source\nexample,fixture\n"
    (root / "source/provenance.csv").write_bytes(provenance_bytes)
    digest = hashlib.sha256(dataset_bytes).hexdigest()
    registry = {"schema_version": "cr-model-registry/1", "models": [{
        "model_id": "synthetic_bundle_model", "version_label": "synthetic", "role": "explicit_research_candidate",
        "scientific_meaning": "unit test", "dataset_sha256": digest, "level_count": 1,
        "research_only": True, "production_admission": False, "asset_id": "synthetic_bundle_model",
        "data_manifest": "configs/models/cr_data_manifest_v1.0.0.json",
    }]}
    manifest = {"schema_version": "cr-model-data-manifest/1", "assets": [{
        "asset_id": "synthetic_bundle_model", "model_id": "synthetic_bundle_model",
        "canonical_relpath": "synthetic_bundle_model/dataset.json",
        "dataset": {"local_source_path": "source/dataset.json", "sha256": digest, "bytes": len(dataset_bytes)},
        "provenance": {"local_source_path": "source/provenance.csv", "sha256": hashlib.sha256(provenance_bytes).hexdigest(), "bytes": len(provenance_bytes)},
        "license_access": "synthetic local-only fixture",
    }]}
    manifest_path = root / "configs/models/cr_data_manifest_v1.0.0.json"
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    bundle_parent = tmp_path / "bundles"
    packaged = package_model_bundle("synthetic_bundle_model", bundle_parent, root=root, registry=registry, manifest=manifest)
    assert packaged["dataset_sha256"] == digest
    bundle_manifest = json.loads((bundle_parent / "synthetic_bundle_model/BUNDLE_MANIFEST.json").read_text(encoding="utf-8"))
    assert bundle_manifest["schema_version"] == "cr-model-bundle/1"
    assert bundle_manifest["license_and_sources"]["license_access"] == "synthetic local-only fixture"
    restore_root = tmp_path / "restored"
    restored = restore_model_bundle(bundle_parent, restore_root, model_id="synthetic_bundle_model", root=root, registry=registry)
    assert restored["restore_mode"] == "explicit_bundle_copy"
    assert restored["dataset_sha256"] == digest
    assert (restore_root / "synthetic_bundle_model/dataset.json").read_bytes() == dataset_bytes
    assert (restore_root / "synthetic_bundle_model/provenance.csv").read_bytes() == provenance_bytes
    assert restore_model_bundle(bundle_parent, restore_root, model_id="synthetic_bundle_model", root=root, registry=registry) == restored
    bundle = bundle_parent / "synthetic_bundle_model"
    manifest_file = bundle / "BUNDLE_MANIFEST.json"
    for defect in ("missing", "missing_descriptor", "digest", "canonical_path", "member_path", "duplicate", "dataset"):
        payload = json.loads(json.dumps(bundle_manifest))
        provenance = bundle / "provenance.csv"
        provenance.write_bytes(provenance_bytes)
        (bundle / "dataset.json").write_bytes(dataset_bytes)
        if defect == "missing":
            provenance.unlink()
        elif defect == "missing_descriptor":
            payload["files"].pop()
        elif defect == "digest":
            provenance.write_bytes(b"self-consistent forged provenance")
            payload["files"][1].update(sha256=hashlib.sha256(provenance.read_bytes()).hexdigest(), bytes=provenance.stat().st_size)
        elif defect == "canonical_path":
            payload["files"][1]["canonical_relpath"] = "another/provenance.csv"
        elif defect == "member_path":
            payload["files"][1]["name"] = "../provenance.csv"
        elif defect == "duplicate":
            payload["files"][1] = payload["files"][0]
        elif defect == "dataset":
            (bundle / "dataset.json").write_bytes(b"tampered")
        manifest_file.write_text(json.dumps(payload), encoding="utf-8")
        for destination in (restore_root, tmp_path / "restored_bad"):
            with pytest.raises(ValueError):
                restore_model_bundle(bundle_parent, destination, model_id="synthetic_bundle_model", root=root, registry=registry)
        assert (restore_root / "synthetic_bundle_model/dataset.json").read_bytes() == dataset_bytes
        assert (restore_root / "synthetic_bundle_model/provenance.csv").read_bytes() == provenance_bytes
        assert not (tmp_path / "restored_bad").exists()


def test_r2_data_product_summary_and_registry_consistency() -> None:
    summary = _load("docs/R2_DATA_PRODUCT_SUMMARY.json")
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE" and all(summary["checks"].values())
    assert summary["source_and_license"]["doi"] == "10.1016/j.jqsrt.2024.109080"
    assert "commercial and non-commercial" in summary["source_and_license"]["authorization_scope"]
    registry = load_registry()
    manifest = load_data_manifest()
    mc45 = get_model_entry(registry, MC45)
    mc250 = get_model_entry(registry, MC250)
    assert summary["models"][MC45]["dataset_sha256"] == mc45["dataset_sha256"]
    assert summary["models"][MC250]["dataset_sha256"] == mc250["dataset_sha256"]
    assert summary["models"][MC250]["role"] == "internal_comparison_only"
    assert summary["models"][MC250]["model_scope"] == "internal_ar2_fixed_density_comparison"
    assert summary["models"][MC250]["process_count"] == 62236
    assert summary["models"][MC250]["transition_count"] == 31118
    assert len(summary["models"][MC250]["zero_gap_pair_details"]) == 7
    assert get_asset_entry(manifest, MC250)["dataset"]["sha256"] == mc250["dataset_sha256"]
    assert summary["bundle_restore_checks"][MC45]["explicit_asset_root"] is True
    assert summary["bundle_restore_checks"][MC250]["explicit_asset_root"] is True
    assert summary["bundle_restore_checks"][MC45]["sha256"] == mc45["dataset_sha256"]
    assert summary["bundle_restore_checks"][MC250]["sha256"] == mc250["dataset_sha256"]
    assert re.search(r"[A-Za-z]:\\", json.dumps(summary)) is None


def test_r2_mcelroy_evidence_summary_invariants() -> None:
    summary = _load("docs/R2_MCELROY_EVIDENCE_SUMMARY.json")
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE" and all(summary["checks"].values())
    channels = summary["channel_comparison"]
    assert (channels["old_pairs"], channels["new_pairs"], channels["common_pairs"], channels["new_only_pairs"], channels["old_only_pairs"]) == (981, 990, 981, 9, 0)
    assert channels["old_direction_processes"] == 1962 and channels["new_direction_processes"] == 1980
    assert len(channels["new_9_pairs"]) == 9
    assert len(channels["common_pair_rate_comparison"]["top_10_changed_pairs"]) == 10
    lines = summary["key_line_checks"]
    assert len(lines) == 2
    assert {item["transition_id"] for item in lines} == {"rad:ArII:T27->ArII:T08", "rad:ArII:T24->ArII:T08"}
    assert all(item["nist_priority_preserved"] and item["wavelength_medium"] == "vacuum" and item["self_transition_matches_gap"] for item in lines)
    db = summary["detailed_balance_audit"]
    assert db["max_on_grid_detailed_balance_relative_error"] < 1e-12
    assert db["max_native_grid_detailed_balance_relative_error"] < 1e-12
    assert db["max_on_grid_rate_reconstruction_error_vs_raw_upsilon"] < 1e-12
    assert db["max_off_grid_detailed_balance_relative_error_after_linear_rate_interpolation"] > 0.1
    assert len(summary["source_vs_new9_attribution"]) == 3
    for row in summary["source_vs_new9_attribution"]:
        assert abs(row["common981_source_replacement_only"]["visible_NIR_signed_relative_change"]) > abs(row["new_9_pairs_only"]["visible_NIR_signed_relative_change"])
    for row in summary["spectral_attribution"]:
        assert set(row["old_visible_by_species_W_m2_sr"]) == {"ArI", "ArII", "ArIII"}
        assert set(row["new_full_by_species_W_m2_sr"]) == {"ArI", "ArII", "ArIII"}
        assert row["visible_abs_relative_difference"] == pytest.approx(abs(row["visible_signed_relative_difference"]))
        assert row["full_abs_relative_difference"] == pytest.approx(abs(row["full_signed_relative_difference"]))
        assert len(row["key_line_attribution"]) == 2
        for line in row["key_line_attribution"]:
            assert line["upper_population_old_m-3"] > 0 and line["upper_population_new_m-3"] > 0
            assert line["direct_excitation_from_lower_delta"] is not None
            assert line["cascade_like_in_from_higher_delta"] is not None
            assert line["cross_charge_net_flux_delta"] is not None


def test_r2_mcelroy_acceptance_summary_domain_and_sources_separated() -> None:
    summary = _load("docs/R2_MCELROY_ACCEPTANCE_SUMMARY.json")
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE" and all(summary["checks"].values())
    assert summary["finite_domain_pass_count"] == 2
    assert set(summary["finite_domain_conditions"]) == {"fixed_Te1_ne1e+18", "quasineutral_Te1"}
    assert len(summary["restricted_conditions"]) == 10
    assert summary["source_sensitivity_vs_M10_reference_only"]["passed_conditions_2pp_10pct"] == 0
    assert all(row["converged"] == (row["same_source_A"]["all_criteria_met"] and row["same_source_B"]["all_criteria_met"] and row["solver_accepted"]) for row in summary["domain_rows"])
    assert all(row["failed_criteria"] for row in summary["domain_rows"] if not row["converged"])


def test_r2_250_internal_audit_summary_invariants() -> None:
    summary = _load("docs/R2_250_INTERNAL_AUDIT_SUMMARY.json")
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE" and all(summary["checks"].values())
    assert summary["model_identity"]["model_id"] == MC250
    assert len(summary["condition_rows_12"]) == 12
    assert all(row["solver_accepted"] for row in summary["condition_rows_12"])
    spectral = summary["spectral_comparison_key_condition"]
    assert spectral["shared_visible_line_count"] == 404
    assert spectral["new_only_visible_line_count"] == 9493
    assert 0.0 < spectral["new_only_visible_radiance_share"] < 1.0
    assert spectral["tiny_a_transition_count_le_1e-20"] == 6655
    assert spectral["tiny_a_visible_radiance_share"] < 1e-20
    assert spectral["nist_priority_transition_count"] == 282
    gaps = summary["cross_charge_gap_inventory"]
    assert gaps["new_state_count"] == 205 and len(gaps["new_states"]) == 205
    assert all(row["ionization_source"] is None and row["tbr_source"] is None and row["rr_source"] is None and row["dr_source"] is None for row in gaps["new_states"])
    assert all(row["cross_charge_zero_filled"] is False and row["unified_candidate_eligible"] is False for row in gaps["new_states"])
    assert 0.0 <= gaps["new_population_fraction_sum_at_key_condition"] < 1e-5
    diag = summary["existing_45_state_gap_diagnostics"]
    assert diag["remaining_gap_state_count"] == 9
    assert diag["absent_fac_branch_placeholder_count"] == 14
    assert diag["all_14_absent_branches_map_to_zero_placeholder_processes"] is True
    assert diag["zero_valued_ionization_placeholders"]["process_count"] == 14
    assert diag["zero_valued_ionization_placeholders"]["all_values_zero"] is True
    assert diag["remaining_gap_state_flux_share_of_ar2_ionization"] < 0.01
    assert len(summary["equal_energy_zero_gap_audit"]["pairs"]) == 7
    assert "not physically forbidden" in summary["equal_energy_zero_gap_audit"]["status"]
    assert len(summary["tiny_a_audit"]) >= 3


def test_r2_historical_integration_summary_is_preserved() -> None:
    summary = _load("docs/R2_INTEGRATION_SUMMARY.json")
    assert summary["status"] == "PASS_RESEARCH_CANDIDATE" and all(summary["checks"].values())
    same = summary["same_condition"]
    assert same["dataset_sha256"] == "19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477"
    assert same["asset_resolution_mode"] == "explicit_asset_root"
    assert same["cli_api_mismatched_fields"] == []
    assert same["line_count"] == 86260
    assert set(same["fractions"]) == {"ArI", "ArII", "ArIII"}
    assert summary["browser_workbench_e2e"]["passed"] is True
    assert summary["browser_workbench_e2e"]["returncode"] == 0
    assert summary["restore_checks"][MC45]["restore_mode"] == "explicit_bundle_copy"
    assert summary["restore_checks"][MC250]["restore_mode"] == "explicit_bundle_copy"
    assert summary["rejection_checks"] == {
        "missing_asset_api_status": 409, "missing_asset_cli_exit": 1,
        "hash_mismatch_api_status": 409, "hash_mismatch_cli_exit": 1,
        "unknown_model_api_status": 422,
        "invalid_temperature_api_status": 422, "invalid_temperature_cli_exit": 1,
        "nonpositive_temperature_api_status": 422,
        "internal_quasineutral_api_status": 422,
    }
    assert re.search(r"[A-Za-z]:\\", json.dumps(summary)) is None


@pytest.mark.local_processed_data
def test_r2_local_bundles_verify() -> None:
    summary = _load("docs/R2_DATA_PRODUCT_SUMMARY.json")
    for model_id in (MC45, MC250):
        bundle_manifest = ROOT / summary["bundles"][model_id]["bundle_dir"] / "BUNDLE_MANIFEST.json"
        if not bundle_manifest.is_file():
            pytest.fail(f"local R2 bundle missing: {bundle_manifest}")
        payload = json.loads(bundle_manifest.read_text(encoding="utf-8"))
        dataset_file = next(item for item in payload["files"] if item["role"] == "dataset")
        content = (bundle_manifest.parent / dataset_file["name"]).read_bytes()
        assert hashlib.sha256(content).hexdigest() == dataset_file["sha256"]
        entry = get_model_entry(load_registry(), model_id)
        assert dataset_file["sha256"] == entry["dataset_sha256"]
    assert (ROOT / summary["bundles"][MC45]["bundle_dir"] / "RESTORE.md").is_file()
    assert "10.1016/j.jqsrt.2024.109080" in (ROOT / summary["bundles"][MC45]["bundle_dir"] / "RESTORE.md").read_text(encoding="utf-8")


def test_mcelroy_guard_is_source_specific_in_the_shared_evaluator() -> None:
    dataset = _synthetic_dataset(("ArI:T07", "ArI:T15", "ArI:synthetic"))
    legacy = dataset.processes[3].model_copy(update={"grid_eV": (1.0, 1.5, 1.75), "values": (1e-14, 2e-14, 3e-14)})
    mcelroy = legacy.model_copy(update={"source_id": MCELROY_SOURCE_ID})
    assert evaluate_kinetic_process(legacy, 1.3).interpolation == "linear"
    assert evaluate_kinetic_process(mcelroy, 1.75).coefficient_si == mcelroy.values_si()[-1]
    with pytest.raises(ValueError, match="not a verified McElroy temperature node"):
        evaluate_kinetic_process(mcelroy, 1.3, allow_extrapolation=True)
    legacy_data = dataset.model_copy(update={"processes": (legacy,)})
    mcelroy_data = dataset.model_copy(update={"processes": (mcelroy,)})
    build_coupled_cr_system(legacy_data, process_ids=(legacy.process_id,), radiative_ids=(),
                            electron_temperature_eV=1.3, electron_density_m3=1e17)
    build_coupled_cr_system(mcelroy_data, process_ids=(mcelroy.process_id,), radiative_ids=(),
                            electron_temperature_eV=1.75, electron_density_m3=1e17)
    with pytest.raises(ValueError, match="not a verified McElroy temperature node"):
        build_coupled_cr_system(mcelroy_data, process_ids=(mcelroy.process_id,), radiative_ids=(),
                                electron_temperature_eV=1.3, electron_density_m3=1e17)


@pytest.mark.local_processed_data
@pytest.mark.local_raw_data
@pytest.mark.parametrize(("model_id", "expected_pairs"), [(MC45, 990), (MC250, 31118)])
def test_r2_real_mcelroy_pairs_and_node_policy(model_id: str, expected_pairs: int) -> None:
    dataset = cr_research.load_cr_research_model(model_id).dataset
    processes = tuple(p for p in dataset.processes if p.source_id == MCELROY_SOURCE_ID)
    assert len(processes) == 2 * expected_pairs
    nodes = tuple(1 + index * 0.25 for index in range(15))
    assert all(tuple(process.grid_eV) == nodes for process in processes)
    parsed, _ = load_parsed_source(default_raw_path())
    levels = {item.index: item for item in parsed.levels}
    if model_id == MC45:
        source_by_id = {row["state_id"]: levels[row["mcelroy_index"]] for row in mapping_rows_from_audit(dataset, parsed)}
    else:
        source_by_id = {f"ArII:MC2024:L{index:03d}": level for index, level in levels.items()}
    # Use the source energies used for the rate tabulation. The mapped 560-state
    # snapshot keeps the reference spectroscopic energies for emission.
    source_levels = tuple(
        level.model_copy(update={"energy_eV": source_by_id[level.level_id].excitation_energy_eV,
                                 "degeneracy": source_by_id[level.level_id].degeneracy})
        for level in dataset.snapshot.levels if level.level_id in source_by_id
    )
    snapshot = dataset.snapshot.model_copy(update={"levels": source_levels})
    pairs, diagnostics = find_detailed_balance_pairs(dataset.model_copy(update={"processes": processes, "snapshot": snapshot}), rel_tol=1e-12)
    assert len(pairs) == expected_pairs
    assert diagnostics["excluded_pair_count"] == 0
    assert diagnostics["max_grid_relative_error_of_consistent_pairs"] < 1e-12
    process = processes[0]
    for te, coefficient in zip(nodes, process.values_si(), strict=True):
        evaluation = evaluate_kinetic_process(process, te)
        assert evaluation.interpolation == MCELROY_TEMPERATURE_POLICY
        assert evaluation.coefficient_si == coefficient
    for te in (0.99, 1.3, 1.7, 4.51):
        with pytest.raises(ValueError, match="not a verified McElroy temperature node"):
            evaluate_kinetic_process(process, te, allow_extrapolation=True)
    legacy = process.model_copy(update={"source_id": "legacy-fixture"})
    assert evaluate_kinetic_process(legacy, 1.3).interpolation == "linear"


def test_r2_report_and_readme_present_single_current_entry() -> None:
    report = ROOT / "docs/R2_ARCHITECTURE_CLOSURE_REPORT.zh.md"
    assert report.is_file() and report.stat().st_size < 1_000_000
    text = report.read_text(encoding="utf-8")
    for phrase in (
        "A. 最新 560 态模型三端可用", "B. 统一数据装配与求解，无重复正式入口",
        "C. 授权资产可重放及独立目录恢复", "D. 12 工况计算完整、当前模型适用域如实登记",
        "E. 250 态内部 CR 可独立运行，跨价态缺口明确", "F. 全套测试及真实数据算例有可核验记录",
        "PASS", "数据缺口表", "crv13_mcelroy45_explicit_560", "crv13_mcelroy250_internal_ar2",
        "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE", "10.1016/j.jqsrt.2024.109080",
        "唯一科研使用入口",
    ):
        assert phrase in text, phrase
    for marker in ("{data[", "{acc[", "{ev[", "{a250[", "{integ[", "TODO", "PLACEHOLDER"):
        assert marker not in text
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "## 当前科研使用说明（R2 收口，唯一入口）" in readme
    assert "当前数据缺口表" in readme
    assert "docs/R2_ARCHITECTURE_CLOSURE_REPORT.zh.md" in readme
    assert "CR v1.3 M8 复合/电离尾部闭合" not in readme
    assert "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE" in readme
