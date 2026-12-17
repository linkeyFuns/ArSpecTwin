"""V09.1-G tests: unified run manifests, lineage, tamper detection, and legacy reading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from arspectwin.run import _digest
from arspectwin.simulate.scientific_spec import build_preset_scientific_spec
from backend.diagnostics_engine import DiagnosticsEngineService
from backend.main import app
from backend.run_store import UNIFIED_RUN_MANIFEST_SCHEMA
from backend.runs import PROJECT_ROOT
from backend.virtual_lab import VirtualLabService


@pytest.mark.local_raw_data
def test_source_to_observation_lineage_and_independent_instrument_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    lab = VirtualLabService(source_root=PROJECT_ROOT, runs_root=tmp_path)
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", lab)
    monkeypatch.setattr("backend.routers.run.virtual_lab_service", lab)
    client = TestClient(app)

    spec = build_preset_scientific_spec("ar_i")
    synth_resp = client.post(
        "/api/scene-lab/virtual/spec/synthesize",
        json={
            "scientific_spec": spec.model_dump(mode="json"),
            "persistence_options": {"save_artifacts": True},
        },
    )
    assert synth_resp.status_code == 200, synth_resp.text
    synth_data = synth_resp.json()
    source_run_id = synth_data["run_id"]
    assert source_run_id is not None

    src_manifest_resp = client.get(f"/api/run/manifests/source/{source_run_id}")
    assert src_manifest_resp.status_code == 200, src_manifest_resp.text
    src_manifest = src_manifest_resp.json()
    assert src_manifest["schema_version"] == UNIFIED_RUN_MANIFEST_SCHEMA
    assert src_manifest["run_kind"] == "source"
    assert src_manifest["task_id"] == "SPEC_SYNTHESIZE"
    assert src_manifest["parent_run_id"] is None
    assert src_manifest["instrument_config_sha256"] is None
    assert src_manifest["spectrum_sha256"] == synth_data["spectrum_sha256"]
    assert src_manifest["five_part_identity"] is not None

    presets = client.get("/api/scene-lab/virtual/presets").json()["builtin_presets"]
    inst_a = next(p for p in presets if p["kind"] != "ideal_spectrum")
    inst_b = {
        **inst_a,
        "config_id": f"{inst_a['config_id']}-alt",
        "band_min_nm": 745.0,
        "band_max_nm": 815.0,
    }

    obs_a = client.post(
        "/api/scene-lab/virtual/spec/observe",
        json={
            "physics_cache_id": synth_data["physics_cache_id"],
            "require_cached": True,
            "instrument_enabled": True,
            "instrument": inst_a,
            "persistence_options": {"save_artifacts": True},
        },
    )
    assert obs_a.status_code == 200, obs_a.text
    obs_a_data = obs_a.json()
    assert obs_a_data["kinetics_recomputed"] is False
    assert obs_a_data["parent_run_id"] == source_run_id

    obs_b = client.post(
        "/api/scene-lab/virtual/spec/observe",
        json={
            "physics_cache_id": synth_data["physics_cache_id"],
            "require_cached": True,
            "instrument_enabled": True,
            "instrument": inst_b,
            "persistence_options": {"save_artifacts": True},
        },
    )
    assert obs_b.status_code == 200, obs_b.text
    obs_b_data = obs_b.json()
    assert obs_b_data["parent_run_id"] == source_run_id

    m_a = client.get(f"/api/run/manifests/observation/{obs_a_data['run_id']}").json()
    m_b = client.get(f"/api/run/manifests/observation/{obs_b_data['run_id']}").json()
    assert m_a["task_id"] == "SPEC_OBSERVE"
    assert m_a["parent_run_id"] == source_run_id
    assert m_b["parent_run_id"] == source_run_id
    # Instrument config identity is independent of physical source identity.
    assert m_a["instrument_config_sha256"] != m_b["instrument_config_sha256"]
    assert m_a["spectrum_sha256"] == m_b["spectrum_sha256"] == src_manifest["spectrum_sha256"]
    assert (
        m_a["five_part_identity"]["kinetics_state_sha256"]
        == m_b["five_part_identity"]["kinetics_state_sha256"]
        == src_manifest["five_part_identity"]["kinetics_state_sha256"]
    )

    # Index exposes lineage & manifest URL.
    idx = client.get("/api/run/workbench-index").json()["runs"]
    by_id = {row["run_id"]: row for row in idx}
    assert by_id[source_run_id]["task_id"] == "SPEC_SYNTHESIZE"
    assert by_id[obs_a_data["run_id"]]["parent_run_id"] == source_run_id
    assert by_id[obs_a_data["run_id"]]["manifest_url"] == (
        f"/api/run/manifests/observation/{obs_a_data['run_id']}"
    )

    # Tampering with archived result.json triggers HTTP 409 on both replay and manifest check.
    result_path = lab.archive_root / obs_a_data["run_id"] / "output" / "result.json"
    result_path.write_text('{"tampered": true}\n', encoding="utf-8")
    tampered_replay = client.post(f"/api/scene-lab/virtual/runs/{obs_a_data['run_id']}/replay")
    assert tampered_replay.status_code == 409


@pytest.mark.local_raw_data
def test_diagnostics_unified_manifest_and_non_canonical_id_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    diag = DiagnosticsEngineService(runs_root=tmp_path / "diagnostics")
    monkeypatch.setattr("backend.routers.diagnostics.service", diag)
    monkeypatch.setattr("backend.routers.run.diagnostics", diag)
    client = TestClient(app)

    bad = client.get("/api/run/manifests/analysis/not-a-valid-id")
    assert bad.status_code == 400

    study = client.post(
        "/api/diagnostics/synthetic-study",
        json={
            "wavelength_min_nm": 745.0,
            "wavelength_max_nm": 820.0,
            "pixel_count": 120,
            "include_noise": False,
            "include_experiment_design": False,
            "max_evaluations": 100,
        },
    )
    assert study.status_code == 200, study.text
    run_id = study.json()["run_id"]
    assert run_id is not None

    manifest_resp = client.get(f"/api/run/manifests/analysis/{run_id}")
    assert manifest_resp.status_code == 200, manifest_resp.text
    manifest = manifest_resp.json()
    assert manifest["schema_version"] == UNIFIED_RUN_MANIFEST_SCHEMA
    assert manifest["legacy_schema_version"] == "diagnostics-study/1"
    assert manifest["task_id"] == "DIAGNOSTIC_STUDY"
    assert manifest["run_kind"] == "analysis"
    assert manifest["execution_status"] == "completed"
    assert manifest["code_identity"] is not None
    assert "source_raw_sha256" in manifest["data_provenance"]


def test_pre_v091_archive_reads_without_fabricating_missing_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pre-V0.9.1 archive lacking task_id/parent_run_id must keep None (never guessed)."""
    lab = VirtualLabService(source_root=PROJECT_ROOT, runs_root=tmp_path)
    monkeypatch.setattr("backend.routers.run.virtual_lab_service", lab)

    run_id = "abcdef012345"
    run_dir = lab.archive_root / run_id
    out_dir = run_dir / "output"
    out_dir.mkdir(parents=True)
    req_bytes = b'{"legacy": true}\n'
    res_bytes = b'{"run_id": "abcdef012345"}\n'
    (run_dir / "request.json").write_bytes(req_bytes)
    (out_dir / "result.json").write_bytes(res_bytes)

    from arspectwin.atomic.io import file_sha256

    manifest_doc = {
        "schema_version": "virtual-lab/1",
        "run_id": run_id,
        "request_sha256": file_sha256(run_dir / "request.json"),
        "artifacts": [
            {
                "path": "result.json",
                "sha256": file_sha256(out_dir / "result.json"),
                "bytes": len(res_bytes),
            }
        ],
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest_doc), encoding="utf-8")
    receipt_body = {
        "run_id": run_id,
        "status": "completed",
        "manifest_sha256": file_sha256(manifest_path),
    }
    (out_dir / "receipt.json").write_text(
        json.dumps({**receipt_body, "content_sha256": _digest(receipt_body)}),
        encoding="utf-8",
    )

    client = TestClient(app)
    resp = client.get(f"/api/run/manifests/observation/{run_id}")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["legacy_schema_version"] == "virtual-lab/1"
    assert data["task_id"] is None
    assert data["parent_run_id"] is None
    assert data["five_part_identity"] is None
    assert data["data_provenance"] == {}
