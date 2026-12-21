"""V0.13-A synthetic coupled-CR workbench REST/CLI/archive tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import workbench_cli
from backend.coupled_cr_workbench import CoupledCRWorkbenchService
from backend.main import app
from backend.routers import scene_lab
from scripts.check_architecture_compliance import REQUIRED_BINDINGS


def _client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    service = CoupledCRWorkbenchService(tmp_path / "coupled_cr")
    monkeypatch.setattr(scene_lab, "coupled_cr_service", service)
    monkeypatch.setattr(workbench_cli, "coupled_cr_service", service)
    return TestClient(app)


def test_coupled_cr_status_simulate_transient_and_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client(tmp_path, monkeypatch)
    status = client.get("/api/scene-lab/virtual/coupled-cr/status")
    assert status.status_code == 200, status.text
    payload = status.json()
    assert payload["synthetic_test_only"] is True
    assert payload["evidence_level"] == "E3"
    assert payload["experimental_validation"] is False
    assert payload["production_model_release"] == "not_released"
    assert payload["coupled_cr_readiness"] == "blocked"
    assert payload["real_kinetics_data_admitted"] is False
    capability = payload["capability"]
    assert capability["capability_id"] == "synthetic_coupled_cr_two_line_three_level"
    assert "electron_temperature_eV" in capability["parameter_consumption"]
    assert capability["parameter_consumption"]["instrument_exposure_s"]["supported_modes"] == [
        "steady",
    ]

    steady = client.post("/api/scene-lab/virtual/coupled-cr/simulate", json={})
    assert steady.status_code == 200, steady.text
    steady_payload = steady.json()
    assert steady_payload["mode"] == "steady"
    assert len(steady_payload["expected_counts"]) == 32
    assert len(steady_payload["pixel_centers_nm"]) == 32
    assert steady_payload["spec_identity_sha256"].startswith("sha256:")
    assert steady_payload["evidence_level"] == "E3"
    assert steady_payload["experimental_validation"] is False

    transient = client.post(
        "/api/scene-lab/virtual/coupled-cr/simulate",
        json={
            "mode": "transient",
            "electron_temperature_eV": 2.4,
            "electron_density_m3": 1.0e17,
            "exposure_start_s": 0.0,
            "exposure_end_s": 0.2,
            "noisy_seed": 7,
        },
    )
    assert transient.status_code == 200, transient.text
    transient_payload = transient.json()
    assert transient_payload["mode"] == "transient"
    assert transient_payload["state_ids"] == ["g", "e1", "e2"]
    assert len(transient_payload["populations_m3"]) == len(
        transient_payload["sample_times_s"]
    )
    assert transient_payload["populations_m3"][0][0] == pytest.approx(1.0e18)

    bad_window = client.post(
        "/api/scene-lab/virtual/coupled-cr/simulate",
        json={
            "mode": "transient", "pulse_duration_s": 0.2, "afterglow_duration_s": 0.3,
            "exposure_start_s": 0.0, "exposure_end_s": 1.0,
        },
    )
    assert bad_window.status_code == 422
    bad_density = client.post(
        "/api/scene-lab/virtual/coupled-cr/simulate",
        json={"electron_density_m3": -1.0},
    )
    assert bad_density.status_code == 422
    for transient_only in (
        {"initial_population_scale": 5.0},
        {"pulse_duration_s": 2.0},
        {"afterglow_duration_s": 3.0},
        {"exposure_start_s": 0.1, "exposure_end_s": 0.4},
    ):
        rejected = client.post(
            "/api/scene-lab/virtual/coupled-cr/simulate",
            json={"mode": "steady", **transient_only},
        )
        assert rejected.status_code == 422, rejected.text
    rejected_sensitivity = client.post(
        "/api/scene-lab/virtual/coupled-cr/sensitivity",
        json={"mode": "steady", "pulse_duration_s": 2.0},
    )
    assert rejected_sensitivity.status_code == 422


def test_coupled_cr_scan_sensitivity_and_joint_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client(tmp_path, monkeypatch)
    scan = client.post(
        "/api/scene-lab/virtual/coupled-cr/scan",
        json={
            "mode": "steady", "axis": "electron_temperature_eV",
            "values": [0.5, 2.2, 2.4],
        },
    )
    assert scan.status_code == 200, scan.text
    scan_payload = scan.json()
    assert scan_payload["success_mask"] == [False, True, True]
    assert scan_payload["failure_reasons"][0] is not None
    assert scan_payload["dataset_id"].startswith("sha256:")
    assert len(scan_payload["expected_counts"]) == 3
    assert scan_payload["lineage"]["experiment_identity_sha256"].startswith("sha256:")
    bad_scan = client.post(
        "/api/scene-lab/virtual/coupled-cr/scan",
        json={
            "mode": "steady", "axis": "pulse_duration_s", "values": [0.1, 0.2],
        },
    )
    assert bad_scan.status_code == 422

    sensitivity = client.post(
        "/api/scene-lab/virtual/coupled-cr/sensitivity",
        json={"observation_noise_std_counts": 50.0, "band_count": 4},
    )
    assert sensitivity.status_code == 200, sensitivity.text
    sens_payload = sensitivity.json()
    assert sens_payload["parameter_names"] == ["electron_temperature_eV", "electron_density_m3"]
    assert sens_payload["is_data_locally_full_rank"] is True
    assert sens_payload["effective_rank"] == 2
    assert sens_payload["condition_number_finite"] is True
    assert sens_payload["line_coverage_status"] == ["covered", "covered"]
    assert sens_payload["observation_noise_status"] == "quantified_synthetic"
    assert sens_payload["uncertainty_sources"]["atomic_data_uncertainty"]["status"] == "unknown"
    unknown = client.post("/api/scene-lab/virtual/coupled-cr/sensitivity", json={})
    assert unknown.status_code == 200, unknown.text
    unknown_payload = unknown.json()
    assert unknown_payload["observation_noise_status"] == "unknown_unit_weight"
    assert (
        unknown_payload["uncertainty_sources"]["observation_statistical_noise"]["status"]
        == "unknown"
    )

    joint = client.post(
        "/api/scene-lab/virtual/coupled-cr/joint",
        json={"joint_kind": "multiwindow", "max_evaluations": 160},
    )
    assert joint.status_code == 200, joint.text
    joint_payload = joint.json()
    assert joint_payload["joint_kind"] == "multiwindow"
    assert joint_payload["collection_sha256"].startswith("sha256:")
    assert joint_payload["evidence_level"] == "E3"
    assert "member-a" in joint_payload["singles"] and "member-b" in joint_payload["singles"]
    assert joint_payload["joint"]["estimated_physical"] is not None
    assert joint_payload["rank_summary"]["joint"]["is_data_locally_full_rank"] is True
    assert joint_payload["temporal_overlap_caveat"] == ""

    multiband = client.post(
        "/api/scene-lab/virtual/coupled-cr/joint",
        json={"joint_kind": "multiband", "max_evaluations": 160},
    )
    assert multiband.status_code == 200, multiband.text
    band_payload = multiband.json()
    assert band_payload["joint_kind"] == "multiband"
    assert band_payload["joint"]["is_data_locally_full_rank"] is True
    assert band_payload["joint"]["accepted"] is True


def test_coupled_cr_archive_query_replay_cli_and_tamper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client(tmp_path, monkeypatch)
    saved = client.post(
        "/api/scene-lab/virtual/coupled-cr/simulate",
        json={"mode": "steady", "electron_temperature_eV": 2.25, "save_artifact": True},
    )
    assert saved.status_code == 200, saved.text
    saved_payload = saved.json()
    run_id = saved_payload["run_id"]
    assert run_id is not None and len(run_id) == 12

    runs = client.get("/api/scene-lab/virtual/coupled-cr/runs")
    assert runs.status_code == 200, runs.text
    listed = runs.json()
    assert any(item["run_id"] == run_id and item["kind"] == "simulate" for item in listed["runs"])
    assert listed["root_relative_path"].endswith("coupled_cr") or (
        "coupled_cr" in listed["root_relative_path"]
    )

    detail = client.get(f"/api/scene-lab/virtual/coupled-cr/runs/{run_id}")
    assert detail.status_code == 200, detail.text
    detail_payload = detail.json()
    assert detail_payload["manifest"]["run_id"] == run_id
    assert detail_payload["manifest"]["schema_version"] == "1.1.0"
    assert detail_payload["manifest"]["status"] == "synthetic_workbench_only"
    assert (
        detail_payload["manifest"]["capability_id"]
        == "synthetic_coupled_cr_two_line_three_level"
    )
    assert (
        detail_payload["manifest"]["run_identity_schema"]
        == "coupled-cr-experiment-identity/1.1.0"
    )
    assert detail_payload["manifest"]["result_contract"] == "coupled-cr-workbench/1.1.0"
    assert detail_payload["result"]["pixel_centers_nm"] == saved_payload["pixel_centers_nm"]

    replay = client.post(f"/api/scene-lab/virtual/coupled-cr/runs/{run_id}/replay")
    assert replay.status_code == 200, replay.text
    replay_payload = replay.json()
    assert replay_payload["replay_matched"] is True
    assert replay_payload["archived_result_sha256"] == replay_payload["replayed_result_sha256"]

    saved_scan = client.post(
        "/api/scene-lab/virtual/coupled-cr/scan",
        json={
            "mode": "steady", "axis": "electron_temperature_eV",
            "values": [2.0, 2.2], "save_artifact": True,
        },
    )
    assert saved_scan.status_code == 200, saved_scan.text
    scan_run_id = saved_scan.json()["run_id"]
    scan_replay = client.post(
        f"/api/scene-lab/virtual/coupled-cr/runs/{scan_run_id}/replay",
    )
    assert scan_replay.status_code == 200, scan_replay.text
    assert scan_replay.json()["replay_matched"] is True

    # Legacy scan archives hashed elapsed_s directly remain readable and replayable.
    scan_dir = tmp_path / "coupled_cr" / scan_run_id
    legacy_result = json.loads((scan_dir / "result.json").read_text(encoding="utf-8"))
    legacy_payload = {**legacy_result, "run_id": None}
    legacy_digest = "sha256:" + __import__("hashlib").sha256(
        json.dumps(
            legacy_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()
    manifest_path = scan_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["result_sha256"] = legacy_digest
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    legacy_detail = client.get(f"/api/scene-lab/virtual/coupled-cr/runs/{scan_run_id}")
    assert legacy_detail.status_code == 200, legacy_detail.text
    legacy_replay = client.post(
        f"/api/scene-lab/virtual/coupled-cr/runs/{scan_run_id}/replay",
    )
    assert legacy_replay.status_code == 200, legacy_replay.text
    assert legacy_replay.json()["replay_matched"] is True

    # CLI executes the same authoritative service for simulation and replay.
    request_file = tmp_path / "simulate.json"
    request_file.write_text(
        json.dumps({"mode": "steady", "electron_temperature_eV": 2.25}),
        encoding="utf-8",
    )
    cli_result = workbench_cli.execute("coupled-cr-simulate", request_file)
    assert cli_result.model_dump(mode="json")["spec_identity_sha256"] == (
        saved_payload["spec_identity_sha256"]
    )
    cli_replay = workbench_cli.execute("coupled-cr-replay", run_id)
    assert cli_replay.model_dump(mode="json")["replay_matched"] is True

    # Scan sensitivity/joint CLI commands are registered with REST bindings.
    for command in (
        "coupled-cr-simulate", "coupled-cr-scan", "coupled-cr-sensitivity",
        "coupled-cr-joint", "coupled-cr-replay",
    ):
        assert command in REQUIRED_BINDINGS
        assert command in workbench_cli.CLI_COMMANDS

    missing = client.get("/api/scene-lab/virtual/coupled-cr/runs/000000000000")
    assert missing.status_code == 404
    invalid = client.get("/api/scene-lab/virtual/coupled-cr/runs/not-a-run-id")
    assert invalid.status_code == 422

    # Archive tampering is rejected by query/replay validators.
    result_path = tmp_path / "coupled_cr" / run_id / "result.json"
    result_payload = json.loads(result_path.read_text(encoding="utf-8"))
    result_payload["expected_counts"][0] += 1.0
    result_path.write_text(json.dumps(result_payload), encoding="utf-8")
    tampered_detail = client.get(f"/api/scene-lab/virtual/coupled-cr/runs/{run_id}")
    assert tampered_detail.status_code == 409
    tampered_replay = client.post(f"/api/scene-lab/virtual/coupled-cr/runs/{run_id}/replay")
    assert tampered_replay.status_code == 409


def test_coupled_cr_archive_file_path_json_and_link_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import os
    import subprocess

    client = _client(tmp_path, monkeypatch)
    saved = client.post(
        "/api/scene-lab/virtual/coupled-cr/simulate",
        json={"mode": "steady", "save_artifact": True},
    )
    assert saved.status_code == 200, saved.text
    run_id = saved.json()["run_id"]
    run_dir = tmp_path / "coupled_cr" / run_id
    originals = {
        name: (run_dir / name).read_bytes()
        for name in ("manifest.json", "request.json", "result.json")
    }

    # Missing manifest/request/result each blocks query and replay.
    for name, payload in originals.items():
        path = run_dir / name
        path.unlink()
        assert client.get(f"/api/scene-lab/virtual/coupled-cr/runs/{run_id}").status_code == 409
        assert client.post(
            f"/api/scene-lab/virtual/coupled-cr/runs/{run_id}/replay",
        ).status_code == 409
        path.write_bytes(payload)

    # Malformed JSON, non-object JSON and non-regular file types are rejected per file.
    for name, payload in originals.items():
        path = run_dir / name
        for content in (
            b"{malformed", b"[]", b"null", b"123",
            b'{"bad": NaN}', b'{"bad": Infinity}',
        ):
            path.write_bytes(content)
            assert client.get(
                f"/api/scene-lab/virtual/coupled-cr/runs/{run_id}",
            ).status_code == 409
            assert client.post(
                f"/api/scene-lab/virtual/coupled-cr/runs/{run_id}/replay",
            ).status_code == 409
        path.unlink()
        path.mkdir()
        assert client.get(f"/api/scene-lab/virtual/coupled-cr/runs/{run_id}").status_code == 409
        path.rmdir()
        path.write_bytes(payload)

    # Symlink/junction file links are rejected when the host permits creating them.
    outside_file = tmp_path / "outside-manifest.json"
    outside_file.write_bytes(originals["manifest.json"])
    manifest_path = run_dir / "manifest.json"
    link_created = False
    try:
        manifest_path.unlink()
        try:
            os.symlink(outside_file, manifest_path)
            link_created = True
        except (OSError, NotImplementedError):
            outside_dir = tmp_path / "outside-link-target"
            outside_dir.mkdir(exist_ok=True)
            (outside_dir / "manifest.json").write_bytes(originals["manifest.json"])
            result = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(manifest_path), str(outside_dir)],
                capture_output=True, text=True, check=False,
            )
            link_created = result.returncode == 0 and manifest_path.exists()
        if link_created:
            assert client.get(
                f"/api/scene-lab/virtual/coupled-cr/runs/{run_id}",
            ).status_code == 409
            assert client.post(
                f"/api/scene-lab/virtual/coupled-cr/runs/{run_id}/replay",
            ).status_code == 409
    finally:
        if manifest_path.is_symlink() or (
            hasattr(manifest_path, "is_junction") and manifest_path.is_junction()
        ):
            manifest_path.rmdir() if manifest_path.is_dir() else manifest_path.unlink()
        elif manifest_path.exists():
            if manifest_path.is_dir():
                manifest_path.rmdir()
            else:
                manifest_path.unlink()
        manifest_path.write_bytes(originals["manifest.json"])

    # list_runs skips corrupt/non-object manifests instead of crashing.
    (run_dir / "manifest.json").write_bytes(b"[]")
    listed = client.get("/api/scene-lab/virtual/coupled-cr/runs")
    assert listed.status_code == 200
    assert listed.json()["runs"] == []
    (run_dir / "manifest.json").write_bytes(originals["manifest.json"])
    restored = client.get("/api/scene-lab/virtual/coupled-cr/runs")
    assert any(item["run_id"] == run_id for item in restored.json()["runs"])
