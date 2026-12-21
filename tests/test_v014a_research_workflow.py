"""V0.14-A normalized research workflow tests (synthetic read-only fixtures only)."""

from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from arspectwin.atomic.io import file_sha256
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.research_preparation import load_research_preparation_package
from arspectwin.simulate.research_workflow import (
    SOFTWARE_RESPONSIBILITIES,
    run_research_workflow,
    validate_research_workflow_archive,
    write_research_workflow_archive,
)


def _write_csv(path: Path, header: tuple[str, ...], rows: list[tuple[float, ...]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def _package(
    root: Path,
    *,
    basis: str = "synthetic_interface_fixture",
    include_response: bool = True,
    approval_record_id: str | None = None,
) -> Path:
    raw_path = root / "raw" / "spectrum.csv"
    _write_csv(
        raw_path, ("pixel_index", "counts"), [(0, 10), (1, 20), (2, 30)],
    )
    calibration_path = root / "calibration" / "wavelength.json"
    calibration_path.parent.mkdir(parents=True, exist_ok=True)
    calibration_path.write_text(
        json.dumps({
            "coefficients_m": [500.0e-9, 1.0e-9],
            "pixel_origin": 0.0,
            "covariance_m2": [[1.0e-22, 0.0], [0.0, 1.0e-24]],
        }),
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
        "preparation_id": "synthetic-workflow-v014a",
        "basis": basis,
        "source_name": "synthetic-v014a-fixture",
        "source_version": "1",
        "access_date": date(2026, 12, 21).isoformat(),
        "license_status": "reviewed",
        "source_sha256": "sha256:" + "b" * 64,
        "approval_record_id": approval_record_id,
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
            if include_response else None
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


def test_normalized_workflow_stages_archive_and_read_only_raw(tmp_path: Path) -> None:
    root = tmp_path / "ready"
    manifest_path = _package(root)
    raw_before = (root / "raw" / "spectrum.csv").read_bytes()
    calls: list[str] = []

    def provider(spectrum: Any, comparison: Any) -> dict[str, Any]:
        calls.append(spectrum.preparation_id)
        assert comparison.status == "compared"
        return {"evidence_level": "E3", "synthetic_test_only": True, "note": "stub"}

    corrected = np.asarray(
        load_research_preparation_package(manifest_path, data_root=root)
        .spectrum.corrected_counts,
        dtype=np.float64,
    )
    theory = tuple((corrected + np.array([0.1, 0.2, 0.3])).tolist())
    result = run_research_workflow(
        workflow_id="workflow-synthetic-ready",
        manifest_path=manifest_path,
        data_root=root,
        theoretical_wavelength_m=(500.0e-9, 501.0e-9, 502.0e-9),
        theoretical_values=theory,
        wavelength_medium=WavelengthMedium.VACUUM,
        theory_source_label="synthetic-theory-fixture",
        diagnosis_provider=provider,
    )
    assert result.status == "completed"
    assert result.blocked_reason is None
    assert result.evidence_level == "E3"
    assert result.synthetic_test_only is True
    assert result.experimental_validation is False
    assert result.scientific_validation == "not_validated"
    assert result.raw_files_read_only is True
    assert [item.stage for item in result.stages] == [
        "raw_spectrum_read_and_metadata_validation",
        "instrument_calibration_and_standardization",
        "theory_observation_comparison",
        "parameter_diagnosis",
    ]
    assert all(item.status == "completed" for item in result.stages)
    assert result.prepared_spectrum is not None
    assert result.comparison is not None
    assert result.comparison.max_abs_residual == pytest.approx(0.3)
    assert result.diagnosis is not None
    assert result.diagnosis["experimental_validation"] is False
    assert calls == ["synthetic-workflow-v014a"]
    assert set(result.software_responsibilities) == set(SOFTWARE_RESPONSIBILITIES)
    assert set(SOFTWARE_RESPONSIBILITIES) == {
        "spectro-acq", "spectra-platform", "ArSpecTwin",
    }
    assert (root / "raw" / "spectrum.csv").read_bytes() == raw_before

    archive = write_research_workflow_archive(
        result, tmp_path / "workflow-archive", requester_notes="synthetic-only",
    )
    payload = validate_research_workflow_archive(
        archive.manifest_path,
        expected_manifest_sha256=archive.manifest_sha256,
    )
    assert payload["status"] == "completed"
    assert payload["evidence_level"] == "E3"
    assert payload["experimental_validation"] is False
    assert payload["raw_files_read_only"] is True
    assert payload["software_responsibilities"]["spectro-acq"]
    assert payload["prepared_spectrum_sha256"]["source_file_sha256"]["raw_spectrum"]
    with pytest.raises(FileExistsError):
        write_research_workflow_archive(result, tmp_path / "workflow-archive")
    with pytest.raises(ValueError, match="hash mismatch"):
        validate_research_workflow_archive(
            archive.manifest_path, expected_manifest_sha256="sha256:" + "0" * 64,
        )
    tampered = json.loads(archive.manifest_path.read_text(encoding="utf-8"))
    tampered["diagnosis"]["evidence_level"] = "E4"
    archive.manifest_path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ValueError, match="not clamped"):
        validate_research_workflow_archive(archive.manifest_path)
    tampered["diagnosis"]["evidence_level"] = "E3"
    tampered["status"] = "completed"
    tampered["blocked_reason"] = "should-not-exist"
    archive.manifest_path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ValueError, match="cannot carry blocked_reason"):
        validate_research_workflow_archive(archive.manifest_path)
    tampered["blocked_reason"] = None
    tampered["stages"][2]["status"] = "blocked"
    archive.manifest_path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ValueError, match="all stages completed"):
        validate_research_workflow_archive(archive.manifest_path)
    tampered["stages"][2]["status"] = "completed"
    tampered["status"] = "blocked"
    tampered["blocked_reason"] = "theory_observation_comparison_not_ready"
    archive.manifest_path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ValueError, match="non-completed stage"):
        validate_research_workflow_archive(archive.manifest_path)
    tampered["status"] = "completed"
    tampered["blocked_reason"] = None
    tampered["prepared_spectrum_sha256"] = None
    archive.manifest_path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ValueError, match="requires prepared spectrum hash"):
        validate_research_workflow_archive(archive.manifest_path)
    archive.manifest_path.write_text('{"bad": NaN}', encoding="utf-8")
    with pytest.raises(ValueError, match="non-standard JSON"):
        validate_research_workflow_archive(archive.manifest_path)

    # A blocked result (missing calibration) also archives and validates.
    blocked_root = tmp_path / "blocked-archive"
    blocked_manifest = _package(blocked_root, include_response=False)
    blocked_result = run_research_workflow(
        workflow_id="workflow-blocked-archive",
        manifest_path=blocked_manifest,
        data_root=blocked_root,
        theoretical_wavelength_m=None,
        theoretical_values=None,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    assert blocked_result.status == "blocked"
    blocked_archive = write_research_workflow_archive(
        blocked_result, tmp_path / "blocked-workflow-archive",
    )
    blocked_payload = validate_research_workflow_archive(
        blocked_archive.manifest_path,
        expected_manifest_sha256=blocked_archive.manifest_sha256,
    )
    assert blocked_payload["status"] == "blocked"
    assert blocked_payload["prepared_spectrum_sha256"] is None
    assert blocked_payload["stages"][-1]["stage"] == "evidence_archive"
    assert blocked_payload["stages"][-1]["status"] == "not_configured"
    assert not list((tmp_path / "blocked-workflow-archive").glob("*.tmp"))
    blocked_tamper = json.loads(blocked_archive.manifest_path.read_text(encoding="utf-8"))
    blocked_tamper["prepared_spectrum_sha256"] = {"unexpected": "hash"}
    blocked_archive.manifest_path.write_text(json.dumps(blocked_tamper), encoding="utf-8")
    with pytest.raises(ValueError, match="requires no prepared spectrum"):
        validate_research_workflow_archive(blocked_archive.manifest_path)
    blocked_tamper["prepared_spectrum_sha256"] = None
    blocked_tamper["stages"][0]["status"] = "blocked"
    blocked_archive.manifest_path.write_text(json.dumps(blocked_tamper), encoding="utf-8")
    with pytest.raises(ValueError, match="prerequisite stages are inconsistent"):
        validate_research_workflow_archive(blocked_archive.manifest_path)


def test_normalized_workflow_blocks_missing_calibration_and_authorization(
    tmp_path: Path,
) -> None:
    missing_root = tmp_path / "missing-response"
    missing_manifest = _package(missing_root, include_response=False)
    blocked = run_research_workflow(
        workflow_id="workflow-missing-calibration",
        manifest_path=missing_manifest,
        data_root=missing_root,
        theoretical_wavelength_m=None,
        theoretical_values=None,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    assert blocked.status == "blocked"
    assert blocked.blocked_reason == "blocked_missing_calibration"
    assert blocked.prepared_spectrum is None
    assert blocked.comparison is None
    stages = {item.stage: item.status for item in blocked.stages}
    assert stages["raw_spectrum_read_and_metadata_validation"] == "completed"
    assert stages["instrument_calibration_and_standardization"] == "blocked"
    assert stages["theory_observation_comparison"] == "skipped"
    assert stages["parameter_diagnosis"] == "skipped"
    assert "relative_response_calibration_missing" in (
        blocked.stages[1].details["missing_reasons"]
    )

    unauthorized_root = tmp_path / "unauthorized"
    unauthorized_manifest = _package(
        unauthorized_root,
        basis="approved_experimental",
        approval_record_id="bare-id-is-not-approval",
    )
    unauthorized = run_research_workflow(
        workflow_id="workflow-missing-approval",
        manifest_path=unauthorized_manifest,
        data_root=unauthorized_root,
        theoretical_wavelength_m=None,
        theoretical_values=None,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    assert unauthorized.status == "blocked"
    assert unauthorized.blocked_reason == "blocked_missing_authorization"
    assert unauthorized.prepared_spectrum is None
    assert "experimental_approval_record_binding_missing" in (
        unauthorized.stages[1].details["missing_reasons"]
    )

    mismatch_root = tmp_path / "grid-mismatch"
    mismatch_manifest = _package(mismatch_root)
    mismatched = run_research_workflow(
        workflow_id="workflow-grid-mismatch",
        manifest_path=mismatch_manifest,
        data_root=mismatch_root,
        theoretical_wavelength_m=(500.0e-9, 501.5e-9, 502.0e-9),
        theoretical_values=(30.0, 40.0, 45.0),
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    assert mismatched.status == "blocked"
    assert mismatched.blocked_reason == "theory_observation_comparison_not_ready"
    assert mismatched.comparison is not None
    assert mismatched.comparison.reason_code == "wavelength_grid_mismatch_no_resampling"
    assert mismatched.diagnosis is None
    stages = {item.stage: item.status for item in mismatched.stages}
    assert stages["theory_observation_comparison"] == "blocked"
    assert stages["parameter_diagnosis"] == "blocked"

    no_theory = run_research_workflow(
        workflow_id="workflow-no-theory",
        manifest_path=mismatch_manifest,
        data_root=mismatch_root,
        theoretical_wavelength_m=None,
        theoretical_values=None,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    assert no_theory.status == "blocked"
    assert no_theory.comparison is None
    assert np.asarray(no_theory.prepared_spectrum.corrected_counts).shape == (3,)

    no_provider = run_research_workflow(
        workflow_id="workflow-no-provider",
        manifest_path=mismatch_manifest,
        data_root=mismatch_root,
        theoretical_wavelength_m=(500.0e-9, 501.0e-9, 502.0e-9),
        theoretical_values=tuple(
            np.asarray(no_theory.prepared_spectrum.corrected_counts).tolist()
        ),
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    assert no_provider.status == "blocked"
    assert no_provider.blocked_reason == "authoritative_diagnosis_provider_not_configured"
    assert {item.stage: item.status for item in no_provider.stages}[
        "parameter_diagnosis"
    ] == "not_configured"
    assert no_provider.diagnosis is None
