from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.experiment.calibration_request import (
    CalibrationAcquisitionRequestConfig,
    build_calibration_acquisition_request,
    load_calibration_acquisition_request,
    load_calibration_acquisition_request_config,
    validate_calibration_acquisition_request_bundle,
    write_calibration_acquisition_request_bundle,
)
from arspectwin.instrument import load_general_spectrometer_config

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INSTRUMENT_PATH = PROJECT_ROOT / "configs/instruments/generic_silicon_oes_v1.yaml"


def _instrument():  # type: ignore[no-untyped-def]
    return load_general_spectrometer_config(INSTRUMENT_PATH)


def _config() -> CalibrationAcquisitionRequestConfig:
    return CalibrationAcquisitionRequestConfig(
        schema_version="1.0.0",
        request_id="synthetic-calibration-acquisition-request",
        review_status="pending_external_acquisition",
        instrument_config_sha256=_instrument().file_hash.removeprefix("sha256:"),
        required_roles=(
            "wavelength_calibration",
            "ilsf_calibration",
            "relative_response_calibration",
            "dark_spectrum",
            "detector_mask",
        ),
    )


def _request():  # type: ignore[no-untyped-def]
    loaded = _instrument()
    return build_calibration_acquisition_request(
        config=_config(),
        config_file_sha256="sha256:" + "4" * 64,
        instrument=loaded,
    )


def test_request_is_blocked_and_generic_geometry_is_not_calibration() -> None:
    request = _request()

    assert request.status == "blocked_missing_calibration_measurements"
    assert request.calibration_values_present is False
    assert request.instrument.simulation_assumption_only is True
    assert request.instrument.geometry_is_calibration is False
    assert request.instrument.wavelength_medium == "air"
    assert request.instrument.pixel_count == 2048
    assert request.instrument.wavelength_min_m == pytest.approx(200e-9)
    assert request.instrument.wavelength_max_m == pytest.approx(1100e-9)


def test_request_has_exact_si_table_contracts_and_no_measurement_rows() -> None:
    request = _request()
    tables = {table.role: table for table in request.tables}

    assert tuple(tables) == _config().required_roles
    assert tables["wavelength_calibration"].columns == (
        "pixel_index",
        "wavelength_m",
        "wavelength_standard_uncertainty_m",
    )
    assert tables["ilsf_calibration"].units["ilsf_fwhm_m"] == "m"
    assert tables["relative_response_calibration"].units["relative_response"] == (
        "dimensionless"
    )
    assert tables["dark_spectrum"].columns == ("pixel_index", "counts")
    assert tables["detector_mask"].columns == (
        "pixel_index",
        "saturated",
        "bad_pixel",
        "cosmic_ray",
    )
    assert all(table.measurement_row_count == 0 for table in request.tables)


def test_request_preserves_missing_metadata_and_pending_human_checks() -> None:
    request = _request()

    assert request.required_metadata
    assert all(record.status == "missing" for record in request.required_metadata)
    assert request.human_acceptance_checks
    assert all(check.decision == "pending" for check in request.human_acceptance_checks)
    assert "calibration_session_id" in {
        record.field_id for record in request.required_metadata
    }
    assert "source_sha256" in {record.field_id for record in request.required_metadata}


def test_config_rejects_missing_or_duplicate_role() -> None:
    payload = _config().model_dump()
    payload["required_roles"] = payload["required_roles"][:-1]
    with pytest.raises(ValueError, match="required calibration roles"):
        CalibrationAcquisitionRequestConfig.model_validate(payload)

    payload = _config().model_dump()
    payload["required_roles"] = (*payload["required_roles"][:-1], "dark_spectrum")
    with pytest.raises(ValueError, match="required calibration roles"):
        CalibrationAcquisitionRequestConfig.model_validate(payload)


def test_builder_rejects_instrument_hash_drift() -> None:
    payload = _config().model_dump()
    payload["instrument_config_sha256"] = "9" * 64
    config = CalibrationAcquisitionRequestConfig.model_validate(payload)

    with pytest.raises(ValueError, match="instrument configuration hash"):
        build_calibration_acquisition_request(
            config=config,
            config_file_sha256="sha256:" + "4" * 64,
            instrument=_instrument(),
        )


def test_bundle_is_immutable_and_detects_tampering(tmp_path: Path) -> None:
    destination = write_calibration_acquisition_request_bundle(
        _request(), tmp_path / "bundle"
    )
    validated = validate_calibration_acquisition_request_bundle(destination)

    assert validated.file_count == 3
    assert validated.request.calibration_values_present is False
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_calibration_acquisition_request_bundle(_request(), destination)

    instructions = destination / "ACQUISITION_INSTRUCTIONS.md"
    instructions.write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="ACQUISITION_INSTRUCTIONS.md"):
        validate_calibration_acquisition_request_bundle(destination)


def test_loader_detects_content_hash_tampering(tmp_path: Path) -> None:
    destination = write_calibration_acquisition_request_bundle(
        _request(), tmp_path / "bundle"
    )
    request_path = destination / "request.json"
    payload = json.loads(request_path.read_text(encoding="utf-8"))
    payload["status"] = "changed"
    request_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="content hash"):
        load_calibration_acquisition_request(request_path)


def test_config_loader_and_cli_bundle_validation(tmp_path: Path) -> None:
    config_path = tmp_path / "request.yaml"
    config_path.write_text(
        yaml.safe_dump(_config().model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
    loaded = load_calibration_acquisition_request_config(config_path)
    assert loaded.file_hash.startswith("sha256:")

    destination = tmp_path / "bundle"
    result = CliRunner().invoke(
        app,
        [
            "instrument",
            "prepare-calibration-request",
            str(config_path),
            str(INSTRUMENT_PATH),
            str(destination),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "blocked_missing_calibration_measurements" in result.output
    assert "calibration values present: false" in result.output

    result = CliRunner().invoke(
        app,
        ["instrument", "validate-calibration-request", str(destination)],
    )
    assert result.exit_code == 0, result.output
    assert "files: 3" in result.output
