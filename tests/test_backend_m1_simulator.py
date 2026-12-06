"""Tests for the M1 public-DB + configurable-instrument simulator backend."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from backend import m1_simulator
from backend.main import create_app
from backend.routers import m1_simulator as m1_simulator_router


def _write_minimal_fixture(root: Path) -> tuple[Path, Path]:
    snapshot = root / "synthetic-atomic.yaml"
    snapshot.write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.0.0",
                "snapshot_id": "synthetic-ar-i-fixture-v1",
                "sources": [
                    {
                        "source_id": "fixture-nist",
                        "source_version": "1.0-fixture",
                        "access_date": "2026-12-06",
                        "source_hash": "sha256:" + "0" * 64,
                        "license_status": "unknown",
                    }
                ],
                "levels": [
                    {
                        "level_id": "ArI_1s2",
                        "species": "Ar I",
                        "display_name": "1s2",
                        "configuration": "3p5(2P*1/2)4s",
                        "term": "2[1/2]*",
                        "j_value": "1",
                        "energy_eV": 11.8280711,
                        "degeneracy": 3,
                        "source_id": "fixture-nist",
                    },
                    {
                        "level_id": "ArI_2p1",
                        "species": "Ar I",
                        "display_name": "2p1",
                        "configuration": "3p5(2P*1/2)4p",
                        "term": "2[1/2]",
                        "j_value": "0",
                        "energy_eV": 13.4798868,
                        "degeneracy": 1,
                        "source_id": "fixture-nist",
                    },
                    {
                        "level_id": "ArI_2p2",
                        "species": "Ar I",
                        "display_name": "2p2",
                        "configuration": "3p5(2P*1/2)4p",
                        "term": "2[1/2]",
                        "j_value": "1",
                        "energy_eV": 13.3278570,
                        "degeneracy": 3,
                        "source_id": "fixture-nist",
                    },
                ],
                "transitions": [
                    {
                        "transition_id": "ArI_750_fixture",
                        "upper_level_id": "ArI_2p1",
                        "lower_level_id": "ArI_1s2",
                        "wavelength_nm": 750.3869,
                        "wavelength_medium": "air",
                        "wavelength_kind": "observed",
                        "observed_wavelength_nm": 750.3869,
                        "einstein_a_s": 4.45e7,
                        "source_id": "fixture-nist",
                    },
                    {
                        "transition_id": "ArI_826_fixture",
                        "upper_level_id": "ArI_2p2",
                        "lower_level_id": "ArI_1s2",
                        "wavelength_nm": 826.4522,
                        "wavelength_medium": "air",
                        "wavelength_kind": "observed",
                        "observed_wavelength_nm": 826.4522,
                        "einstein_a_s": 1.53e7,
                        "source_id": "fixture-nist",
                    },
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    selection = root / "synthetic-selection.yaml"
    selection.write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.0.0",
                "selection_id": "synthetic-2-line-v1",
                "source_snapshot_id": "synthetic-ar-i-fixture-v1",
                "review_status": "synthetic_test_only",
                "nominal_ilsf_fwhm_nm": 0.5,
                "minimum_separation_fwhm": 2.0,
                "lines": [
                    {
                        "observed_wavelength_nm": 750.3869,
                        "role": "primary_upper_level",
                        "rationale": "fixture line 1",
                    },
                    {
                        "observed_wavelength_nm": 826.4522,
                        "role": "primary_upper_level",
                        "rationale": "fixture line 2",
                    },
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    return snapshot, selection


def _bind_service(
    monkeypatch: pytest.MonkeyPatch, svc: m1_simulator.M1SimulatorService
) -> TestClient:
    monkeypatch.setattr(m1_simulator, "service", svc)
    monkeypatch.setattr(m1_simulator_router, "service", svc)
    return TestClient(create_app())


def test_simulator_blocked_when_atomic_snapshot_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = m1_simulator.PROJECT_ROOT / "data" / "processed" / "absent-atomic-snapshot.yaml"
    assert not missing.exists()
    svc = m1_simulator.M1SimulatorService(atomic_snapshot=missing, runs_root=tmp_path / "runs")
    client = _bind_service(monkeypatch, svc)

    status = client.get("/api/m1/simulator/status")
    assert status.status_code == 200
    payload = status.json()
    assert payload["available"] is False
    assert payload["experimental_interface_preserved"] is True
    assert payload["experimental_intake_contract"] == "EXP-AR-v1.0.0"
    assert payload["missing"] == ["data/processed/absent-atomic-snapshot.yaml"]
    assert ":" not in payload["atomic_snapshot"]
    message = payload["message"] or ""
    assert str(m1_simulator.PROJECT_ROOT) not in message
    assert ":\\" not in message
    assert ":/" not in message

    assert client.get("/api/m1/simulator/catalog").status_code == 409
    assert client.post("/api/m1/simulator/run", json={}).status_code == 409


def test_simulator_end_to_end_with_instrument_overrides_and_tamper_detection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot, selection = _write_minimal_fixture(tmp_path)
    svc = m1_simulator.M1SimulatorService(
        atomic_snapshot=snapshot,
        line_selection=selection,
        runs_root=tmp_path / "runs",
    )
    client = _bind_service(monkeypatch, svc)

    status = client.get("/api/m1/simulator/status")
    assert status.status_code == 200
    assert status.json()["available"] is True

    catalog = client.get("/api/m1/simulator/catalog")
    assert catalog.status_code == 200
    cat_body = catalog.json()
    assert cat_body["simulation_assumption_only"] is True
    assert cat_body["experimental_validation"] is False
    assert cat_body["selected_line_count"] == 2
    assert cat_body["instrument_presets"][0]["preset_id"] == "generic_silicon_oes_v1"

    run_res = client.post(
        "/api/m1/simulator/run",
        json={
            "instrument_preset": "generic_silicon_oes_v1",
            "instrument_overrides": {
                "model_id": "custom-lab-array-v0",
                "wavelength_min_nm": 650.0,
                "wavelength_max_nm": 950.0,
                "pixel_count": 256,
                "ilsf_fwhm_nm": 0.25,
                "ilsf_lorentz_fraction": 0.1,
                "exposure_s": 0.2,
            },
            "excitation_temperature_eV": 1.6,
            "total_upper_column_density_m2": 2.0e10,
            "intrinsic_gaussian_sigma_pm": 25.0,
            "intrinsic_lorentz_hwhm_pm": 0.0,
            "plot_wavelength_min_nm": 680.0,
            "plot_wavelength_max_nm": 900.0,
            "source_grid_points": 12001,
            "enable_grid_convergence": False,
        },
    )
    assert run_res.status_code == 200, run_res.text
    body = run_res.json()
    run_id = body["run_id"]
    assert re.fullmatch(r"[0-9a-f]{12}", run_id)
    assert body["status"] == "validated"
    assert body["simulation_assumption_only"] is True
    assert body["experimental_validation"] is False
    assert body["instrument_model_id"] == "custom-lab-array-v0"
    assert body["pixel_count"] == 256
    assert len(body["lines"]) == 2
    assert len(body["upper_levels"]) == 2
    assert sum(line["relative_radiance_fraction"] for line in body["lines"]) == pytest.approx(1.0)
    assert body["manifest_sha256"].startswith("sha256:")
    assert body["arrays_sha256"].startswith("sha256:")

    # Independent re-validation passes before tampering.
    val_res = client.post(f"/api/m1/simulator/runs/{run_id}/validate")
    assert val_res.status_code == 200
    assert val_res.json()["status"] == "valid"
    assert val_res.json()["manifest_sha256"] == body["manifest_sha256"]

    # Saved artifacts are downloadable and preserve simulation_assumption_only.
    manifest_dl = client.get(
        f"/api/m1/simulator/runs/{run_id}/artifacts/spectrum-preview.manifest.json"
    )
    assert manifest_dl.status_code == 200
    assert json.loads(manifest_dl.text)["status"] == "simulation_assumptions_only"

    inst_dl = client.get(f"/api/m1/simulator/runs/{run_id}/artifacts/instrument-config.yaml")
    assert inst_dl.status_code == 200
    saved_inst = yaml.safe_load(inst_dl.text)
    assert saved_inst["exposure_s"] == pytest.approx(0.2)
    assert saved_inst["simulation_assumption_only"] is True

    # Tampering with saved arrays must fail validation.
    npz_path = tmp_path / "runs" / run_id / "output" / "spectrum-preview.npz"
    npz_path.write_bytes(npz_path.read_bytes() + b"tamper")
    tampered = client.post(f"/api/m1/simulator/runs/{run_id}/validate")
    assert tampered.status_code == 409


def test_simulator_rejects_invalid_requests_and_path_traversal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot, selection = _write_minimal_fixture(tmp_path)
    svc = m1_simulator.M1SimulatorService(
        atomic_snapshot=snapshot,
        line_selection=selection,
        runs_root=tmp_path / "runs",
    )
    client = _bind_service(monkeypatch, svc)

    assert (
        client.post(
            "/api/m1/simulator/run",
            json={"instrument_preset": "../generic_silicon_oes_v1"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/m1/simulator/run",
            json={
                "instrument_preset": "generic_silicon_oes_v1",
                "instrument_overrides": {"wavelength_min_nm": 700.0, "wavelength_max_nm": 900.0},
                "plot_wavelength_min_nm": 650.0,
                "plot_wavelength_max_nm": 950.0,
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/m1/simulator/run",
            json={
                "instrument_preset": "generic_silicon_oes_v1",
                "instrument_overrides": {"ilsf_wavelength_nm": [650.0, 950.0]},
            },
        ).status_code
        == 422
    )
    assert client.post("/api/m1/simulator/runs/not-valid-id/validate").status_code == 422
    assert (
        client.get(
            "/api/m1/simulator/runs/not-valid-id/artifacts/spectrum-preview.manifest.json"
        ).status_code
        == 422
    )
    assert client.get("/api/m1/simulator/runs/0123456789ab/artifacts/secret.txt").status_code == 404


@pytest.mark.local_processed_data
def test_simulator_runs_on_local_nist_atomic_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = m1_simulator.M1SimulatorService(runs_root=tmp_path / "runs")
    client = _bind_service(monkeypatch, svc)

    status = client.get("/api/m1/simulator/status")
    assert status.status_code == 200
    assert status.json()["available"] is True

    catalog = client.get("/api/m1/simulator/catalog")
    assert catalog.status_code == 200
    cat = catalog.json()
    assert cat["species"] == "Ar I"
    assert cat["selected_line_count"] == 12
    assert len(cat["instrument_presets"]) >= 1

    run_res = client.post(
        "/api/m1/simulator/run",
        json={
            "instrument_preset": "generic_silicon_oes_v1",
            "excitation_temperature_eV": 1.5,
            "total_upper_column_density_m2": 1.0e10,
            "intrinsic_gaussian_sigma_pm": 20.0,
            "intrinsic_lorentz_hwhm_pm": 0.0,
            "plot_wavelength_min_nm": 650.0,
            "plot_wavelength_max_nm": 950.0,
            "source_grid_points": 45001,
            "enable_grid_convergence": True,
        },
    )
    assert run_res.status_code == 200, run_res.text
    body = run_res.json()
    assert body["selected_line_count"] == 12
    assert len(body["lines"]) == 12
    assert len(body["upper_levels"]) == 10
    assert body["grid_convergence"]["status"] == "converged"
    assert body["peak_detector_counts"] > 0.0
