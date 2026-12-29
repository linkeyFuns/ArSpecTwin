"""Data snapshot, NIST, LXCat, and BOLSIG CLI commands."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from arspectwin import __version__
from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    map_ground_excitation_to_atomic_levels,
    match_line_selection,
    parse_lxcat_cross_sections,
    snapshot_from_nist_asd_tsv,
    write_atomic_snapshot_yaml,
)
from arspectwin.cli_commands.apps import data_app
from arspectwin.kinetics import (
    build_bolsig_run_request,
    build_ground_excitation_snapshot,
    load_bolsig_run_metadata,
    load_bolsig_run_request_config,
    load_rate_coefficient_snapshot,
    load_reduced_cr_topology,
    parse_bolsig_rate_table_csv,
    validate_bolsig_import_against_request,
    validate_bolsig_run_request_bundle,
    validate_reduced_cr_topology,
    write_bolsig_import_failures_yaml,
    write_bolsig_run_request_bundle,
    write_rate_coefficient_snapshot_yaml,
)


@data_app.command("validate")
def validate_data(
    path: Path,
    expected_sha256: Annotated[str | None, typer.Option("--expected-sha256")] = None,
) -> None:
    """Validate an atomic-data YAML snapshot and print its identity."""

    try:
        loaded = load_atomic_snapshot(path, expected_sha256=expected_sha256)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid snapshot: {loaded.snapshot.snapshot_id}")
    typer.echo(f"levels: {len(loaded.snapshot.levels)}")
    typer.echo(f"transitions: {len(loaded.snapshot.transitions)}")
    typer.echo(f"file hash: {loaded.file_hash}")
    typer.echo(f"integrity: {loaded.integrity_status}; not scientific or redistribution approval")


@data_app.command("validate-source-manifest")
def validate_source_data(
    path: Path,
    data_root: Annotated[Path, typer.Option("--data-root")],
    expected_sha256: Annotated[str | None, typer.Option("--expected-sha256")] = None,
    atomic: Annotated[bool, typer.Option("--atomic/--no-atomic")] = False,
    for_release: Annotated[bool, typer.Option("--for-release/--local-use")] = False,
) -> None:
    """Check source artifact bytes without rewriting manifests or approving physics."""
    from arspectwin.atomic.manifest import (
        load_atomic_snapshot_from_manifest,
        validate_source_manifest,
    )

    try:
        checked = validate_source_manifest(
            path, data_root=data_root, expected_sha256=expected_sha256, for_release=for_release
        )
        snapshot = None
        if atomic:
            snapshot = load_atomic_snapshot_from_manifest(
                path, data_root=data_root, expected_sha256=checked.manifest.file_hash,
                for_release=for_release,
            )
        record = {
            "manifest_id": checked.manifest.manifest_id,
            "manifest_sha256": checked.manifest.file_hash,
            "manifest_integrity": checked.manifest.integrity_status,
            "artifact_integrity": "verified",
            "checked_artifact_count": len(checked.checked_paths),
            "snapshot_id": None if snapshot is None else snapshot.snapshot.snapshot_id,
            "review_status": checked.manifest.review_status,
            "redistribution_allowed": checked.manifest.redistribution_allowed,
            "commercial_use_allowed": checked.manifest.commercial_use_allowed,
            "human_review_granted": checked.manifest.human_review_granted,
            "unverified_references": checked.manifest.unverified_references,
            "scientific_validation_performed": False,
        }
    except (OSError, ValueError) as error:
        typer.echo(f"invalid source manifest: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(json.dumps(record, ensure_ascii=False, indent=2))


@data_app.command("photon-energy-audit")
def photon_energy_audit(
    snapshot_path: Path,
    selection_path: Annotated[
        Path | None, typer.Option("--selection", help="Optional line-selection YAML.")
    ] = None,
    output_path: Annotated[
        Path | None, typer.Option("--output", help="New JSON file; never overwritten.")
    ] = None,
) -> None:
    """Compare legacy hc/lambda photon energies with level-energy gaps (read-only)."""

    from arspectwin.spectra.photon_energy import audit_photon_energy_conventions

    try:
        loaded = load_atomic_snapshot(snapshot_path)
        transitions = None
        selection_hash = None
        if selection_path is not None:
            selection = load_line_selection(selection_path)
            transitions = match_line_selection(loaded.snapshot, selection)
            selection_hash = file_sha256(selection_path)
        audit = audit_photon_energy_conventions(loaded.snapshot, transitions)
        record = audit.record()
        record["inputs"] = {
            "snapshot_path": str(snapshot_path),
            "snapshot_file_hash": loaded.file_hash,
            "selection_path": None if selection_path is None else str(selection_path),
            "selection_file_hash": selection_hash,
        }
        record["software_version"] = __version__
        if output_path is not None:
            if output_path.exists():
                raise ValueError(f"refusing to overwrite existing output: {output_path}")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with output_path.open("x", encoding="utf-8") as stream:
                json.dump(record, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"audit failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    summary = audit.summary()
    typer.echo(f"snapshot: {audit.snapshot_id}")
    for key, value in summary.items():
        typer.echo(f"{key}: {value}")
    if output_path is not None:
        typer.echo(f"written: {output_path}")


@data_app.command("import-nist-asd")
def import_nist_asd(
    input_path: Path,
    output_path: Path,
    wavelength_min_nm: float = typer.Option(650.0),
    wavelength_max_nm: float = typer.Option(950.0),
    only_4p_to_4s: bool = typer.Option(True),
    require_observed_wavelength: bool = typer.Option(True),
    access_date: str = typer.Option(..., help="Download date in YYYY-MM-DD format."),
    source_version: str = typer.Option("5.12"),
) -> None:
    """Convert a saved official NIST ASD TSV export into a validated local snapshot."""

    try:
        parsed_date = date.fromisoformat(access_date)
        snapshot = snapshot_from_nist_asd_tsv(
            input_path,
            wavelength_min_nm=wavelength_min_nm,
            wavelength_max_nm=wavelength_max_nm,
            access_date=parsed_date,
            source_version=source_version,
            only_4p_to_4s=only_4p_to_4s,
            require_observed_wavelength=require_observed_wavelength,
        )
        written = write_atomic_snapshot_yaml(snapshot, output_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"import failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"snapshot: {snapshot.snapshot_id}")
    typer.echo(f"levels: {len(snapshot.levels)}")
    typer.echo(f"transitions: {len(snapshot.transitions)}")
    typer.echo(f"written: {written}")


@data_app.command("validate-rates")
def validate_rates(path: Path) -> None:
    """Validate an externally generated electron-impact rate-coefficient snapshot."""

    try:
        snapshot = load_rate_coefficient_snapshot(path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    groups = sorted({process.process_group for process in snapshot.processes})
    typer.echo(f"valid rate snapshot: {snapshot.snapshot_id}")
    typer.echo(f"contributor database: {snapshot.contributor_database}")
    typer.echo(f"field range: {snapshot.reduced_field_Td[0]}-{snapshot.reduced_field_Td[-1]} Td")
    typer.echo(f"processes: {len(snapshot.processes)}")
    typer.echo(f"process groups: {groups}")
    typer.echo(f"redistribution allowed: {snapshot.redistribution_allowed}")


@data_app.command("import-bolsig-table")
def import_bolsig_table(
    table_path: Path,
    metadata_path: Path,
    cross_section_path: Path,
    atomic_snapshot_path: Path,
    solver_input_path: Path,
    output_path: Path,
    topology_path: Annotated[Path, typer.Option("--topology", help="Reduced CR topology YAML")],
    request_bundle_path: Annotated[
        Path, typer.Option("--request-bundle", help="Validated BOLSIG+ request bundle")
    ],
) -> None:
    """Import a checked BOLSIG+ interchange table into a ground-excitation rate snapshot."""

    failure_path = output_path.with_suffix(".failures.yaml")
    try:
        table_text = table_path.read_text(encoding="utf-8-sig")
        parsed = parse_bolsig_rate_table_csv(table_text)
        table_hash = file_sha256(table_path).removeprefix("sha256:")
        if parsed.failures:
            written_failure = write_bolsig_import_failures_yaml(
                parsed,
                failure_path,
                solver_output_sha256=table_hash,
            )
            raise ValueError(
                f"table has {len(parsed.failures)} failed rows; report: {written_failure}"
            )
        metadata = load_bolsig_run_metadata(metadata_path)
        request = validate_bolsig_run_request_bundle(request_bundle_path).request
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        topology = load_reduced_cr_topology(topology_path)
        validate_reduced_cr_topology(topology.topology, atomic.snapshot, atomic.file_hash)
        cross_section_text = cross_section_path.read_text(encoding="utf-8-sig")
        cross_sections = parse_lxcat_cross_sections(cross_section_text)
        mapped = map_ground_excitation_to_atomic_levels(
            cross_sections,
            atomic.snapshot,
            tolerance_eV=request.mapping_tolerance_eV,
        )
        validate_bolsig_import_against_request(
            request,
            parsed,
            metadata=metadata,
            metadata_file_sha256=file_sha256(metadata_path),
            atomic=atomic,
            lxcat_dataset=cross_sections,
            lxcat_file_sha256=file_sha256(cross_section_path),
            mapped_processes=mapped,
        )
        snapshot = build_ground_excitation_snapshot(
            parsed,
            topology=topology.topology,
            metadata=metadata,
            mapped_processes=mapped,
            cross_section_sha256=file_sha256(cross_section_path).removeprefix("sha256:"),
            solver_input_sha256=file_sha256(solver_input_path).removeprefix("sha256:"),
            solver_output_sha256=table_hash,
            run_request_content_sha256=request.content_sha256,
            topology_file_sha256=topology.file_hash.removeprefix("sha256:"),
        )
        written = write_rate_coefficient_snapshot_yaml(snapshot, output_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"import failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"snapshot: {snapshot.snapshot_id}")
    typer.echo(f"field points: {len(snapshot.reduced_field_Td)}")
    typer.echo(f"processes: {len(snapshot.processes)}")
    typer.echo(f"written: {written}")


@data_app.command("inspect-lxcat-mapping")
def inspect_lxcat_mapping(
    cross_section_path: Path,
    atomic_snapshot_path: Path,
    mapping_tolerance_eV: float = typer.Option(0.01),
) -> None:
    """Print the exact LXCat-to-atomic mapping and interchange-table column header."""

    try:
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        dataset = parse_lxcat_cross_sections(cross_section_path.read_text(encoding="utf-8-sig"))
        mapped = map_ground_excitation_to_atomic_levels(
            dataset,
            atomic.snapshot,
            tolerance_eV=mapping_tolerance_eV,
        )
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"mapping failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("process_id,atomic_level_id,process_group,threshold_eV")
    for process in mapped:
        typer.echo(
            f"{process.process_id},{process.atomic_level_id},"
            f"{process.process_group},{process.threshold_eV}"
        )
    typer.echo("interchange header:")
    typer.echo(",".join(["reduced_field_Td", *(process.process_id for process in mapped)]))


@data_app.command("prepare-bolsig-request")
def prepare_bolsig_request(
    config_path: Path,
    metadata_path: Path,
    cross_section_path: Path,
    atomic_snapshot_path: Path,
    output_directory: Path,
) -> None:
    """Prepare a solver-neutral, explicitly unexecuted external BOLSIG+ handoff bundle."""

    try:
        loaded_config = load_bolsig_run_request_config(config_path)
        metadata = load_bolsig_run_metadata(metadata_path)
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        dataset = parse_lxcat_cross_sections(cross_section_path.read_text(encoding="utf-8-sig"))
        request = build_bolsig_run_request(
            config=loaded_config.config,
            config_file_sha256=loaded_config.file_hash,
            metadata=metadata,
            metadata_file_sha256=file_sha256(metadata_path),
            atomic=atomic,
            lxcat_dataset=dataset,
            lxcat_file_sha256=file_sha256(cross_section_path),
        )
        written = write_bolsig_run_request_bundle(request, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"BOLSIG+ request preparation failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"request: {request.request_id}")
    typer.echo(f"status: {request.status}")
    typer.echo(f"field points: {len(request.reduced_field_Td)}")
    typer.echo(f"process columns: {len(request.processes)}")
    typer.echo(f"bundle: {written}")


@data_app.command("validate-bolsig-request")
def validate_bolsig_request(directory: Path) -> None:
    """Verify an unexecuted BOLSIG+ handoff bundle and all derived files."""

    try:
        validated = validate_bolsig_run_request_bundle(directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid BOLSIG+ request bundle: {error}", err=True)
        raise typer.Exit(code=1) from error
    request = validated.request
    typer.echo(f"valid BOLSIG+ request: {request.request_id}")
    typer.echo(f"status: {request.status}")
    typer.echo(f"files: {validated.file_count}; process columns: {len(request.processes)}")
    typer.echo("rate coefficients present: false")

