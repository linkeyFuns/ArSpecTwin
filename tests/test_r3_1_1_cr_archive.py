# ruff: noqa: E501
"""R3.1.1 CR research archive integrity, verification semantics and API contracts."""

from __future__ import annotations

import json
import os
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from arspectwin.simulate.cr_model_registry import (
    CRDatasetMissingError,
    condition_identity,
    get_model_entry,
    load_registry,
)
from arspectwin.simulate.cr_research import (
    CRForwardOptions,
    CRResearchRequest,
    CRResearchResult,
    _license_for_entry,
    cr_spectrum_identities,
    legacy_cr_spectrum_identities,
)
from backend import cr_research_archive
from backend.cr_research_archive import (
    ARCHIVE_SCHEMA_VERSION,
    CrResearchArchiveService,
    _validate_mcelroy_node,
    compare_results,
)
from backend.errors import SimulatorInvalidRequestError
from backend.main import app
from backend.routers import run as run_router
from backend.routers import scene_lab

MODEL_ID = "crv12_306state"
RUNS_URL = "/api/scene-lab/virtual/coupled-cr/research/runs"


def _fixture_result(**overrides: Any) -> CRResearchResult:
    entry = get_model_entry(load_registry(), MODEL_ID)
    request = CRResearchRequest(
        model_id=MODEL_ID, mode="fixed_ne", te_eV=1.5, ne_m3=1e17, total_ar_m3=1e18,
        los_m=0.05, min_nm=690.0, max_nm=711.0, gaussian_sigma_nm=0.05,
        instrument_fwhm_nm=0.2, exposure_s=0.01, conversion_counts_m2_sr_per_joule=1000.0,
        pixel_count=8, include_lines=True,
    )
    dataset_sha = str(entry["dataset_sha256"])
    payload: dict[str, Any] = {
        "model_id": MODEL_ID,
        "model_version": str(entry["version_label"]),
        "dataset_sha256": dataset_sha,
        "dataset_schema_version": "atomic-kinetics/1",
        "snapshot_id": "fixture-snapshot",
        "source_versions": {"fixture-source": "1.0.0"},
        "asset_resolution_mode": "packaged",
        "condition_identity": condition_identity(
            model_id=MODEL_ID, dataset_sha256=dataset_sha, mode="fixed_ne",
            te_eV=1.5, ne_m3=1e17, total_ar_m3=1e18,
        ),
        "observation_identity": sha256(
            f"cr-research/1:{dataset_sha}:{request.model_dump_json()}".encode(),
        ).hexdigest(),
        "input": request.model_dump(mode="json"),
        "applicability_status": "SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS",
        "applicability_basis": "fixture basis",
        "temperature_evaluation": "legacy_rate_tables",
        "truncation_passed": None,
        "adjacent_update_passed": None,
        "observed_truncation_differences": None,
        "observed_net_flux_abs_differences_m3_s": None,
        "failed_criteria": [],
        "warnings": ["theory only fixture"],
        "research_only": True,
        "production_admission": False,
        "experimental_validation": False,
        "ne_m3": 1e17,
        "solver_acceptance": {
            "full_matrix_residual_ok": True, "nonnegative_ok": True,
            "particle_number_conservation_ok": True, "charge_neutrality_ok": None,
        },
        "full_matrix_normalized_residual": 1e-9,
        "total_density_relative_error": 1e-10,
        "fractions": {"ArI": 0.1, "ArII": 0.9, "ArIII": 0.0},
        "populations_m3": {"ArI:1": 1e16, "ArII:1": 1e15},
        "line_count": 1,
        "lines": [{
            "transition_id": "t1", "upper_level_id": "u1", "lower_level_id": "l1",
            "wavelength_nm": 690.5, "wavelength_medium": "vacuum",
            "einstein_a_s": 1e7, "radiance_W_m2_sr": 1e-4,
        }],
        "wavelength_medium": "vacuum",
        "theory_wavelength_nm": [690.0, 700.0, 711.0],
        "theory_radiance_W_m2_sr_nm": [0.0, 1e-4, 0.0],
        "instrument_pixel_nm": [690.0, 693.0, 696.0, 699.0, 702.0, 705.0, 708.0, 711.0],
        "instrument_expected_counts": [0.0, 1.0, 2.0, 1.0, 0.0, 0.0, 0.0, 0.0],
        "instrument_saturated_pixels": 0,
        "visible_line_radiance_W_m2_sr": 1e-4,
        "full_line_radiance_W_m2_sr": 1e-4,
        "key_lines": [{
            "name": "Ar II 480.74 nm", "transition_id": "t1", "wavelength_nm": 690.5,
            "radiance_W_m2_sr": 1e-4, "status": "defined",
        }],
        "main_lines": [{
            "transition_id": "t1", "upper_level_id": "u1", "lower_level_id": "l1",
            "wavelength_nm": 690.5, "wavelength_medium": "vacuum", "radiance_W_m2_sr": 1e-4,
        }],
        "model_scope": "full_coupled_cr",
        "license_access": _license_for_entry(entry),
        "timings_s": {"solve_and_metrics": 0.1},
    }
    payload.update(overrides)
    return CRResearchResult.model_validate(payload)


@pytest.fixture
def archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[CrResearchArchiveService, TestClient]:
    service = CrResearchArchiveService(tmp_path / "cr_research")
    monkeypatch.setattr(scene_lab, "cr_research_archive_service", service)
    monkeypatch.setattr(run_router, "cr_research_archive_service", service)
    monkeypatch.setattr(scene_lab, "load_cr_research_model", lambda model_id: {"model_id": model_id})
    monkeypatch.setattr(scene_lab, "run_cr_research_spectrum", lambda request, loaded=None: _fixture_result())
    return service, TestClient(app)


def test_archive_save_list_detail_artifact_idempotency_tamper_and_delete(
    archive: tuple[CrResearchArchiveService, TestClient], tmp_path: Path,
) -> None:
    service, client = archive
    result = _fixture_result()
    saved = client.post(RUNS_URL, json={"result": result.model_dump(mode="json")})
    assert saved.status_code == 200, saved.text
    summary = saved.json()
    run_id = summary["run_id"]
    assert summary["schema_version"] == ARCHIVE_SCHEMA_VERSION
    assert summary["status"] == "research_result_only"
    assert summary["research_only"] is True and summary["production_admission"] is False
    assert summary["experimental_validation"] is False
    assert str(tmp_path) not in json.dumps(summary)

    listed = client.get(RUNS_URL)
    assert listed.status_code == 200
    assert listed.json()["total_runs"] == 1
    assert listed.json()["runs"][0]["run_id"] == run_id
    assert listed.json()["runs"][0]["observation_identity"] == result.observation_identity

    detail = client.get(f"{RUNS_URL}/{run_id}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["summary"]["run_id"] == run_id
    assert detail.json()["result"]["observation_identity"] == result.observation_identity
    assert detail.json()["result"]["theory_wavelength_nm"] == result.theory_wavelength_nm
    assert detail.json()["result"]["populations_m3"]["ArII:1"] == 1e15

    manifest_file = client.get(f"{RUNS_URL}/{run_id}/artifacts/manifest.json")
    assert manifest_file.status_code == 200
    assert manifest_file.json()["run_id"] == run_id
    unified = client.get(f"/api/run/manifests/cr_research/{run_id}")
    assert unified.status_code == 200, unified.text
    unified_payload = unified.json()
    assert unified_payload["run_kind"] == "cr_research"
    assert unified_payload["task_id"] == "CR_RESEARCH"
    assert unified_payload["execution_status"] == "completed"
    assert unified_payload["observation_sha256"] == result.observation_identity
    assert {item["name"] for item in unified_payload["artifacts"]} == {"manifest.json", "request.json", "result.json"}
    for artifact in unified_payload["artifacts"]:
        download = client.get(artifact["download_url"])
        assert download.status_code == 200
        assert artifact["sha256"] == sha256(download.content).hexdigest()
        assert artifact["size_bytes"] == len(download.content)
    index = client.get("/api/run/workbench-index")
    assert index.status_code == 200
    cr_rows = [row for row in index.json()["runs"] if row["run_id"] == run_id]
    assert len(cr_rows) == 1 and cr_rows[0]["kind"] == "cr_research"
    assert cr_rows[0]["manifest_url"] == f"/api/run/manifests/cr_research/{run_id}"
    with pytest.raises(SimulatorInvalidRequestError):
        service.artifact(run_id, "..")
    with pytest.raises(SimulatorInvalidRequestError):
        service.artifact(run_id, "../manifest.json")

    duplicate = client.post(RUNS_URL, json={"result": result.model_dump(mode="json")})
    assert duplicate.status_code == 200
    assert duplicate.json()["run_id"] == run_id
    assert len(list((tmp_path / "cr_research").iterdir())) == 1

    tampered = _fixture_result(observation_identity="0" * 64)
    rejected = client.post(RUNS_URL, json={"result": tampered.model_dump(mode="json")})
    assert rejected.status_code == 422
    assert "authoritative recomputation" in rejected.text
    assert "observation_identity" in rejected.text

    result_path = service.runs_root / run_id / "result.json"
    original_bytes = result_path.read_bytes()
    tampered_payload = json.loads(original_bytes)
    tampered_payload["fractions"]["ArI"] = 0.9
    result_path.write_bytes(json.dumps(tampered_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())
    corrupted = client.get(f"{RUNS_URL}/{run_id}")
    assert corrupted.status_code == 409
    assert "integrity failure" in corrupted.text
    assert client.get(f"{RUNS_URL}/{run_id}/artifacts/manifest.json").status_code == 409
    assert client.get(unified_payload["artifacts"][2]["download_url"]).status_code == 409
    result_path.write_bytes(original_bytes)

    deleted = client.delete(f"{RUNS_URL}/{run_id}")
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["deleted"] is True
    assert client.get(f"{RUNS_URL}/{run_id}").status_code == 404
    assert client.delete(f"{RUNS_URL}/not-a-run-id").status_code == 422


def test_archive_legacy_canonical_hash_and_new_file_hash(
    archive: tuple[CrResearchArchiveService, TestClient],
) -> None:
    service, client = archive
    run_id = service.save(_fixture_result()).run_id
    directory = service.runs_root / run_id
    result = directory / "result.json"
    result.write_bytes(b"\n" + result.read_bytes())
    assert client.get(f"{RUNS_URL}/{run_id}/artifacts/result.json").status_code == 409
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    manifest["schema_version"] = "cr-research-archive/1.0.0"
    manifest.pop("file_sha256")
    manifest.pop("manifest_sha256")
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    response = client.get(f"{RUNS_URL}/{run_id}/artifacts/result.json")
    assert response.status_code == 200
    assert response.content == result.read_bytes()
    assert client.get(RUNS_URL).json()["total_runs"] == 1
    manifest["fractions"]["ArI"] = "overflow-placeholder"
    manifest_path.write_text(json.dumps(manifest).replace('"overflow-placeholder"', "1e999"), encoding="utf-8")
    assert client.get(f"{RUNS_URL}/{run_id}").status_code == 409
    assert client.get(f"{RUNS_URL}/{run_id}/artifacts/result.json").status_code == 409
    assert client.post(f"{RUNS_URL}/{run_id}/verify").status_code == 409


def test_archive_read_error_hides_local_path(
    archive: tuple[CrResearchArchiveService, TestClient], monkeypatch: pytest.MonkeyPatch,
) -> None:
    service, client = archive
    run_id = service.save(_fixture_result()).run_id
    original = Path.read_bytes

    def reject_result(path: Path) -> bytes:
        if path.name == "result.json":
            raise PermissionError(13, "engineering fixture", str(path))
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", reject_result)
    for suffix in ("", "/artifacts/result.json"):
        response = client.get(f"{RUNS_URL}/{run_id}{suffix}")
        assert response.status_code == 409
        assert response.json()["detail"] == "CR research archive files could not be read"
    assert client.post(f"{RUNS_URL}/{run_id}/verify").json()["detail"] == (
        "CR research archive files could not be read"
    )


@pytest.mark.parametrize("invalid_fraction", [10 ** 400, "NaN", {"invalid": 1}])
def test_lists_isolate_invalid_summary(
    archive: tuple[CrResearchArchiveService, TestClient], invalid_fraction: object,
) -> None:
    service, client = archive
    valid = service.save(_fixture_result())
    invalid = service.save(_fixture_result(theory_radiance_W_m2_sr_nm=[2.0, 3.0, 2.0]))
    path = service.runs_root / invalid.run_id / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest.pop("manifest_sha256")
    manifest["fractions"]["ArI"] = invalid_fraction
    manifest["manifest_sha256"] = cr_research_archive._digest(manifest)
    path.write_bytes(cr_research_archive._canonical_bytes(manifest))
    for url in (RUNS_URL, "/api/run/workbench-index"):
        response = client.get(url)
        assert response.status_code == 200
        assert [
            run["run_id"] for run in response.json()["runs"]
            if run.get("kind", "cr_research") == "cr_research"
        ] == [valid.run_id]
    assert client.get(f"{RUNS_URL}/{invalid.run_id}").status_code == 409


@pytest.mark.parametrize("defect", ["unknown", "missing_self_hash", "conflicting_identity"])
def test_resealed_inconsistent_archive_rejected(
    archive: tuple[CrResearchArchiveService, TestClient], defect: str,
) -> None:
    service, client = archive
    run_id = service.save(_fixture_result()).run_id
    directory = service.runs_root / run_id
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    manifest.pop("manifest_sha256")
    if defect == "unknown":
        manifest["unknown"] = "unexpected"
    if defect == "conflicting_identity":
        path = directory / "result.json"
        payload = json.loads(path.read_bytes())
        payload["observation_identity"] = "0" * 64
        raw = cr_research_archive._canonical_bytes(payload)
        path.write_bytes(raw)
        manifest["file_sha256"]["result.json"] = sha256(raw).hexdigest()
        manifest["result_stored_sha256"] = cr_research_archive._digest(payload)
        manifest["result_content_sha256"] = cr_research_archive._digest(
            cr_research_archive._result_without_timings(payload),
        )
        manifest["observation_identity"] = payload["observation_identity"]
        manifest["identities"]["observation_sha256"] = payload["observation_identity"]
    if defect != "missing_self_hash":
        manifest["manifest_sha256"] = cr_research_archive._digest(manifest)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert client.get(f"{RUNS_URL}/{run_id}/artifacts/result.json").status_code == 409


@pytest.mark.parametrize("defect", ["directory", "link", "missing", "rename_failed"])
def test_delete_preflights_every_member(
    archive: tuple[CrResearchArchiveService, TestClient], defect: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    service, client = archive
    run_id = service.save(_fixture_result()).run_id
    directory = service.runs_root / run_id
    if defect == "directory":
        (directory / "other").mkdir()
    if defect == "link":
        os.link(directory / "result.json", service.runs_root / "linked-result.json")
    if defect == "missing":
        (directory / "result.json").unlink()
    if defect == "rename_failed":
        def fail_rename(_source: Path, _target: Path) -> None:
            raise PermissionError("engineering fixture")
        monkeypatch.setattr(cr_research_archive, "replace_with_retry", fail_rename)
    before = {child.name: child.read_bytes() for child in directory.iterdir() if child.is_file()}
    if defect in {"link", "missing", "directory"}:
        assert client.get(f"{RUNS_URL}/{run_id}/artifacts/result.json").status_code in (404, 409)
    response = client.delete(f"{RUNS_URL}/{run_id}")
    assert response.status_code == (404 if defect == "missing" else 409)
    assert {child.name: child.read_bytes() for child in directory.iterdir() if child.is_file()} == before


def test_paginated_list_and_dedup_only_load_matching_engineering_fixture(
    archive: tuple[CrResearchArchiveService, TestClient], monkeypatch: pytest.MonkeyPatch,
) -> None:
    service, client = archive
    original = _fixture_result()
    seed = service.save(original)
    result_reads: list[Path] = []
    read_bytes = Path.read_bytes

    def count_result_reads(path: Path) -> bytes:
        if path.name == "result.json":
            result_reads.append(path)
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", count_result_reads)
    distinct = service.save(_fixture_result(theory_radiance_W_m2_sr_nm=[2.0, 3.0, 2.0]))
    page = client.get(f"{RUNS_URL}?offset=1&limit=1")
    assert page.status_code == 200
    assert page.json()["total_runs"] == 2
    assert [row["run_id"] for row in page.json()["runs"]] == [seed.run_id]
    assert client.get("/api/run/workbench-index").status_code == 200
    assert result_reads == []
    assert service.save(original).run_id == seed.run_id != distinct.run_id
    assert result_reads == [service.runs_root / seed.run_id / "result.json"]


def test_manifest_summary_tamper_and_missing_keys_are_rejected_without_500(
    archive: tuple[CrResearchArchiveService, TestClient],
) -> None:
    service, client = archive
    result = _fixture_result()
    saved = client.post(RUNS_URL, json={"result": result.model_dump(mode="json")})
    assert saved.status_code == 200, saved.text
    run_id = saved.json()["run_id"]
    manifest_path = service.runs_root / run_id / "manifest.json"
    original = manifest_path.read_bytes()
    tampered = json.loads(original)
    tampered["applicability_status"] = "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED"
    tampered["solver_acceptance"] = {key: True for key in tampered["solver_acceptance"]}
    tampered["fractions"] = {"ArI": 0.9, "ArII": 0.1, "ArIII": 0.0}
    manifest_path.write_bytes(json.dumps(tampered, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())
    assert client.get(f"{RUNS_URL}/{run_id}").status_code == 409
    assert client.post(f"{RUNS_URL}/{run_id}/verify").status_code == 409
    assert client.get(RUNS_URL).json()["total_runs"] == 0
    broken = json.loads(original)
    broken.pop("fractions")
    manifest_path.write_bytes(json.dumps(broken, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())
    assert client.get(f"{RUNS_URL}/{run_id}").status_code == 409
    listed = client.get(RUNS_URL)
    assert listed.status_code == 200 and listed.json()["total_runs"] == 0
    manifest_path.write_bytes(original)
    assert client.get(f"{RUNS_URL}/{run_id}").status_code == 200

    changed_time = json.loads(original)
    changed_time["archived_at"] = "2099-01-01T00:00:00+00:00"
    manifest_path.write_bytes(json.dumps(changed_time, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())
    assert client.get(f"{RUNS_URL}/{run_id}").status_code == 409
    assert client.post(f"{RUNS_URL}/{run_id}/verify").status_code == 409
    missing_time = json.loads(original)
    missing_time.pop("archived_at")
    manifest_path.write_bytes(json.dumps(missing_time, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())
    assert client.get(f"{RUNS_URL}/{run_id}").status_code == 409
    assert client.post(f"{RUNS_URL}/{run_id}/verify").status_code == 409
    # Idempotent save must skip the corrupt entry rather than crashing with 500.
    skipped = client.post(RUNS_URL, json={"result": _fixture_result().model_dump(mode="json")})
    assert skipped.status_code == 200, skipped.text
    assert skipped.json()["run_id"] != run_id
    manifest_path.write_bytes(original)


def test_save_endpoint_rejects_forged_result_and_archive_root_link(
    archive: tuple[CrResearchArchiveService, TestClient], monkeypatch: pytest.MonkeyPatch,
) -> None:
    service, client = archive
    forged = _fixture_result(fractions={"ArI": 0.9, "ArII": 0.1, "ArIII": 0.0})
    rejected = client.post(RUNS_URL, json={"result": forged.model_dump(mode="json")})
    assert rejected.status_code == 422
    assert "authoritative recomputation" in rejected.text and "fractions" in rejected.text
    forged_provenance = _fixture_result(license_access="forged license")
    provenance_rejected = client.post(RUNS_URL, json={"result": forged_provenance.model_dump(mode="json")})
    assert provenance_rejected.status_code == 422
    assert "provenance" in provenance_rejected.text and "license_access" in provenance_rejected.text
    assert not service.runs_root.exists() or not any(service.runs_root.iterdir())

    with pytest.raises(ValueError, match="not a verified McElroy temperature node"):
        _validate_mcelroy_node(CRResearchRequest(
            model_id="crv13_mcelroy45_explicit_560", mode="fixed_ne", te_eV=1.3, ne_m3=1e18,
        ))
    _validate_mcelroy_node(CRResearchRequest(
        model_id="crv13_mcelroy45_explicit_560", mode="fixed_ne", te_eV=1.25, ne_m3=1e18,
    ))

    original = cr_research_archive.reject_linked_path

    def reject_root(path: Path) -> None:
        if Path(path) == service.runs_root:
            raise ValueError("symlink/junction paths unsupported")
        original(path)

    # Prime one valid archive before simulating a linked root on every read/write path.
    seed = client.post(RUNS_URL, json={"result": _fixture_result().model_dump(mode="json")})
    assert seed.status_code == 200, seed.text
    seed_id = seed.json()["run_id"]
    monkeypatch.setattr(cr_research_archive, "reject_linked_path", reject_root)
    linked_save = client.post(RUNS_URL, json={"result": _fixture_result().model_dump(mode="json")})
    assert linked_save.status_code == 409
    assert "linked path" in linked_save.text
    assert client.get(f"{RUNS_URL}/{seed_id}").status_code == 409
    assert client.post(f"{RUNS_URL}/{seed_id}/verify").status_code == 409
    assert client.get(f"{RUNS_URL}/{seed_id}/artifacts/manifest.json").status_code == 409
    assert client.delete(f"{RUNS_URL}/{seed_id}").status_code == 409
    assert client.get(RUNS_URL).status_code == 200


def test_archive_paths_and_symlink_like_outside_ids_are_rejected(
    archive: tuple[CrResearchArchiveService, TestClient],
) -> None:
    _, client = archive
    assert client.get(f"{RUNS_URL}/../../etc/passwd").status_code in (404, 422)
    assert client.get(f"{RUNS_URL}/not12hex").status_code == 422
    assert client.delete(f"{RUNS_URL}/not12hex").status_code == 422


def test_verify_endpoint_separates_identity_numerical_quality_and_preserves_archive_on_mismatch(
    archive: tuple[CrResearchArchiveService, TestClient], monkeypatch: pytest.MonkeyPatch,
) -> None:
    service, client = archive
    result = _fixture_result()
    saved = client.post(RUNS_URL, json={"result": result.model_dump(mode="json")}).json()
    run_id = saved["run_id"]
    original_result_bytes = (service.runs_root / run_id / "result.json").read_bytes()
    original_manifest_bytes = (service.runs_root / run_id / "manifest.json").read_bytes()

    calls: list[str] = []
    monkeypatch.setattr(scene_lab, "load_cr_research_model", lambda model_id: {"model_id": model_id})
    monkeypatch.setattr(
        scene_lab, "run_cr_research_spectrum",
        lambda request, loaded=None: (calls.append(request.model_id) or _fixture_result()),
    )
    verified = client.post(f"{RUNS_URL}/{run_id}/verify")
    assert verified.status_code == 200, verified.text
    payload = verified.json()
    assert calls == [MODEL_ID]
    assert payload["verified"] is True
    assert payload["identity_matched"] is True and payload["numerical_matched"] is True
    assert payload["quality_matched"] is True and payload["provenance_matched"] is True
    assert payload["identity_mismatches"] == [] and payload["numerical_mismatches"] == []
    assert payload["archived_result_content_sha256"] == payload["recomputed_result_content_sha256"]
    assert payload["run_id"] == run_id

    # Identity matches, but numerical output and quality differ: verification fails, archive untouched.
    monkeypatch.setattr(
        scene_lab, "run_cr_research_spectrum",
        lambda request, loaded=None: _fixture_result(
            fractions={"ArI": 0.2, "ArII": 0.8, "ArIII": 0.0},
            warnings=["different quality warning"],
        ),
    )
    mismatch = client.post(f"{RUNS_URL}/{run_id}/verify")
    assert mismatch.status_code == 200, mismatch.text
    bad = mismatch.json()
    assert bad["verified"] is False
    assert bad["identity_matched"] is True
    assert bad["numerical_matched"] is False
    assert bad["quality_matched"] is False
    assert "fractions" in bad["numerical_mismatches"]
    assert "warnings" in bad["quality_mismatches"]
    assert bad["archived_result_content_sha256"] != bad["recomputed_result_content_sha256"]
    assert (service.runs_root / run_id / "result.json").read_bytes() == original_result_bytes
    assert (service.runs_root / run_id / "manifest.json").read_bytes() == original_manifest_bytes
    unchanged = client.get(f"{RUNS_URL}/{run_id}").json()
    assert unchanged["result"]["fractions"]["ArI"] == 0.1
    assert unchanged["summary"]["warnings"] == ["theory only fixture"]

    # Asset missing is explicit 409, never fallback.
    def missing(_: str) -> Any:
        raise CRDatasetMissingError("dataset missing")

    monkeypatch.setattr(scene_lab, "load_cr_research_model", missing)
    missing_response = client.post(f"{RUNS_URL}/{run_id}/verify")
    assert missing_response.status_code == 409
    assert "dataset missing" in missing_response.text


def test_compare_results_identifies_model_input_and_provenance_mismatch() -> None:
    archived = _fixture_result()
    recomputed = _fixture_result(asset_resolution_mode="explicit_asset_root")
    provenance = compare_results(archived, recomputed)
    assert provenance.verified is True
    assert provenance.provenance_matched is False
    assert provenance.provenance_mismatches == ["asset_resolution_mode"]

    changed_input = archived.model_copy(update={
        "input": archived.input.model_copy(update={"te_eV": 1.75}),
        "condition_identity": condition_identity(
            model_id=MODEL_ID, dataset_sha256=archived.dataset_sha256, mode="fixed_ne",
            te_eV=1.75, ne_m3=1e17, total_ar_m3=1e18,
        ),
    })
    mismatch = compare_results(archived, changed_input)
    assert mismatch.verified is False
    assert mismatch.identity_matched is False
    assert "input" in mismatch.identity_mismatches
    assert "condition_identity" in mismatch.identity_mismatches
    assert mismatch.numerical_matched is True


def test_old_rounded_forward_archive_remains_readable(tmp_path: Path) -> None:
    from arspectwin.simulate.cr_research import CRForwardSpectrum

    base = _fixture_result()
    request = base.input.model_copy(update={"te_eV": 1.5000000000001, "forward": CRForwardOptions(observe=True)})
    old, source, instrument = legacy_cr_spectrum_identities(request, base.dataset_sha256)
    assert old != cr_spectrum_identities(request, base.dataset_sha256)[0]
    assert source is not None
    forward = CRForwardSpectrum(
        source_identity=source, instrument_identity=instrument, species_radiance_W_m2_sr_nm={},
        peak_normalization_W_m2_sr_nm=0, relative_to_total_peak=None,
        analytic_window_radiance_W_m2_sr=0, sampled_window_radiance_W_m2_sr=0,
        out_of_window_line_radiance_W_m2_sr=0, charge_neutrality_relative_error=None,
    )
    archived = base.model_copy(update={"input": request, "observation_identity": old, "forward": forward})
    cr_research_archive._validate_bound_identity(archived, allow_legacy_read=True)
    with pytest.raises(ValueError, match="identity"):
        CrResearchArchiveService(tmp_path / "runs").save(archived)
    forged = archived.model_copy(update={"forward": forward.model_copy(update={"source_identity": "wrong"})})
    with pytest.raises(ValueError, match="identity"):
        cr_research_archive._validate_bound_identity(forged, allow_legacy_read=True)
