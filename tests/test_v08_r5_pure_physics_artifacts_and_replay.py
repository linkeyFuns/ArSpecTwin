"""V0.8-R5 acceptance tests (G-R5): instrument-free pure-physics persistence and cold replay."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.virtual_lab import VirtualLabService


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
