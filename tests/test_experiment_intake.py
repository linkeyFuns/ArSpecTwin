from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.experiment import (
    ExperimentIntakeManifest,
    inspect_experiment_intake,
    load_experiment_intake_manifest,
    load_experiment_intake_report,
    write_experiment_intake_report,
)


def _sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _write_numeric_csv(path: Path, header: str, rows: tuple[str, ...]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")


def _manifest_payload(data_root: Path) -> dict[str, object]:
    files = {
        "sample": ("sample_spectrum", "sample.csv", ("pixel_index", "counts")),
        "dark": ("dark_spectrum", "dark.csv", ("pixel_index", "counts")),
        "wave": (
            "wavelength_calibration",
            "wavelength.csv",
            ("pixel_index", "wavelength_m", "wavelength_standard_uncertainty_m"),
        ),
        "ilsf": (
            "ilsf_calibration",
            "ilsf.csv",
            ("wavelength_m", "ilsf_fwhm_m", "ilsf_lorentz_fraction"),
        ),
        "response": (
            "relative_response_calibration",
            "response.csv",
            ("wavelength_m", "relative_response", "relative_standard_uncertainty"),
        ),
    }
    units = {
        "pixel_index": "dimensionless",
        "counts": "count",
        "wavelength_m": "m",
        "wavelength_standard_uncertainty_m": "m",
        "ilsf_fwhm_m": "m",
        "ilsf_lorentz_fraction": "dimensionless",
        "relative_response": "dimensionless",
        "relative_standard_uncertainty": "dimensionless",
    }
    records = []
    for file_id, (role, relative_path, columns) in files.items():
        path = data_root / relative_path
        records.append(
            {
                "file_id": file_id,
                "role": role,
                "relative_path": relative_path,
                "sha256": _sha256(path),
                "source_name": "synthetic unit-test fixture",
                "source_version": "test-only",
                "access_date": "2026-09-14",
                "license_status": "reviewed",
                "columns": list(columns),
                "units": {column: units[column] for column in columns},
            }
        )
    return {
        "schema_version": "1.0.0",
        "intake_id": "synthetic-intake-test-only",
        "experiment_protocol_id": "EXP-AR-v1.0.0",
        "instrument_id": "synthetic-instrument-test-only",
        "files": records,
        "calibration_bundles": [
            {
                "calibration_id": "synthetic-calibration-test-only",
                "wavelength_file_id": "wave",
                "ilsf_file_id": "ilsf",
                "relative_response_file_id": "response",
            }
        ],
        "measurements": [
            {
                "measurement_id": "synthetic-measurement-test-only",
                "condition_id": "synthetic-condition-test-only",
                "replicate_id": "synthetic-replicate-test-only",
                "acquired_at": "2026-09-14T10:00:00+08:00",
                "dataset_role": "development",
                "spectrum_file_id": "sample",
                "dark_file_id": "dark",
                "detector_mask_file_id": None,
                "calibration_id": "synthetic-calibration-test-only",
                "pressure_Pa": 100.0,
                "exposure_s": 0.1,
                "quality_flags": [],
            }
        ],
        "human_review": {
            "status": "pending",
            "reviewer": None,
            "reviewed_at": None,
            "checks": {
                "line_selection_reviewed": False,
                "calibration_provenance_reviewed": False,
                "experimental_conditions_reviewed": False,
                "data_rights_reviewed": False,
            },
            "notes": [],
        },
    }


@pytest.fixture
def synthetic_intake(tmp_path: Path) -> tuple[Path, Path, dict[str, object]]:
    data_root = tmp_path / "raw"
    _write_numeric_csv(data_root / "sample.csv", "pixel_index,counts", ("0,12", "1,8"))
    _write_numeric_csv(data_root / "dark.csv", "pixel_index,counts", ("0,1", "1,2"))
    _write_numeric_csv(
        data_root / "wavelength.csv",
        "pixel_index,wavelength_m,wavelength_standard_uncertainty_m",
        ("0,6.5e-7,1e-11", "1,6.6e-7,1e-11"),
    )
    _write_numeric_csv(
        data_root / "ilsf.csv",
        "wavelength_m,ilsf_fwhm_m,ilsf_lorentz_fraction",
        ("6.5e-7,5e-10,0.1", "6.6e-7,5.1e-10,0.1"),
    )
    _write_numeric_csv(
        data_root / "response.csv",
        "wavelength_m,relative_response,relative_standard_uncertainty",
        ("6.5e-7,0.8,0.02", "6.6e-7,0.9,0.02"),
    )
    payload = _manifest_payload(data_root)
    manifest_path = tmp_path / "intake.yaml"
    manifest_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return manifest_path, data_root, payload


def test_valid_intake_is_ready_for_human_review_and_keeps_every_file(
    synthetic_intake: tuple[Path, Path, dict[str, object]],
) -> None:
    manifest_path, data_root, _ = synthetic_intake
    loaded = load_experiment_intake_manifest(manifest_path)
    report = inspect_experiment_intake(loaded, data_root=data_root)

    assert report.intake_id == "synthetic-intake-test-only"
    assert report.status == "ready_for_human_review"
    assert len(report.files) == 5
    assert all(record.status == "verified" for record in report.files)
    assert {record.row_count for record in report.files} == {2}
    assert report.failed_file_count == 0
    assert report.measurement_count == 1
    assert report.measurements[0].status == "machine_valid"
    assert report.measurements[0].blocking_file_ids == ()


def test_hash_failure_is_retained_in_report(
    synthetic_intake: tuple[Path, Path, dict[str, object]],
) -> None:
    manifest_path, data_root, _ = synthetic_intake
    (data_root / "sample.csv").write_text("pixel_index,counts\n0,99\n", encoding="utf-8")

    report = inspect_experiment_intake(
        load_experiment_intake_manifest(manifest_path), data_root=data_root
    )

    assert report.status == "machine_validation_failed"
    assert len(report.files) == 5
    failed = [record for record in report.files if record.status == "failed"]
    assert len(failed) == 1
    assert failed[0].file_id == "sample"
    assert failed[0].error_type == "FileHashMismatch"
    assert report.measurements[0].status == "blocked_by_file_failure"
    assert report.measurements[0].blocking_file_ids == ("sample",)


def test_non_monotonic_wavelength_is_a_preserved_file_failure(
    synthetic_intake: tuple[Path, Path, dict[str, object]],
) -> None:
    manifest_path, data_root, payload = synthetic_intake
    _write_numeric_csv(
        data_root / "response.csv",
        "wavelength_m,relative_response,relative_standard_uncertainty",
        ("6.6e-7,0.8,0.02", "6.5e-7,0.9,0.02"),
    )
    response = next(item for item in payload["files"] if item["file_id"] == "response")
    response["sha256"] = _sha256(data_root / "response.csv")
    manifest_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")

    report = inspect_experiment_intake(
        load_experiment_intake_manifest(manifest_path), data_root=data_root
    )

    failed = [record for record in report.files if record.status == "failed"]
    assert [(record.file_id, record.error_type) for record in failed] == [
        ("response", "NumericContentError")
    ]
    assert "strictly increasing" in (failed[0].error_message or "")


def test_manifest_rejects_path_traversal_and_wrong_calibration_role(
    synthetic_intake: tuple[Path, Path, dict[str, object]],
) -> None:
    _, _, payload = synthetic_intake
    payload["files"][0]["relative_path"] = "../outside.csv"
    with pytest.raises(ValidationError, match="relative_path"):
        ExperimentIntakeManifest.model_validate(payload)

    payload["files"][0]["relative_path"] = "sample.csv"
    payload["calibration_bundles"][0]["wavelength_file_id"] = "sample"
    with pytest.raises(ValidationError, match="wavelength_calibration"):
        ExperimentIntakeManifest.model_validate(payload)


def test_approved_review_requires_identity_all_checks_and_reviewed_rights(
    synthetic_intake: tuple[Path, Path, dict[str, object]],
) -> None:
    _, _, payload = synthetic_intake
    review = payload["human_review"]
    review["status"] = "approved"
    review["reviewer"] = "test reviewer"
    review["reviewed_at"] = "2026-09-14T12:00:00+08:00"
    with pytest.raises(ValidationError, match="all human review checks"):
        ExperimentIntakeManifest.model_validate(payload)

    for key in review["checks"]:
        review["checks"][key] = True
    payload["files"][0]["license_status"] = "unknown"
    with pytest.raises(ValidationError, match="unknown file rights"):
        ExperimentIntakeManifest.model_validate(payload)


def test_manifest_requires_timezone_and_unique_spectrum_assignment(
    synthetic_intake: tuple[Path, Path, dict[str, object]],
) -> None:
    _, _, payload = synthetic_intake
    payload["measurements"][0]["acquired_at"] = "2026-09-14T10:00:00"
    with pytest.raises(ValidationError, match="timezone offset"):
        ExperimentIntakeManifest.model_validate(payload)

    payload["measurements"][0]["acquired_at"] = "2026-09-14T10:00:00+08:00"
    duplicate = dict(payload["measurements"][0])
    duplicate["measurement_id"] = "second-synthetic-measurement"
    duplicate["condition_id"] = "second-synthetic-condition"
    duplicate["replicate_id"] = "second-synthetic-replicate"
    payload["measurements"].append(duplicate)
    with pytest.raises(ValidationError, match="measurement spectrum assignment"):
        ExperimentIntakeManifest.model_validate(payload)


def test_report_writer_hashes_content_and_refuses_overwrite(
    synthetic_intake: tuple[Path, Path, dict[str, object]], tmp_path: Path
) -> None:
    manifest_path, data_root, _ = synthetic_intake
    report = inspect_experiment_intake(
        load_experiment_intake_manifest(manifest_path), data_root=data_root
    )
    output_path = tmp_path / "audit" / "intake-report.json"

    written = write_experiment_intake_report(report, output_path)
    payload = json.loads(written.read_text(encoding="utf-8"))
    content_hash = payload.pop("content_sha256")
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")

    assert content_hash == hashlib.sha256(canonical).hexdigest()
    loaded_report = load_experiment_intake_report(written)
    assert loaded_report.report == report
    assert loaded_report.content_sha256 == content_hash
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_experiment_intake_report(report, output_path)

    payload["failed_file_count"] = 1
    written.write_text(json.dumps({**payload, "content_sha256": content_hash}), encoding="utf-8")
    with pytest.raises(ValueError, match="content hash"):
        load_experiment_intake_report(written)


def test_cli_validates_intake_and_writes_audit_report(
    synthetic_intake: tuple[Path, Path, dict[str, object]], tmp_path: Path
) -> None:
    manifest_path, data_root, _ = synthetic_intake
    report_path = tmp_path / "cli-audit.json"

    result = CliRunner().invoke(
        app,
        [
            "experiment",
            "validate-intake",
            str(manifest_path),
            str(data_root),
            "--report-path",
            str(report_path),
        ],
    )

    assert result.exit_code == 0, result.output
    assert "status: ready_for_human_review" in result.output
    assert "files: 5; verified: 5; failed: 0" in result.output
    assert report_path.exists()
