"""Tests for the read-only EXP-AR-v1.0.0 experimental data interface endpoints."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from arspectwin.atomic import file_sha256
from backend import experiment_interface
from backend.main import create_app
from backend.routers import experiment as experiment_router


def _bind_service(
    monkeypatch: pytest.MonkeyPatch, svc: experiment_interface.ExperimentInterfaceService
) -> TestClient:
    monkeypatch.setattr(experiment_interface, "service", svc)
    monkeypatch.setattr(experiment_router, "service", svc)
    return TestClient(create_app())


def test_experiment_status_reports_preserved_contract_and_no_abs_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty_cal = tmp_path / "calibration"
    empty_cal.mkdir()
    (empty_cal / ".gitkeep").write_text("", encoding="utf-8")
    svc = experiment_interface.ExperimentInterfaceService(calibration_dir=empty_cal)
    client = _bind_service(monkeypatch, svc)

    res = client.get("/api/experiment/status")
    assert res.status_code == 200
    body = res.json()
    assert body["protocol_id"] == "EXP-AR-v1.0.0"
    assert body["interface_preserved"] is True
    assert body["experimental_data_present"] is False
    assert body["readiness_status"] == "awaiting_experimental_data"
    assert body["calibration_file_count"] == 0
    assert len(body["required_calibration_roles"]) == 5
    assert len(body["role_schemas"]) == 6
    assert ":\\" not in body["calibration_request_path"]
    assert ":\\" not in body["preprocessing_path"]


def test_experiment_inspect_intake_rejects_traversal_and_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    svc = experiment_interface.ExperimentInterfaceService()
    client = _bind_service(monkeypatch, svc)

    assert (
        client.post(
            "/api/experiment/inspect-intake",
            json={"manifest_path": "../outside.yaml", "data_root": "data/calibration"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/experiment/inspect-intake",
            json={"manifest_path": "C:\\Windows\\win.ini", "data_root": "data/calibration"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/experiment/inspect-intake",
            json={
                "manifest_path": "data/calibration/missing.yaml",
                "data_root": "data/calibration",
            },
        ).status_code
        == 409
    )


def test_experiment_inspect_intake_validates_complete_synthetic_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw_root = tmp_path / "exp_raw"
    raw_root.mkdir()

    def write_csv(name: str, content: str) -> tuple[str, str]:
        path = raw_root / name
        path.write_text(content, encoding="utf-8", newline="\n")
        return name, file_sha256(path)

    spec_rel, spec_sha = write_csv("sample.csv", "pixel_index,counts\n0,100.0\n1,120.0\n")
    dark_rel, dark_sha = write_csv("dark.csv", "pixel_index,counts\n0,2.0\n1,2.0\n")
    wl_rel, wl_sha = write_csv(
        "wavelength.csv",
        "pixel_index,wavelength_m,wavelength_standard_uncertainty_m\n"
        "0,7.50e-7,1.0e-11\n1,7.51e-7,1.0e-11\n",
    )
    ilsf_rel, ilsf_sha = write_csv(
        "ilsf.csv",
        "wavelength_m,ilsf_fwhm_m,ilsf_lorentz_fraction\n"
        "7.40e-7,5.0e-10,0.0\n7.60e-7,5.0e-10,0.0\n",
    )
    resp_rel, resp_sha = write_csv(
        "response.csv",
        "wavelength_m,relative_response,relative_standard_uncertainty\n"
        "7.40e-7,1.0,0.02\n7.60e-7,1.0,0.02\n",
    )

    manifest = tmp_path / "intake.yaml"
    manifest.write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.0.0",
                "intake_id": "test-exp-intake-v1",
                "experiment_protocol_id": "EXP-AR-v1.0.0",
                "instrument_id": "bench-spectrometer-test",
                "human_review": {
                    "status": "pending",
                    "reviewer": None,
                    "reviewed_at": None,
                    "notes": ["dry-run contract check"],
                },
                "files": [
                    {
                        "file_id": "f-sample",
                        "role": "sample_spectrum",
                        "relative_path": spec_rel,
                        "sha256": spec_sha,
                        "source_name": "lab-test",
                        "source_version": "1.0",
                        "access_date": "2026-12-06",
                        "license_status": "unknown",
                        "columns": ["pixel_index", "counts"],
                        "units": {"pixel_index": "dimensionless", "counts": "count"},
                    },
                    {
                        "file_id": "f-dark",
                        "role": "dark_spectrum",
                        "relative_path": dark_rel,
                        "sha256": dark_sha,
                        "source_name": "lab-test",
                        "source_version": "1.0",
                        "access_date": "2026-12-06",
                        "license_status": "unknown",
                        "columns": ["pixel_index", "counts"],
                        "units": {"pixel_index": "dimensionless", "counts": "count"},
                    },
                    {
                        "file_id": "f-wl",
                        "role": "wavelength_calibration",
                        "relative_path": wl_rel,
                        "sha256": wl_sha,
                        "source_name": "lab-test",
                        "source_version": "1.0",
                        "access_date": "2026-12-06",
                        "license_status": "unknown",
                        "columns": [
                            "pixel_index",
                            "wavelength_m",
                            "wavelength_standard_uncertainty_m",
                        ],
                        "units": {
                            "pixel_index": "dimensionless",
                            "wavelength_m": "m",
                            "wavelength_standard_uncertainty_m": "m",
                        },
                    },
                    {
                        "file_id": "f-ilsf",
                        "role": "ilsf_calibration",
                        "relative_path": ilsf_rel,
                        "sha256": ilsf_sha,
                        "source_name": "lab-test",
                        "source_version": "1.0",
                        "access_date": "2026-12-06",
                        "license_status": "unknown",
                        "columns": ["wavelength_m", "ilsf_fwhm_m", "ilsf_lorentz_fraction"],
                        "units": {
                            "wavelength_m": "m",
                            "ilsf_fwhm_m": "m",
                            "ilsf_lorentz_fraction": "dimensionless",
                        },
                    },
                    {
                        "file_id": "f-resp",
                        "role": "relative_response_calibration",
                        "relative_path": resp_rel,
                        "sha256": resp_sha,
                        "source_name": "lab-test",
                        "source_version": "1.0",
                        "access_date": "2026-12-06",
                        "license_status": "unknown",
                        "columns": [
                            "wavelength_m",
                            "relative_response",
                            "relative_standard_uncertainty",
                        ],
                        "units": {
                            "wavelength_m": "m",
                            "relative_response": "dimensionless",
                            "relative_standard_uncertainty": "dimensionless",
                        },
                    },
                ],
                "calibration_bundles": [
                    {
                        "calibration_id": "cal-1",
                        "wavelength_file_id": "f-wl",
                        "ilsf_file_id": "f-ilsf",
                        "relative_response_file_id": "f-resp",
                        "wavelength_medium": "air",
                    }
                ],
                "measurements": [
                    {
                        "measurement_id": "m-1",
                        "condition_id": "cond-1",
                        "replicate_id": "rep-1",
                        "acquired_at": "2026-12-06T12:00:00+08:00",
                        "dataset_role": "development",
                        "spectrum_file_id": "f-sample",
                        "dark_file_id": "f-dark",
                        "calibration_id": "cal-1",
                        "pressure_Pa": 100.0,
                        "exposure_s": 0.1,
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    svc = experiment_interface.ExperimentInterfaceService(project_root=tmp_path)
    client = _bind_service(monkeypatch, svc)

    res = client.post(
        "/api/experiment/inspect-intake",
        json={"manifest_path": "intake.yaml", "data_root": "exp_raw"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "ready_for_human_review"
    assert body["human_review_status"] == "pending"
    assert body["verified_file_count"] == 5
    assert body["failed_file_count"] == 0
    assert body["machine_valid_measurement_count"] == 1
    assert ":\\" not in body["manifest_path"]
    assert ":\\" not in body["data_root"]
