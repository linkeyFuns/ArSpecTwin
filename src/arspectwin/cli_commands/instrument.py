"""Spectrometer validation and calibration CLI commands."""

from __future__ import annotations

from pathlib import Path

import typer
from pydantic import ValidationError

from arspectwin.atomic import (
    file_sha256,
)
from arspectwin.cli_commands.apps import instrument_app
from arspectwin.experiment import (
    build_calibration_acquisition_request,
    load_calibration_acquisition_request_config,
    validate_calibration_acquisition_request_bundle,
    write_calibration_acquisition_request_bundle,
)
from arspectwin.infer.ilsf_width_constraint import (
    require_independent_ilsf_width_constraint,
)
from arspectwin.instrument import (
    load_detector_electronics_snapshot,
    load_general_spectrometer_config,
)


@instrument_app.command("validate")
def validate_instrument(path: Path) -> None:
    """Validate a spectrometer YAML model and print its scope and identity."""

    try:
        loaded = load_general_spectrometer_config(path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    scope = "simulation assumptions" if loaded.config.simulation_assumption_only else "calibration"
    typer.echo(f"valid instrument model: {loaded.model.model_id}")
    typer.echo(f"scope: {scope}")
    typer.echo(f"pixels: {loaded.model.pixel_centers_m.size}")
    typer.echo(f"file hash: {loaded.file_hash}")


@instrument_app.command("prepare-calibration-request")
def prepare_calibration_request(
    config_path: Path,
    instrument_path: Path,
    output_directory: Path,
) -> None:
    """Prepare a provenance-bound calibration request containing no measured values."""

    try:
        loaded_config = load_calibration_acquisition_request_config(config_path)
        instrument = load_general_spectrometer_config(instrument_path)
        request = build_calibration_acquisition_request(
            config=loaded_config.config,
            config_file_sha256=loaded_config.file_hash,
            instrument=instrument,
        )
        written = write_calibration_acquisition_request_bundle(request, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"calibration request preparation failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"request: {request.request_id}")
    typer.echo(f"status: {request.status}")
    typer.echo(f"required tables: {len(request.tables)}")
    typer.echo("calibration values present: false")
    typer.echo(f"bundle: {written}")


@instrument_app.command("validate-calibration-request")
def validate_calibration_request(directory: Path) -> None:
    """Verify a blocked calibration acquisition request and every derived file."""

    try:
        validated = validate_calibration_acquisition_request_bundle(directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid calibration acquisition request: {error}", err=True)
        raise typer.Exit(code=1) from error
    request = validated.request
    typer.echo(f"valid calibration acquisition request: {request.request_id}")
    typer.echo(f"status: {request.status}")
    typer.echo(f"files: {validated.file_count}; required tables: {len(request.tables)}")
    typer.echo("calibration values present: false")


@instrument_app.command("validate-electronics")
def validate_detector_electronics(snapshot_path: Path, source_path: Path) -> None:
    """Validate an externally authored detector-electronics snapshot and exact source file."""

    try:
        loaded = load_detector_electronics_snapshot(snapshot_path)
        source_hash = file_sha256(source_path)
        if source_hash != f"sha256:{loaded.snapshot.source_sha256}":
            raise ValueError("detector electronics source hash does not match snapshot")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid detector electronics snapshot: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid detector electronics snapshot: {loaded.snapshot.snapshot_id}")
    typer.echo(f"review: {loaded.snapshot.review_status}")
    typer.echo(f"source: {loaded.snapshot.source_name} {loaded.snapshot.source_version}")
    typer.echo(f"source hash: {source_hash}")
    typer.echo(f"snapshot file hash: {loaded.file_hash}")


@instrument_app.command("validate-ilsf-width-constraint")
def validate_ilsf_width_constraint_command(
    snapshot_path: Path,
    source_path: Path,
    instrument_config_path: Path,
    line_wavelengths_nm: list[float],
) -> None:
    """Require an independent, reviewed ILSF-width source covering all fit lines."""

    try:
        instrument = load_general_spectrometer_config(instrument_config_path)
        loaded = require_independent_ilsf_width_constraint(
            snapshot_path,
            source_path,
            instrument.model,
            [wavelength_nm * 1e-9 for wavelength_nm in line_wavelengths_nm],
        )
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"ILSF width constraint unavailable: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"usable independent ILSF constraint: {loaded.snapshot.snapshot_id}")
    typer.echo(f"width m: {loaded.snapshot.ilsf_fwhm_m:.12g}")
    typer.echo(f"standard uncertainty m: {loaded.snapshot.standard_uncertainty_m:.12g}")
    typer.echo(f"source hash: {loaded.source_file_sha256}")
    typer.echo(f"snapshot file hash: {loaded.snapshot_file_sha256}")

