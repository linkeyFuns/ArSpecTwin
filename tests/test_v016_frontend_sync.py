"""V0.16 frontend-sync backend tests: species recovery and read-only research endpoints."""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from arspectwin.atomic.io import file_sha256
from arspectwin.simulate.research_workflow import (
    run_research_workflow,
    write_research_workflow_archive,
)
from arspectwin.simulate.scientific_spec import build_preset_scientific_spec
from backend import research_interface, workbench_cli
from backend.main import create_app
from backend.routers import experiment as experiment_router
from backend.routers import run as run_router


def _write_csv(path: Path, header: tuple[str, ...], rows: list[tuple[float, ...]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def _preparation_package(
    root: Path,
    *,
    include_response: bool = True,
) -> Path:
    raw_path = root / "raw" / "spectrum.csv"
    _write_csv(raw_path, ("pixel_index", "counts"), [(0, 10), (1, 20), (2, 30)])
    calibration_path = root / "calibration" / "wavelength.json"
    calibration_path.parent.mkdir(parents=True, exist_ok=True)
    calibration_path.write_text(
        json.dumps(
            {
                "coefficients_m": [500.0e-9, 1.0e-9],
                "pixel_origin": 0.0,
                "covariance_m2": [[1.0e-22, 0.0], [0.0, 1.0e-24]],
            }
        ),
        encoding="utf-8",
    )
    response_path = root / "calibration" / "response.csv"
    _write_csv(
        response_path,
        ("wavelength_m", "relative_response", "relative_standard_uncertainty"),
        [(499.0e-9, 1.0, 0.01), (503.0e-9, 2.0, 0.02)],
    )
    manifest: dict[str, Any] = {
        "schema_version": "arspectwin-research-preparation/1",
        "preparation_id": "synthetic-frontend-sync",
        "basis": "synthetic_interface_fixture",
        "source_name": "synthetic-v016-sync",
        "source_version": "1",
        "access_date": date(2026, 12, 21).isoformat(),
        "license_status": "reviewed",
        "source_sha256": "sha256:" + "b" * 64,
        "raw_spectrum": {
            "relative_path": "raw/spectrum.csv",
            "sha256": file_sha256(raw_path),
        },
        "wavelength_calibration": {
            "relative_path": "calibration/wavelength.json",
            "sha256": file_sha256(calibration_path),
        },
        "wavelength_calibration_wavelength_medium": "vacuum",
        "relative_response": (
            {
                "relative_path": "calibration/response.csv",
                "sha256": file_sha256(response_path),
            }
            if include_response
            else None
        ),
        "relative_response_wavelength_medium": "vacuum",
        "ilsf_calibration": None,
        "ilsf_wavelength_medium": None,
        "exposure_s": 1.0,
        "integration_window_s": [0.0, 1.0],
        "time_bin_edges_s": [0.0, 0.1, 0.2],
        "wavelength_medium": "vacuum",
        "units": {
            "pixel_index": "dimensionless",
            "raw_counts": "count",
            "wavelength_m": "m",
            "wavelength_standard_uncertainty_m": "m",
            "relative_response": "dimensionless",
            "relative_response_standard_uncertainty": "dimensionless",
            "ilsf_fwhm_m": "m",
            "ilsf_lorentz_fraction": "dimensionless",
            "exposure_s": "s",
            "time_s": "s",
        },
    }
    manifest_path = root / "preparation.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest_path


def _bind_research_service(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> TestClient:
    svc = research_interface.ResearchInterfaceService(project_root=tmp_path)
    monkeypatch.setattr(experiment_router, "research_service", svc)
    monkeypatch.setattr(run_router, "research_service", svc)
    return TestClient(create_app())


def _species_recovery_payload(*, max_evaluations: int = 60) -> dict[str, Any]:
    spec = build_preset_scientific_spec("species_general_al_synthetic")
    return {
        "scientific_spec": spec.model_dump(mode="json"),
        "species_id": "Al I",
        "true_excitation_temperature_eV": 0.8,
        "true_total_upper_column_density_m2": 1.0e15,
        "initial_excitation_temperature_eV": 0.82,
        "initial_total_upper_column_density_m2": 1.1e15,
        "max_evaluations": max_evaluations,
    }


def test_species_recovery_endpoint_rest_cli_parity_and_negative_cases(
    tmp_path: Path,
) -> None:
    client = TestClient(create_app())
    payload = _species_recovery_payload()
    response = client.post("/api/diagnostics/species-recovery", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "fitted"
    assert body["evidence_level"] == "E3"
    assert body["synthetic_test_only"] is True
    assert body["simulation_assumption_only"] is True
    assert body["experimental_validation"] is False
    assert body["scientific_validation"] == "not_validated"
    assert body["fitted_excitation_temperature_eV"] == pytest.approx(0.8, rel=5.0e-2)
    assert body["fitted_total_upper_column_density_m2"] == pytest.approx(1.0e15, rel=5.0e-2)
    assert any("synthetic_recovery_only" in item for item in body["explicit_limitations"])
    assert body["catalog_id"] == "synthetic-v016-al_i_ii_synthetic"
    assert body["transfer_mode"] == "optically_thin"

    cli_payload = {**payload, "max_evaluations": 5}
    cli_file = tmp_path / "species-recovery.json"
    cli_file.write_text(json.dumps(cli_payload), encoding="utf-8")
    cli_result = workbench_cli.execute("species-recovery", cli_file)
    assert cli_result.species_id == "Al I"
    assert cli_result.evidence_level == "E3"

    invalid_species = {**payload, "species_id": "Cu I"}
    assert (
        client.post(
            "/api/diagnostics/species-recovery",
            json=invalid_species,
        ).status_code
        == 422
    )
    ar_spec = build_preset_scientific_spec("ar_i")
    invalid_spec = {
        **payload,
        "scientific_spec": ar_spec.model_dump(mode="json"),
    }
    assert (
        client.post(
            "/api/diagnostics/species-recovery",
            json=invalid_spec,
        ).status_code
        == 422
    )
    raw = json.dumps(payload)
    assert (
        client.post(
            "/api/diagnostics/species-recovery",
            content=raw.replace(
                '"true_excitation_temperature_eV": 0.8', '"true_excitation_temperature_eV": NaN'
            ),
            headers={"Content-Type": "application/json"},
        ).status_code
        == 422
    )

    reviewed_payload = _species_recovery_payload(max_evaluations=5)
    source = reviewed_payload["scientific_spec"]["species_catalog"]["sources"][0]
    source.update(
        scientific_review_status="reviewed",
        license_status="reviewed",
        state_mapping_status="complete",
        review_reference="local-review-test-2026-12-21",
        review_record_hash="sha256:" + "a" * 64,
        units="eV; m; s^-1",
        applicability="controlled test scope only",
        uncertainty_declaration="relative A uncertainty 5% (test declaration)",
        citation="Local test-only review record",
    )
    reviewed = client.post("/api/diagnostics/species-recovery", json=reviewed_payload)
    assert reviewed.status_code == 200, reviewed.text
    reviewed_body = reviewed.json()
    assert reviewed_body["evidence_level"] == "E2"
    assert reviewed_body["synthetic_test_only"] is False
    assert reviewed_body["experimental_validation"] is False
    assert any(
        "admitted_source_recovery_reported_as_E2" in item
        for item in reviewed_body["explicit_limitations"]
    )


def test_research_preparation_status_inspect_and_blocked_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "prep"
    manifest = _preparation_package(root)
    client = _bind_research_service(monkeypatch, tmp_path)

    status = client.get("/api/experiment/research-preparation/status")
    assert status.status_code == 200, status.text
    body = status.json()
    assert body["protocol_id"] == "EXP-AR-v1.0.0"
    assert body["evidence_level_interface"] == "E0"
    assert body["experimental_validation"] is False
    assert body["offline_adf_parsers_exposed"] is False
    assert "parameter_diagnosis" in body["stages"]

    inspect = client.post(
        "/api/experiment/research-preparation/inspect",
        json={
            "manifest_path": "prep/preparation.json",
            "data_root": "prep",
            "expected_manifest_sha256": file_sha256(manifest),
        },
    )
    assert inspect.status_code == 200, inspect.text
    report = inspect.json()
    assert report["report"]["status"] == "ready_synthetic_interface_only"
    assert report["report"]["evidence_level"] == "E3"
    assert report["report"]["synthetic_test_only"] is True
    assert report["raw_files_read_only"] is True
    assert report["experimental_validation"] is False
    assert report["spectrum_summary"]["pixel_count"] == 3
    assert str(tmp_path) not in inspect.text
    assert tmp_path.as_posix() not in inspect.text
    assert ":\\" not in inspect.text

    for bad in (
        {"manifest_path": "../prep/preparation.json", "data_root": "prep"},
        {"manifest_path": "C:\\prep\\preparation.json", "data_root": "prep"},
        {"manifest_path": "/prep/preparation.json", "data_root": "prep"},
        {"manifest_path": "prep/preparation.json", "data_root": "other"},
    ):
        assert client.post(
            "/api/experiment/research-preparation/inspect",
            json=bad,
        ).status_code in (409, 422)
    assert (
        client.post(
            "/api/experiment/research-preparation/inspect",
            json={"manifest_path": "prep/missing.json", "data_root": "prep"},
        ).status_code
        == 409
    )

    blocked_root = tmp_path / "blocked"
    _preparation_package(blocked_root, include_response=False)
    blocked = client.post(
        "/api/experiment/research-preparation/inspect",
        json={"manifest_path": "blocked/preparation.json", "data_root": "blocked"},
    )
    assert blocked.status_code == 200, blocked.text
    blocked_body = blocked.json()
    assert blocked_body["report"]["status"] == "blocked_missing_calibration"
    assert "relative_response_calibration_missing" in blocked_body["report"]["missing_reasons"]
    assert blocked_body["spectrum_summary"] is None
    assert blocked_body["experimental_validation"] is False

    # Corrupted / hash-mismatched data is a 409 local-data boundary failure.
    tampered = client.post(
        "/api/experiment/research-preparation/inspect",
        json={
            "manifest_path": "prep/preparation.json",
            "data_root": "prep",
            "expected_manifest_sha256": "sha256:" + "0" * 64,
        },
    )
    assert tampered.status_code == 409
    assert str(tmp_path) not in tampered.text

    link_created = _create_outside_junction_or_symlink(
        tmp_path, tmp_path.parent / f"outside-{tmp_path.name}", link_name="escape-link"
    )
    if link_created:
        try:
            escaped = client.post(
                "/api/experiment/research-preparation/inspect",
                json={"manifest_path": "escape-link/preparation.json", "data_root": "prep"},
            )
            assert escaped.status_code in (409, 422)
        finally:
            _remove_link(tmp_path / "escape-link")


def _create_outside_junction_or_symlink(root: Path, outside: Path, *, link_name: str) -> bool:
    outside.mkdir(parents=True, exist_ok=True)
    link = root / link_name
    if sys.platform == "win32":
        created = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(outside)],
            capture_output=True,
            check=False,
        )
        return created.returncode == 0
    try:
        link.symlink_to(outside, target_is_directory=True)
        return True
    except OSError:
        return False


def _remove_link(link: Path) -> None:
    if not link.exists() and not link.is_symlink():
        return
    if sys.platform == "win32":
        subprocess.run(["cmd", "/c", "rmdir", str(link)], capture_output=True, check=False)
    else:
        link.unlink(missing_ok=True)


def test_research_workflow_report_and_archive_validation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "prep"
    _preparation_package(root)
    client = _bind_research_service(monkeypatch, tmp_path)
    theory_wavelengths = [500.0e-9, 501.0e-9, 502.0e-9]
    theory_values = [10.1, 20.2, 30.3]
    report_res = client.post(
        "/api/run/research-workflow/report",
        json={
            "workflow_id": "ui-read-only-workflow",
            "manifest_path": "prep/preparation.json",
            "data_root": "prep",
            "theoretical_wavelength_m": theory_wavelengths,
            "theoretical_values": theory_values,
            "wavelength_medium": "vacuum",
            "theory_source_label": "synthetic-readonly-theory",
        },
    )
    assert report_res.status_code == 200, report_res.text
    report = report_res.json()
    assert report["status"] == "blocked"
    assert report["blocked_reason"] == "authoritative_diagnosis_provider_not_configured"
    assert report["evidence_level"] == "E3"
    assert report["synthetic_test_only"] is True
    assert report["experimental_validation"] is False
    assert report["scientific_validation"] == "not_validated"
    assert report["raw_files_read_only"] is True
    assert report["diagnosis_provider_configured"] is False
    stages = {stage["stage"]: stage["status"] for stage in report["stages"]}
    assert stages["raw_spectrum_read_and_metadata_validation"] == "completed"
    assert stages["instrument_calibration_and_standardization"] == "completed"
    assert stages["theory_observation_comparison"] == "completed"
    assert stages["parameter_diagnosis"] == "not_configured"
    assert report["comparison"]["status"] == "compared"
    assert report["prepared_spectrum_summary"]["pixel_count"] == 3
    assert str(tmp_path) not in report_res.text
    assert tmp_path.as_posix() not in report_res.text

    blocked_root = tmp_path / "blocked-flow"
    _preparation_package(blocked_root, include_response=False)
    blocked = client.post(
        "/api/run/research-workflow/report",
        json={
            "workflow_id": "ui-read-only-blocked",
            "manifest_path": "blocked-flow/preparation.json",
            "data_root": "blocked-flow",
            "wavelength_medium": "vacuum",
        },
    )
    assert blocked.status_code == 200, blocked.text
    blocked_body = blocked.json()
    assert blocked_body["status"] == "blocked"
    assert blocked_body["blocked_reason"] == "blocked_missing_calibration"
    blocked_stages = {stage["stage"]: stage["status"] for stage in blocked_body["stages"]}
    assert blocked_stages["instrument_calibration_and_standardization"] == "blocked"
    assert blocked_stages["evidence_archive"] == "not_configured"
    assert blocked_body["prepared_spectrum_summary"] is None

    for bad in (
        {"workflow_id": "x", "manifest_path": "../prep/preparation.json", "data_root": "prep"},
        {
            "workflow_id": "x",
            "manifest_path": "prep/preparation.json",
            "data_root": "prep",
            "theoretical_wavelength_m": [500.0e-9],
            "theoretical_values": [1.0, 2.0],
        },
        {
            "workflow_id": "x",
            "manifest_path": "prep/preparation.json",
            "data_root": "prep",
            "theoretical_wavelength_m": [500.0e-9, 501.0e-9],
        },
    ):
        assert client.post("/api/run/research-workflow/report", json=bad).status_code == 422
    assert (
        client.post(
            "/api/run/research-workflow/report",
            json={"workflow_id": "x", "manifest_path": "prep/missing.json", "data_root": "prep"},
        ).status_code
        == 409
    )
    raw = json.dumps(
        {
            "workflow_id": "x",
            "manifest_path": "prep/preparation.json",
            "data_root": "prep",
            "theoretical_wavelength_m": [500.0e-9, 501.0e-9],
            "theoretical_values": [1.0, 2.0],
        }
    )
    assert (
        client.post(
            "/api/run/research-workflow/report",
            content=raw.replace("[1.0, 2.0]", "[1.0, NaN]"),
            headers={"Content-Type": "application/json"},
        ).status_code
        == 422
    )

    # Archive validation of a blocked (missing provider) workflow archive.
    from arspectwin.schemas import WavelengthMedium

    result = run_research_workflow(
        workflow_id="archive-readonly",
        manifest_path=tmp_path / "prep" / "preparation.json",
        data_root=tmp_path / "prep",
        theoretical_wavelength_m=tuple(theory_wavelengths),
        theoretical_values=tuple(theory_values),
        wavelength_medium=WavelengthMedium.VACUUM,
        theory_source_label="synthetic-readonly-theory",
    )
    archive = write_research_workflow_archive(result, tmp_path / "archive")
    archive_rel = archive.manifest_path.relative_to(tmp_path).as_posix()
    validated = client.post(
        "/api/run/research-workflow/validate-archive",
        json={
            "archive_path": archive_rel,
            "expected_manifest_sha256": archive.manifest_sha256,
        },
    )
    assert validated.status_code == 200, validated.text
    validated_body = validated.json()
    assert validated_body["workflow_id"] == "archive-readonly"
    assert validated_body["status"] == "blocked"
    assert validated_body["manifest_sha256"] == archive.manifest_sha256
    assert validated_body["experimental_validation"] is False
    assert validated_body["raw_files_read_only"] is True

    tampered = tmp_path / "archive" / "tampered.json"
    tampered.write_text(
        '{"schema_version": "arspectwin-research-workflow/1.0.0", "status": NaN}', encoding="utf-8"
    )
    assert (
        client.post(
            "/api/run/research-workflow/validate-archive",
            json={"archive_path": "archive/tampered.json"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/run/research-workflow/validate-archive",
            json={"archive_path": "../outside.json"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/run/research-workflow/validate-archive",
            json={"archive_path": "archive/missing.json"},
        ).status_code
        == 409
    )
