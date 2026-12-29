"""Read-only real OES and SR430 experimental CLI commands."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from arspectwin.atomic import (
    file_sha256,
)
from arspectwin.cli_commands.apps import experiment_app
from arspectwin.cli_commands.common import (
    _emit_experiment_json,
)
from arspectwin.experiment import (
    assemble_experimental_observations,
    inspect_experiment_intake,
    load_experiment_intake_manifest,
    load_experiment_intake_report,
    load_experimental_preprocessing_config,
    preprocess_experimental_observations,
    write_experiment_intake_report,
)
from arspectwin.experiment.sr430 import compare_sr430_raw_counts, load_sr430_wavelength_scan
from arspectwin.infer import (
    load_full_calibration_covariance_snapshot,
    validate_experimental_forward_trial_artifact,
)
from arspectwin.infer.experimental_rehearsal_files import run_m1_rehearsal_from_files


@experiment_app.command("inspect-covariance-snapshot")
def inspect_covariance_snapshot(metadata_path: Path, data_root: Path) -> None:
    """Check external reference-bound full covariance identities without endorsing its method."""

    try:
        provider = load_full_calibration_covariance_snapshot(metadata_path, data_root=data_root)
        for path, expected in (
            (provider.metadata_path, provider.metadata_file_sha256),
            (provider.npz_path, provider.npz_file_sha256),
            (provider.method_document_path, provider.method_document_sha256),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"covariance snapshot source changed: {path.name}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"covariance snapshot blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"snapshot: {provider.snapshot_id}; version: {provider.provider_version}")
    typer.echo(f"review: {provider.review_status}; reviewer: {provider.reviewer}")
    typer.echo(f"scope: {provider.scope}")
    typer.echo(
        f"measurement: {provider.measurement_id}; "
        f"calibration: {provider.calibration_id}; "
        f"instrument context: {provider.instrument_context_id}"
    )
    typer.echo(
        f"pixels: {provider.pixel_index.size}; "
        f"matrix shape: {provider.covariance_matrix_counts2.shape}; units: counts^2"
    )
    typer.echo(f"metadata file hash: {provider.metadata_file_sha256}")
    typer.echo(f"covariance NPZ file hash: {provider.npz_file_sha256}")
    typer.echo(f"method document hash: {provider.method_document_sha256}")
    typer.echo(f"implementation hash: {provider.implementation_sha256}")
    source = provider.source
    typer.echo(
        f"source: {source.source_id}; version: {source.source_version}; "
        f"access: {source.access_date}; hash: {source.source_hash}; "
        f"rights: {source.license_status.value}"
    )
    typer.echo("scientific completeness: not machine-certified")
    typer.echo("parameter optimization: not supported by this static reference snapshot")


@experiment_app.command("validate-forward-trials")
def validate_experimental_forward_trials(output_directory: Path) -> None:
    """Check saved forward trials for completeness, hashes and statuses only."""

    try:
        validated = validate_experimental_forward_trial_artifact(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid forward trials: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid forward-trial artifact: {validated.model_kind}")
    typer.echo(f"measurement: {validated.measurement_id}")
    typer.echo(f"trials: {validated.total_trials}; raw compared: {validated.raw_compared_trials}")
    typer.echo(
        f"blocked: {validated.blocked_trials}; exceptions: {validated.evaluator_exception_trials}"
    )
    typer.echo(f"weighted likelihoods: {validated.weighted_likelihood_trials}")
    typer.echo("scientific approval: not evaluated by this command")


@experiment_app.command("inspect-sr430-scan")
def inspect_sr430_scan_command(
    scan_csv: Path,
    output: Annotated[Path | None, typer.Option(help="Write a new JSON report.")] = None,
) -> None:
    """Verify an SR430 wavelength-scan export and report setpoints, live times and counts."""
    try:
        observation = load_sr430_wavelength_scan(scan_csv)
        _emit_experiment_json(observation.model_dump_json(indent=2), output)
    except (OSError, ValueError) as error:
        typer.echo(f"SR430 scan blocked: {error}", err=True)
        raise typer.Exit(code=1) from error


@experiment_app.command("predict-sr430-counts")
def predict_sr430_counts_command(
    scan_csv: Path,
    request_json: Path,
    output: Annotated[Path, typer.Option(help="New prediction JSON in the request directory.")],
) -> None:
    """Generate a raw-count prediction for a hash-bound synthetic SR430 scan."""
    from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError
    from arspectwin.sr430_forward import generate_sr430_raw_prediction

    try:
        if output.resolve().parent != request_json.resolve().parent:
            raise ValueError("SR430 prediction output must share the request bundle directory")
        prediction = generate_sr430_raw_prediction(scan_csv, request_json)
        _emit_experiment_json(prediction.model_dump_json(indent=2), output)
    except (OSError, ValueError, ScanAcquisitionBlockedError) as error:
        typer.echo(f"SR430 prediction blocked: {error}", err=True)
        raise typer.Exit(code=1) from error


@experiment_app.command("compare-sr430-counts")
def compare_sr430_counts_command(
    scan_csv: Path,
    prediction_json: Path,
    output: Annotated[Path | None, typer.Option(help="Write a new JSON report.")] = None,
) -> None:
    """Compare source-bound predictions and raw SR430 counts on identical scan setpoints."""
    try:
        comparison = compare_sr430_raw_counts(scan_csv, prediction_json)
        _emit_experiment_json(comparison.model_dump_json(indent=2), output)
    except (OSError, ValueError) as error:
        typer.echo(f"SR430 comparison blocked: {error}", err=True)
        raise typer.Exit(code=1) from error


@experiment_app.command("import-spectra-object")
def import_spectra_object_command(
    object_json: Path,
    data_root: Path,
    sha256: Annotated[str, typer.Option(help="Expected SHA-256 of the upstream object file.")],
    output: Annotated[Path | None, typer.Option(help="Write a new local import JSON.")] = None,
) -> None:
    """Read the exchange profile without changing the upstream object or EXP-AR approval."""
    from arspectwin.experiment.spectra_object import import_spectra_object

    try:
        result = import_spectra_object(object_json, expected_sha256=sha256, data_root=data_root)
        _emit_experiment_json(result.model_dump_json(indent=2), output)
    except (ValueError, OSError) as error:
        typer.echo(f"spectra-object import blocked: {error}", err=True)
        raise typer.Exit(code=1) from error


@experiment_app.command("run-m1-rehearsal")
def run_experimental_m1_rehearsal_files_command(
    config_path: Path,
    bundle_root: Path,
) -> None:
    """Read hash-bound files and print every M1 measurement/trial status without fitting."""

    try:
        run = run_m1_rehearsal_from_files(config_path, bundle_root=bundle_root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 rehearsal setup blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    rehearsal = run.rehearsal
    typer.echo(f"run: {run.run_id}; config hash: {run.config_file_sha256}")
    typer.echo(
        f"measurements: {rehearsal.total_measurements}; "
        f"evaluated: {rehearsal.evaluated_measurements}; "
        f"blocked: {rehearsal.blocked_measurements}"
    )
    for record in rehearsal.records:
        if record.status == "blocked":
            typer.echo(
                f"blocked: {record.measurement_id} [{record.stage}/{record.reason_code}] "
                f"{record.error_message}",
                err=True,
            )
            continue
        assert record.trials is not None
        trials = record.trials
        typer.echo(
            f"evaluated: {record.measurement_id}; trials: {trials.total_trials}; "
            f"raw compared: {trials.raw_compared_trials}; trial blocked: {trials.blocked_trials}; "
            f"weighted: {trials.weighted_likelihood_trials}"
        )
        for trial in trials.trials:
            if trial.status != "evaluated":
                typer.echo(
                    f"trial blocked: {record.measurement_id} #{trial.trial_index} "
                    f"[{trial.reason_code}] {trial.error_message}",
                    err=True,
                )
    typer.echo("scientific approval: not evaluated by this command")
    if rehearsal.blocked_measurements:
        raise typer.Exit(code=2)


@experiment_app.command("validate-intake")
def validate_experiment_intake(
    manifest_path: Path,
    data_root: Path,
    report_path: Annotated[
        Path | None,
        typer.Option(help="Optional new JSON report path; existing files are never overwritten."),
    ] = None,
) -> None:
    """Verify every declared experimental/calibration CSV and its provenance hash."""

    try:
        loaded = load_experiment_intake_manifest(manifest_path)
        report = inspect_experiment_intake(loaded, data_root=data_root)
        written = (
            write_experiment_intake_report(report, report_path) if report_path is not None else None
        )
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"intake invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"intake: {report.intake_id}")
    typer.echo(f"status: {report.status}")
    typer.echo(
        f"files: {report.file_count}; verified: {report.verified_file_count}; "
        f"failed: {report.failed_file_count}"
    )
    typer.echo(
        f"measurements: {report.measurement_count}; machine-valid: "
        f"{report.machine_valid_measurement_count}; blocked: {report.blocked_measurement_count}"
    )
    typer.echo(f"human review: {report.human_review_status.value}")
    for record in report.files:
        if record.status == "failed":
            typer.echo(
                f"failed file: {record.file_id} [{record.error_type}] {record.error_message}",
                err=True,
            )
    if written is not None:
        typer.echo(f"report: {written}")
    if report.status == "machine_validation_failed":
        raise typer.Exit(code=1)


@experiment_app.command("inspect-observations")
def inspect_experimental_observations(
    manifest_path: Path,
    report_path: Path,
    data_root: Path,
    review_policy: str = typer.Option(
        "approved_only",
        help="approved_only for scientific use; machine_valid for explicit development access.",
    ),
) -> None:
    """Inspect the read-only adapter from audited CSV files to aligned measurement arrays."""

    try:
        manifest = load_experiment_intake_manifest(manifest_path)
        report = load_experiment_intake_report(report_path)
        assembly = assemble_experimental_observations(
            manifest,
            report,
            data_root=data_root,
            review_policy=review_policy,
        )
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"experimental observation inspection failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"intake: {assembly.intake_id}")
    typer.echo(f"review policy: {assembly.review_policy.value}")
    typer.echo(
        f"measurements: {len(assembly.records)}; loaded: {assembly.loaded_count}; "
        f"blocked: {assembly.blocked_count}"
    )
    typer.echo(f"approved for scientific use: {assembly.approved_for_scientific_use_count}")
    for record in assembly.records:
        if record.status == "blocked":
            typer.echo(
                f"blocked: {record.measurement_id} [{record.reason_code}] {record.error_message}",
                err=True,
            )
    if assembly.blocked_count:
        raise typer.Exit(code=2)


@experiment_app.command("inspect-preprocessing")
def inspect_experimental_preprocessing(
    config_path: Path,
    manifest_path: Path,
    report_path: Path,
    data_root: Path,
    review_policy: str = typer.Option(
        "approved_only",
        help="approved_only for scientific use; machine_valid for explicit development access.",
    ),
) -> None:
    """Inspect dark-processing readiness without writing transformed experimental data."""

    try:
        loaded_config = load_experimental_preprocessing_config(config_path)
        manifest = load_experiment_intake_manifest(manifest_path)
        report = load_experiment_intake_report(report_path)
        observations = assemble_experimental_observations(
            manifest,
            report,
            data_root=data_root,
            review_policy=review_policy,
        )
        prepared = preprocess_experimental_observations(
            observations,
            config=loaded_config.config,
            config_file_sha256=loaded_config.file_hash,
        )
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"experimental preprocessing inspection failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"preprocessing: {prepared.preprocessing_id}")
    typer.echo(
        f"measurements: {len(prepared.records)}; processed: {prepared.processed_count}; "
        f"blocked: {prepared.blocked_count}"
    )
    typer.echo(f"weighted-inference ready: {prepared.weighted_inference_ready_count}")
    typer.echo(
        "dark subtraction: "
        f"{'enabled' if loaded_config.config.dark_subtraction_enabled else 'disabled'}"
    )
    typer.echo(f"uncertainty mode: {loaded_config.config.uncertainty_mode}")
    for record in prepared.records:
        if record.status == "blocked":
            typer.echo(
                f"blocked: {record.measurement_id} [{record.reason_code}] {record.error_message}",
                err=True,
            )
    if prepared.blocked_count:
        raise typer.Exit(code=2)

