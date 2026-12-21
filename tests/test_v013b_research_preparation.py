"""V0.13-B read-only research-preparation adapter and theory/observation alignment tests."""

from __future__ import annotations

import csv
import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from arspectwin.atomic.io import file_sha256
from arspectwin.experiment.intake import (
    HumanReviewChecks,
    HumanReviewRecord,
    HumanReviewStatus,
)
from arspectwin.infer.validation_gate import (
    ExperimentalApprovalRecord,
    write_experimental_approval_record,
)
from arspectwin.schemas import DatasetRole, WavelengthMedium
from arspectwin.simulate.research_preparation import (
    compare_theory_with_prepared_spectrum,
    load_research_preparation_package,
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
    include_wavelength: bool = True,
    include_response: bool = True,
    include_ilsf: bool = True,
    approval_record_id: str | None = None,
    response_rows: list[tuple[float, float, float]] | None = None,
    ilsf_rows: list[tuple[float, float, float]] | None = None,
) -> tuple[Path, dict[str, Any]]:
    raw_path = root / "raw" / "spectrum.csv"
    _write_csv(
        raw_path,
        ("pixel_index", "counts"),
        [(0, 10), (1, 20), (2, 30), (3, 20), (4, 10)],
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
        response_rows or [(499.0e-9, 1.0, 0.01), (506.0e-9, 2.0, 0.02)],
    )
    ilsf_path = root / "calibration" / "ilsf.csv"
    _write_csv(
        ilsf_path,
        ("wavelength_m", "ilsf_fwhm_m", "ilsf_lorentz_fraction"),
        ilsf_rows or [(499.0e-9, 0.1e-9, 0.0), (506.0e-9, 0.1e-9, 0.0)],
    )
    manifest: dict[str, Any] = {
        "schema_version": "arspectwin-research-preparation/1",
        "preparation_id": "synthetic-prep-v013b",
        "basis": basis,
        "source_name": "synthetic-v013b-fixture",
        "source_version": "1",
        "access_date": date(2026, 12, 21).isoformat(),
        "license_status": "reviewed",
        "source_sha256": "sha256:" + "b" * 64,
        "approval_record_id": approval_record_id,
        "raw_spectrum": {
            "relative_path": "raw/spectrum.csv",
            "sha256": file_sha256(raw_path),
        },
        "wavelength_calibration": (
            {
                "relative_path": "calibration/wavelength.json",
                "sha256": file_sha256(calibration_path),
            }
            if include_wavelength else None
        ),
        "wavelength_calibration_wavelength_medium": "vacuum",
        "relative_response": (
            {
                "relative_path": "calibration/response.csv",
                "sha256": file_sha256(response_path),
            }
            if include_response else None
        ),
        "relative_response_wavelength_medium": "vacuum",
        "ilsf_calibration": (
            {
                "relative_path": "calibration/ilsf.csv",
                "sha256": file_sha256(ilsf_path),
            }
            if include_ilsf else None
        ),
        "ilsf_wavelength_medium": "vacuum" if include_ilsf else None,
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
    return manifest_path, manifest


def test_ready_synthetic_preparation_preserves_raw_and_units(tmp_path: Path) -> None:
    manifest_path, _ = _package(tmp_path)
    raw_path = tmp_path / "raw" / "spectrum.csv"
    raw_before = raw_path.read_bytes()
    manifest_sha = file_sha256(manifest_path)
    result = load_research_preparation_package(
        manifest_path, data_root=tmp_path, expected_manifest_sha256=manifest_sha,
    )
    report, spectrum = result.report, result.spectrum
    assert report.status == "ready_synthetic_interface_only"
    assert report.evidence_level == "E3"
    assert report.synthetic_test_only is True
    assert report.experimental_validation is False
    assert report.scientific_validation == "not_validated"
    assert report.missing_reasons == ()
    assert report.integration_window_s == (0.0, 1.0)
    assert report.time_bin_edges_s == (0.0, 0.1, 0.2)
    assert report.source_file_sha256["raw_spectrum"] == file_sha256(raw_path)
    assert spectrum is not None
    raw_counts = np.array(spectrum.raw_counts, dtype=np.float64)
    np.testing.assert_array_equal(raw_counts, [10.0, 20.0, 30.0, 20.0, 10.0])
    np.testing.assert_allclose(
        spectrum.wavelength_m, np.linspace(500.0e-9, 504.0e-9, 5), rtol=0.0, atol=1e-18,
    )
    response = np.interp(
        np.asarray(spectrum.wavelength_m),
        np.array([499.0e-9, 506.0e-9]),
        np.array([1.0, 2.0]),
    )
    np.testing.assert_allclose(
        spectrum.corrected_counts, raw_counts * response, rtol=1e-12, atol=0.0,
    )
    assert spectrum.wavelength_standard_uncertainty_m is not None
    assert all(value > 0.0 for value in spectrum.wavelength_standard_uncertainty_m)
    assert spectrum.observation_wavelength_range_m == (
        pytest.approx(500.0e-9), pytest.approx(504.0e-9),
    )
    assert spectrum.wavelength_calibration_wavelength_medium is WavelengthMedium.VACUUM
    assert spectrum.wavelength_calibration_pixel_range == (0, 4)
    np.testing.assert_allclose(
        spectrum.relative_response_wavelength_m,
        (499.0e-9, 506.0e-9),
        rtol=0.0, atol=1e-18,
    )
    assert spectrum.relative_response_wavelength_medium is WavelengthMedium.VACUUM
    assert spectrum.relative_response_applicability_m == (
        pytest.approx(499.0e-9), pytest.approx(506.0e-9),
    )
    np.testing.assert_allclose(
        spectrum.ilsf_wavelength_m,
        (499.0e-9, 506.0e-9),
        rtol=0.0, atol=1e-18,
    )
    assert spectrum.ilsf_wavelength_medium is WavelengthMedium.VACUUM
    assert spectrum.ilsf_applicability_m == (
        pytest.approx(499.0e-9), pytest.approx(506.0e-9),
    )
    assert spectrum.ilsf_fwhm_m == (0.1e-9, 0.1e-9)
    assert spectrum.units["raw_counts"] == "count"
    assert spectrum.units["time_s"] == "s"
    assert spectrum.units["wavelength_standard_uncertainty_m"] == "m"
    assert spectrum.units["relative_response_standard_uncertainty"] == "dimensionless"
    assert spectrum.units["ilsf_fwhm_m"] == "m"
    assert [step["step"] for step in spectrum.processing_history] == [
        "verify_manifest_and_hash_bound_sources",
        "map_pixel_to_wavelength_polynomial",
        "apply_relative_response_no_extrapolation",
    ]
    assert raw_path.read_bytes() == raw_before
    assert file_sha256(manifest_path) == manifest_sha
    # Raw CSV was not rewritten or renamed.
    assert sorted(path.name for path in raw_path.parent.iterdir()) == ["spectrum.csv"]


def test_missing_calibration_or_authorization_is_blocked_without_fabrication(
    tmp_path: Path,
) -> None:
    path_missing_response, _ = _package(
        tmp_path / "missing-response", include_response=False,
    )
    result = load_research_preparation_package(
        path_missing_response, data_root=tmp_path / "missing-response",
    )
    assert result.report.status == "blocked_missing_calibration"
    assert "relative_response_calibration_missing" in result.report.missing_reasons
    assert result.spectrum is None
    assert result.report.experimental_validation is False

    path_missing_wavelength, _ = _package(
        tmp_path / "missing-wavelength", include_wavelength=False,
    )
    result = load_research_preparation_package(
        path_missing_wavelength, data_root=tmp_path / "missing-wavelength",
    )
    assert result.report.status == "blocked_missing_calibration"
    assert "wavelength_calibration_missing" in result.report.missing_reasons
    assert result.spectrum is None

    path_unauthorized, _ = _package(
        tmp_path / "unauthorized", basis="approved_experimental",
    )
    result = load_research_preparation_package(
        path_unauthorized, data_root=tmp_path / "unauthorized",
    )
    assert result.report.status == "blocked_missing_authorization"
    assert "experimental_approval_record_missing" in result.report.missing_reasons
    assert result.spectrum is None

    path_approved, _ = _package(
        tmp_path / "approved", basis="approved_experimental",
        approval_record_id="approval-interface-test-only",
    )
    result = load_research_preparation_package(
        path_approved, data_root=tmp_path / "approved",
    )
    # A bare approval_record_id string is not authorization evidence.
    assert result.report.status == "blocked_missing_authorization"
    assert "experimental_approval_record_binding_missing" in result.report.missing_reasons
    assert result.spectrum is None

    verified_root = tmp_path / "verified-approval"
    manifest_path, manifest = _package(
        verified_root, basis="approved_experimental",
        approval_record_id="approval-interface-test-only",
    )
    record = ExperimentalApprovalRecord(
        approval_record_id="approval-interface-test-only",
        intake_id="intake-interface-test-only",
        intake_report_content_sha256="sha256:" + "c" * 64,
        experiment_protocol_id="protocol-interface-test-only",
        evaluation_protocol_sha256="sha256:" + "d" * 64,
        evaluation_protocol_frozen_before_eval=True,
        human_review=HumanReviewRecord(
            status=HumanReviewStatus.APPROVED,
            reviewer="synthetic-reviewer",
            reviewed_at=datetime(2026, 12, 21, tzinfo=UTC),
            checks=HumanReviewChecks(
                line_selection_reviewed=True,
                calibration_provenance_reviewed=True,
                experimental_conditions_reviewed=True,
                data_rights_reviewed=True,
            ),
        ),
        model_id="synthetic-model",
        model_code_version="test-1",
        model_source_hashes={"fixture": "sha256:" + "e" * 64},
        calibration_id="synthetic-calibration",
        calibration_config_sha256="sha256:" + "f" * 64,
        calibration_wavelength_medium=WavelengthMedium.VACUUM,
        calibration_wavelength_min_m=499.0e-9,
        calibration_wavelength_max_m=506.0e-9,
        observation_id="synthetic-observation",
        observation_digest="sha256:" + "a" * 64,
        dataset_role=DatasetRole.DEVELOPMENT,
        independent_holdout_observation=False,
        evidence_level="E4",
    )
    approval_path, approval_sha = write_experimental_approval_record(
        record, verified_root / "approval" / "record.json",
    )
    manifest["approval_record_relative_path"] = approval_path.relative_to(
        verified_root,
    ).as_posix()
    manifest["approval_record_file_sha256"] = approval_sha
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    verified = load_research_preparation_package(manifest_path, data_root=verified_root)
    assert verified.report.status == "ready_experimental_interface_only"
    assert verified.report.evidence_level == "E0"
    assert verified.report.synthetic_test_only is False
    assert verified.report.experimental_validation is False
    assert verified.report.scientific_validation == "not_validated"
    assert (
        "approval_record_integrity_verified_interface_only_not_observation_binding"
        in verified.report.warnings
    )
    assert verified.report.source_file_sha256["approval_record"] == approval_sha
    assert verified.spectrum is not None

    tampered_root = tmp_path / "tampered-approval"
    tampered_path, tampered_manifest = _package(
        tampered_root, basis="approved_experimental",
        approval_record_id="approval-interface-test-only",
    )
    tampered_record_path, tampered_sha = write_experimental_approval_record(
        record, tampered_root / "approval" / "record.json",
    )
    tampered_record_path.write_text(
        tampered_record_path.read_text(encoding="utf-8").replace("synthetic-model", "other"),
        encoding="utf-8",
    )
    tampered_manifest["approval_record_relative_path"] = "approval/record.json"
    tampered_manifest["approval_record_file_sha256"] = tampered_sha
    tampered_path.write_text(json.dumps(tampered_manifest, indent=2), encoding="utf-8")
    blocked = load_research_preparation_package(tampered_path, data_root=tampered_root)
    assert blocked.report.status == "blocked_missing_authorization"
    assert "experimental_approval_record_invalid" in blocked.report.missing_reasons
    assert blocked.spectrum is None


def test_calibration_grids_media_coverage_and_applicability_no_extrapolation(
    tmp_path: Path,
) -> None:
    short_response, _ = _package(
        tmp_path / "short-response",
        response_rows=[(501.0e-9, 1.0, 0.01), (506.0e-9, 2.0, 0.02)],
    )
    result = load_research_preparation_package(
        short_response, data_root=tmp_path / "short-response",
    )
    assert result.report.status == "blocked_missing_calibration"
    assert "relative_response_wavelength_coverage_insufficient" in (
        result.report.missing_reasons
    )
    assert result.spectrum is None

    short_ilsf, _ = _package(
        tmp_path / "short-ilsf",
        ilsf_rows=[(501.0e-9, 0.1e-9, 0.0), (506.0e-9, 0.1e-9, 0.0)],
    )
    result = load_research_preparation_package(
        short_ilsf, data_root=tmp_path / "short-ilsf",
    )
    assert result.report.status == "blocked_missing_calibration"
    assert "ilsf_wavelength_coverage_insufficient" in result.report.missing_reasons
    assert result.spectrum is None

    media_path, manifest = _package(tmp_path / "medium-mismatch")
    manifest["relative_response_wavelength_medium"] = "air"
    media_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="implicit medium conversion"):
        load_research_preparation_package(
            media_path, data_root=tmp_path / "medium-mismatch",
        )


def test_theory_alignment_residuals_and_grid_or_hash_failures(tmp_path: Path) -> None:
    manifest_path, _ = _package(tmp_path / "compare")
    root = tmp_path / "compare"
    result = load_research_preparation_package(manifest_path, data_root=root)
    assert result.spectrum is not None
    spectrum = result.spectrum
    observed = np.asarray(spectrum.corrected_counts, dtype=np.float64)
    theory = observed + np.array([0.1, 0.2, 0.3, 0.4, 0.5])
    compared = compare_theory_with_prepared_spectrum(
        spectrum,
        theoretical_wavelength_m=spectrum.wavelength_m,
        theoretical_values=theory,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    assert compared.status == "compared"
    assert compared.reason_code is None
    expected_delta = np.array([0.1, 0.2, 0.3, 0.4, 0.5])
    assert compared.max_abs_residual == pytest.approx(float(np.max(expected_delta)))
    assert compared.mean_residual == pytest.approx(float(np.mean(expected_delta)))
    assert compared.rms_residual == pytest.approx(
        float(np.sqrt(np.mean(expected_delta**2)))
    )
    assert compared.experimental_validation is False

    shifted = compare_theory_with_prepared_spectrum(
        spectrum,
        theoretical_wavelength_m=np.asarray(spectrum.wavelength_m) + 0.01e-9,
        theoretical_values=theory,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    assert shifted.status == "blocked"
    assert shifted.reason_code == "wavelength_grid_mismatch_no_resampling"
    assert shifted.max_abs_residual is None

    wrong_medium = compare_theory_with_prepared_spectrum(
        spectrum,
        theoretical_wavelength_m=spectrum.wavelength_m,
        theoretical_values=theory,
        wavelength_medium=WavelengthMedium.AIR,
    )
    assert wrong_medium.status == "blocked"
    assert wrong_medium.reason_code == "wavelength_medium_mismatch"

    # A changed raw file is rejected by SHA-256 verification.
    (root / "raw" / "spectrum.csv").write_text(
        "pixel_index,counts\n0,11\n1,20\n2,30\n3,20\n4,10\n", encoding="utf-8",
    )
    with pytest.raises(ValueError, match="SHA-256 hash mismatch"):
        load_research_preparation_package(manifest_path, data_root=root)
    # Raw/preparation fixture data stayed local; no file was added to the repository.
    assert (root / "raw" / "spectrum.csv").is_file()
