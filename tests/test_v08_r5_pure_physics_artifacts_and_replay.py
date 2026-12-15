"""V0.8-R5 acceptance tests (G-R5): instrument-free pure-physics persistence and cold replay."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from arspectwin.atomic.io import file_sha256
from arspectwin.run import _digest
from backend.main import app
from backend.virtual_lab import VirtualLabService, VirtualPhysicsRequest
from backend.virtual_lab_runs import VirtualLabRunStore


def test_r5_pure_physics_archive_download_cold_replay_and_tamper_rejection(
    tmp_path: Path, monkeypatch
) -> None:
    root = Path(__file__).resolve().parents[1]
    runs = tmp_path / "runs"
    svc = VirtualLabService(root, runs)
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)

    # 1. Instrument-free pure-physics synthesis with save_artifacts=True
    r_syn = client.post(
        "/api/scene-lab/virtual/synthesize",
        json={
            "species_mode": "n2_sps",
            "source_min_nm": 333.0,
            "source_max_nm": 342.0,
            "n2_rotational_temperature_K": 680.0,
            "save_artifacts": True,
        },
    )
    assert r_syn.status_code == 200, r_syn.text
    syn = r_syn.json()
    run_id = syn["run_id"]
    assert run_id is not None and len(run_id) == 12
    artifacts = syn["artifacts"]
    assert set(artifacts) == {"request.json", "result.json", "manifest.json", "receipt.json"}

    # 2. Verify downloaded artifacts bind pure-physics identity & zero instrument fields
    manifest = client.get(artifacts["manifest.json"]).json()
    result = client.get(artifacts["result.json"]).json()
    receipt = client.get(artifacts["receipt.json"]).json()
    assert manifest["run_mode"] == "pure_physical_source"
    assert result["run_mode"] == "pure_physical_source"
    assert receipt["status"] == "completed"
    assert manifest["identities"]["five_part_identity"]["instrument_observation_sha256"] is None
    assert (
        len(result["spectra"]["intrinsic"]["wavelength_m"]) == syn["spectrum"]["full_point_count"]
    )

    # 3. Cold-cache deterministic replay on a fresh service instance
    monkeypatch.setattr(
        "backend.routers.scene_lab.virtual_lab_service",
        VirtualLabService(root, runs),
    )
    r_rep = client.post(f"/api/scene-lab/virtual/runs/{run_id}/replay")
    assert r_rep.status_code == 200, r_rep.text
    rep = r_rep.json()
    assert rep["run_mode"] == "pure_physical_source"
    assert rep["replay_matched"] is True
    assert rep["five_part_identity_matched"] is True
    assert rep["replayed_spectrum_sha256"] == syn["spectrum_sha256"]
    assert rep["archived_observation_sha256"] is None

    # 4. Tampering result.json triggers 409 on both download and replay
    result_file = runs / "virtual_lab" / run_id / "output" / "result.json"
    result_file.write_text('{"tampered": true}', encoding="utf-8")
    assert client.get(artifacts["result.json"]).status_code == 409
    assert client.post(f"/api/scene-lab/virtual/runs/{run_id}/replay").status_code == 409


def test_r5_observed_run_cold_replay_endpoint(tmp_path: Path, monkeypatch) -> None:
    root = Path(__file__).resolve().parents[1]
    runs = tmp_path / "runs"
    svc = VirtualLabService(root, runs)
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)

    presets = client.get("/api/scene-lab/virtual/presets").json()["builtin_presets"]
    arr = next(p for p in presets if p["config_id"] == "array-standard-v08")
    r_obs = client.post(
        "/api/scene-lab/virtual/observe",
        json={
            "physics": {"species_mode": "n2_sps", "source_min_nm": 333.0, "source_max_nm": 342.0},
            "instrument_enabled": True,
            "instrument": {**arr, "band_min_nm": 334.0, "band_max_nm": 340.0},
            "random_seed": 77,
            "save_artifacts": True,
        },
    )
    assert r_obs.status_code == 200, r_obs.text
    obs = r_obs.json()
    run_id = obs["run_id"]

    monkeypatch.setattr(
        "backend.routers.scene_lab.virtual_lab_service",
        VirtualLabService(root, runs),
    )
    r_rep = client.post(f"/api/scene-lab/virtual/runs/{run_id}/replay")
    assert r_rep.status_code == 200, r_rep.text
    rep = r_rep.json()
    assert rep["run_mode"] == "virtual_observation"
    assert rep["replay_matched"] is True
    assert rep["five_part_identity_matched"] is True
    assert rep["replayed_observation_sha256"] == obs["observation_sha256"]


@pytest.mark.local_raw_data
@pytest.mark.parametrize("with_instrument", [False, True])
def test_pre_r8_archive_recovers_temperature_without_certifying_old_identity(
    tmp_path: Path, monkeypatch, with_instrument: bool,
) -> None:
    root = Path(__file__).resolve().parents[1]
    runs = tmp_path / "runs"
    service = VirtualLabService(root, runs)
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", service)
    if not service.presets().ar_i_available:
        pytest.skip("Ar I archive replay requires local NIST data")
    physics = VirtualPhysicsRequest(
        species_mode="ar_i", source_min_nm=744.0, source_max_nm=756.0, gas_temperature_K=1200.0,
    )
    stored = physics.model_dump(mode="json")
    spec = physics.resolve_scientific_spec().model_dump(mode="json")
    spectrum_sha256 = service.synthesize(physics).spectrum_sha256
    spec["radiation_structure"]["gas_temperature_K"] = None
    stored["scientific_spec"] = spec
    submitted: dict[str, object] = {"physics": stored}
    if with_instrument:
        instrument = next(
            config for config in service.presets().builtin_presets
            if config.config_id == "array-standard-v08"
        ).model_dump(mode="json")
        instrument.update(band_min_nm=747.0, band_max_nm=753.0)
        submitted["instrument"] = instrument
    else:
        submitted["run_mode"] = "pure_physical_source"
    run_id, artifacts = VirtualLabRunStore(runs / "virtual_lab").write(
        submitted=submitted, result={}, manifest={
            "identities": {"spectrum_sha256": spectrum_sha256},
        }, transient_spectra=None,
    )
    client = TestClient(app)
    before = client.get(artifacts["request.json"]).content
    response = client.post(f"/api/scene-lab/virtual/runs/{run_id}/replay")
    assert response.status_code == 200, response.text
    replay = response.json()
    assert replay["legacy_doppler_temperature_recovered"] is True
    assert replay["replayed_spectrum_sha256"] == spectrum_sha256
    assert replay["five_part_identity_matched"] is False
    assert replay["replay_matched"] is False
    assert client.get(artifacts["request.json"]).content == before


@pytest.mark.local_reports
@pytest.mark.local_raw_data
def test_r5_transient_replay_rejects_tampered_npz_archive(tmp_path: Path, monkeypatch) -> None:
    """REQ-3: replay_run must validate transient-spectra.npz digest and return 409 on tamper."""
    root = Path(__file__).resolve().parents[1]
    runs = tmp_path / "runs"
    svc = VirtualLabService(root, runs)
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)

    if not client.get("/api/scene-lab/virtual/presets").json()["m2_available"]:
        pytest.skip("local M2 source tables unavailable")

    r_syn = client.post(
        "/api/scene-lab/virtual/synthesize",
        json={
            "species_mode": "transient_ar_i",
            "source_min_nm": 748.0,
            "source_max_nm": 754.0,
            "transient": {
                "drive": {
                    "time_s": [0.0, 10e-6, 18e-6, 35e-6, 80e-6],
                    "electron_temperature_eV": [1.0, 1.0, 3.8, 1.0, 1.0],
                    "electron_density_m3": [1e14, 1e14, 5e17, 5e14, 1e14],
                    "neutral_argon_density_m3": 1e21,
                    "line_of_sight_m": 0.05,
                }
            },
            "save_artifacts": True,
        },
    )
    assert r_syn.status_code == 200, r_syn.text
    syn = r_syn.json()
    run_id = syn["run_id"]
    assert "transient-spectra.npz" in syn["artifacts"]

    # Cold replay succeeds before tampering
    monkeypatch.setattr(
        "backend.routers.scene_lab.virtual_lab_service",
        VirtualLabService(root, runs),
    )
    r_ok = client.post(f"/api/scene-lab/virtual/runs/{run_id}/replay")
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["replay_matched"] is True

    # Tamper transient-spectra.npz -> replay MUST fail closed with 409
    npz_file = runs / "virtual_lab" / run_id / "output" / "transient-spectra.npz"
    npz_file.write_bytes(b"corrupted-npz-bytes")
    assert client.post(f"/api/scene-lab/virtual/runs/{run_id}/replay").status_code == 409


def test_r5_replay_returns_422_for_schema_invalid_archived_request(
    tmp_path: Path, monkeypatch
) -> None:
    """Sug-3: schema-invalid archived request yields 422 rather than unhandled 500."""
    root = Path(__file__).resolve().parents[1]
    runs = tmp_path / "runs"
    svc = VirtualLabService(root, runs)
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)

    r_syn = client.post(
        "/api/scene-lab/virtual/synthesize",
        json={
            "species_mode": "n2_sps",
            "source_min_nm": 333.0,
            "source_max_nm": 342.0,
            "save_artifacts": True,
        },
    )
    assert r_syn.status_code == 200
    run_id = r_syn.json()["run_id"]
    run_dir = runs / "virtual_lab" / run_id
    req_path = run_dir / "request.json"
    manifest_path = run_dir / "output" / "manifest.json"
    receipt_path = run_dir / "output" / "receipt.json"

    # Rewrite request.json to schema-invalid physics & re-seal manifest/receipt cleanly
    req_path.write_text(
        json.dumps({"run_mode": "pure_physical_source", "physics": {"species_mode": "invalid"}}),
        encoding="utf-8",
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["request_sha256"] = file_sha256(req_path)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    receipt.pop("content_sha256", None)
    receipt["manifest_sha256"] = file_sha256(manifest_path)
    receipt["content_sha256"] = _digest(receipt)
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

    r_bad = client.post(f"/api/scene-lab/virtual/runs/{run_id}/replay")
    assert r_bad.status_code == 422
