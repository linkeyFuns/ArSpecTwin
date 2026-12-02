from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.experiment import (
    assemble_experimental_observations,
    inspect_experiment_intake,
    load_experiment_intake_manifest,
    load_experiment_intake_report,
    write_experiment_intake_report,
)


def _sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _write_csv(path: Path, header: str, rows: tuple[str, ...]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")


def _build_intake(
    tmp_path: Path,
    *,
    approved: bool,
    include_mask: bool = True,
    mask_rows: tuple[str, ...] = ("0,0,0,0", "1,0,1,0", "2,1,0,0"),
) -> tuple[Path, Path, Path]:
    data_root = tmp_path / "raw"
    exports = {
        "sample": (
            "sample_spectrum",
            "sample.csv",
            "pixel_index,counts",
            ("0,12", "1,8", "2,3"),
        ),
        "dark": (
            "dark_spectrum",
            "dark.csv",
            "pixel_index,counts",
            ("0,1", "1,2", "2,1"),
        ),
        "wave": (
            "wavelength_calibration",
            "wavelength.csv",
            "pixel_index,wavelength_m,wavelength_standard_uncertainty_m",
            ("0,6.5e-7,1e-11", "1,6.6e-7,1e-11", "2,6.7e-7,2e-11"),
        ),
        "ilsf": (
            "ilsf_calibration",
            "ilsf.csv",
            "wavelength_m,ilsf_fwhm_m,ilsf_lorentz_fraction",
            ("6.5e-7,5e-10,0.1", "6.7e-7,5.1e-10,0.2"),
        ),
        "response": (
            "relative_response_calibration",
            "response.csv",
            "wavelength_m,relative_response,relative_standard_uncertainty",
            ("6.5e-7,0.8,0.02", "6.7e-7,0.9,0.03"),
        ),
    }
    if include_mask:
        exports["mask"] = (
            "detector_mask",
            "mask.csv",
            "pixel_index,saturated,bad_pixel,cosmic_ray",
            mask_rows,
        )
    for _file_id, (_role, relative_path, header, rows) in exports.items():
        _write_csv(data_root / relative_path, header, rows)

    units = {
        "pixel_index": "dimensionless",
        "counts": "count",
        "wavelength_m": "m",
        "wavelength_standard_uncertainty_m": "m",
        "ilsf_fwhm_m": "m",
        "ilsf_lorentz_fraction": "dimensionless",
        "relative_response": "dimensionless",
        "relative_standard_uncertainty": "dimensionless",
        "saturated": "dimensionless",
        "bad_pixel": "dimensionless",
        "cosmic_ray": "dimensionless",
    }
    files = []
    for file_id, (role, relative_path, header, _rows) in exports.items():
        columns = tuple(header.split(","))
        files.append(
            {
                "file_id": file_id,
                "role": role,
                "relative_path": relative_path,
                "sha256": _sha256(data_root / relative_path),
                "source_name": "synthetic unit-test fixture",
                "source_version": "test-only",
                "access_date": "2026-09-15",
                "license_status": "reviewed",
                "columns": columns,
                "units": {column: units[column] for column in columns},
            }
        )
    review = {
        "status": "approved" if approved else "pending",
        "reviewer": "synthetic test reviewer" if approved else None,
        "reviewed_at": "2026-09-15T12:00:00+08:00" if approved else None,
        "checks": {
            "line_selection_reviewed": approved,
            "calibration_provenance_reviewed": approved,
            "experimental_conditions_reviewed": approved,
            "data_rights_reviewed": approved,
        },
        "notes": ["synthetic unit test only"] if approved else [],
    }
    payload = {
        "schema_version": "1.0.0",
        "intake_id": "synthetic-adapter-intake-test-only",
        "experiment_protocol_id": "EXP-AR-v1.0.0",
        "instrument_id": "synthetic-instrument-test-only",
        "files": files,
        "calibration_bundles": [
            {
                "calibration_id": "synthetic-calibration-test-only",
                "wavelength_file_id": "wave",
                "ilsf_file_id": "ilsf",
                "relative_response_file_id": "response",
                "wavelength_medium": "air",
            }
        ],
        "measurements": [
            {
                "measurement_id": "synthetic-measurement-test-only",
                "condition_id": "synthetic-condition-test-only",
                "replicate_id": "synthetic-replicate-test-only",
                "acquired_at": "2026-09-15T10:00:00+08:00",
                "dataset_role": "development",
                "spectrum_file_id": "sample",
                "dark_file_id": "dark",
                "detector_mask_file_id": "mask" if include_mask else None,
                "calibration_id": "synthetic-calibration-test-only",
                "pressure_Pa": 100.0,
                "exposure_s": 0.1,
                "quality_flags": [],
            }
        ],
        "human_review": review,
    }
    manifest_path = tmp_path / "intake.yaml"
    manifest_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    loaded = load_experiment_intake_manifest(manifest_path)
    report = inspect_experiment_intake(loaded, data_root=data_root)
    report_path = tmp_path / "intake-report.json"
    write_experiment_intake_report(report, report_path)
    return manifest_path, report_path, data_root


def _assemble(
    manifest_path: Path,
    report_path: Path,
    data_root: Path,
    *,
    review_policy: str = "approved_only",
):  # type: ignore[no-untyped-def]
    return assemble_experimental_observations(
        load_experiment_intake_manifest(manifest_path),
        load_experiment_intake_report(report_path),
        data_root=data_root,
        review_policy=review_policy,
    )


def test_approved_intake_loads_aligned_raw_observation_without_subtraction(
    tmp_path: Path,
) -> None:
    manifest_path, report_path, data_root = _build_intake(tmp_path, approved=True)

    assembly = _assemble(manifest_path, report_path, data_root)
    record = assembly.records[0]
    assert assembly.loaded_count == 1
    assert assembly.blocked_count == 0
    assert record.status == "loaded"
    assert record.observation is not None
    observation = record.observation
    np.testing.assert_array_equal(observation.pixel_index, [0, 1, 2])
    np.testing.assert_allclose(observation.counts, [12.0, 8.0, 3.0])
    np.testing.assert_allclose(observation.dark_counts, [1.0, 2.0, 1.0])
    np.testing.assert_array_equal(observation.usable_mask, [True, False, False])
    assert observation.wavelength_medium == "air"
    assert observation.exposure_s == pytest.approx(0.1)
    assert observation.approved_for_scientific_use is True
    assert observation.counts.flags.writeable is False


def test_pending_review_is_blocked_by_default_but_available_for_development(
    tmp_path: Path,
) -> None:
    manifest_path, report_path, data_root = _build_intake(tmp_path, approved=False)

    blocked = _assemble(manifest_path, report_path, data_root)
    assert blocked.records[0].status == "blocked"
    assert blocked.records[0].reason_code == "human_review_not_approved"

    development = _assemble(
        manifest_path,
        report_path,
        data_root,
        review_policy="machine_valid",
    )
    assert development.records[0].status == "loaded"
    assert development.records[0].observation is not None
    assert development.records[0].observation.approved_for_scientific_use is False


def test_pixel_misalignment_is_retained_as_blocked_record(tmp_path: Path) -> None:
    manifest_path, report_path, data_root = _build_intake(
        tmp_path,
        approved=True,
        mask_rows=("0,0,0,0", "2,0,1,0", "3,1,0,0"),
    )

    assembly = _assemble(manifest_path, report_path, data_root)
    assert assembly.loaded_count == 0
    assert assembly.blocked_count == 1
    assert assembly.records[0].status == "blocked"
    assert assembly.records[0].reason_code == "pixel_alignment_error"
    assert assembly.records[0].error_message is not None


def test_missing_detector_mask_is_explicitly_blocked(tmp_path: Path) -> None:
    manifest_path, report_path, data_root = _build_intake(
        tmp_path,
        approved=True,
        include_mask=False,
    )

    assembly = _assemble(manifest_path, report_path, data_root)
    assert assembly.records[0].status == "blocked"
    assert assembly.records[0].reason_code == "missing_detector_mask"


def test_report_manifest_binding_mismatch_is_global_contract_error(tmp_path: Path) -> None:
    first = _build_intake(tmp_path / "first", approved=True)
    second = _build_intake(tmp_path / "second", approved=True)

    second_manifest = second[0]
    second_manifest.write_text(
        second_manifest.read_text(encoding="utf-8").replace(
            "synthetic-adapter-intake-test-only",
            "different-synthetic-intake-test-only",
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="report manifest hash"):
        _assemble(second_manifest, first[1], second[2])


def test_cli_reports_loaded_and_blocked_counts(tmp_path: Path) -> None:
    manifest_path, report_path, data_root = _build_intake(tmp_path, approved=True)

    result = CliRunner().invoke(
        app,
        [
            "experiment",
            "inspect-observations",
            str(manifest_path),
            str(report_path),
            str(data_root),
        ],
    )

    assert result.exit_code == 0, result.output
    assert "measurements: 1; loaded: 1; blocked: 0" in result.output
    assert "approved for scientific use: 1" in result.output
