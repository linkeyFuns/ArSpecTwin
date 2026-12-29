"""M2 reduced collisional-radiative simulation CLI commands."""

from __future__ import annotations

import math
from pathlib import Path

import typer
from pydantic import ValidationError

from arspectwin.cli_commands.apps import simulate_app
from arspectwin.simulate import (
    build_m2_forward_ablation_overview,
    build_m2_forward_pair_preview,
    build_m2_pixel_sensitivity_atlas,
    run_m2_forward_stress_from_files,
    run_m2_rate_group_ranking_from_files,
    run_m2_rate_sensitivity_from_files,
    validate_m2_forward_stress_artifact,
    write_m2_forward_ablation_overview,
    write_m2_forward_pair_preview,
    write_m2_forward_stress_audit,
    write_m2_pixel_sensitivity_atlas,
    write_m2_rate_group_ranking,
    write_m2_rate_sensitivity_audit,
)


@simulate_app.command("audit-m2-forward")
def audit_m2_forward_from_files(
    replay_config_path: Path,
    grid_config_path: Path,
    atomic_snapshot_path: Path,
    topology_path: Path,
    rate_snapshot_path: Path,
    instrument_config_path: Path,
    output_path: Path,
) -> None:
    """Replay a file-bound, test-only M2 population-to-pixel stress audit."""

    try:
        audit = run_m2_forward_stress_from_files(
            replay_config_path,
            grid_config_path,
            atomic_snapshot_path,
            topology_path,
            rate_snapshot_path,
            instrument_config_path,
        )
        written = write_m2_forward_stress_audit(audit, output_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M2 forward replay blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("synthetic software test only; not a physical M2 prediction")
    typer.echo(f"M2 forward stress: {audit.status}; attempts: {len(audit.records)}")
    typer.echo(f"report: {written}")
    if audit.status != "passed":
        raise typer.Exit(code=1)


@simulate_app.command("validate-m2-forward")
def validate_m2_forward_report(report_path: Path) -> None:
    """Validate stored M2 forward counts and statuses without rerunning the model."""

    try:
        validated = validate_m2_forward_stress_artifact(report_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M2 forward artifact: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid M2 forward artifact: {validated.audit_id}")
    typer.echo(f"status: {validated.status}; attempts: {validated.record_count}")
    typer.echo(f"pixels: {validated.pixel_count}; counts: {validated.status_counts}")
    typer.echo(f"content hash: {validated.content_sha256}")


@simulate_app.command("preview-m2-forward")
def preview_m2_forward_pair(
    report_path: Path,
    output_directory: Path,
    baseline_variant_id: str = "baseline",
    ablated_variant_id: str = "no_stepwise_4s_to_4p",
) -> None:
    """Plot one validated, paired M2 synthetic pixel spectrum without rerunning physics."""

    try:
        preview = build_m2_forward_pair_preview(
            report_path,
            baseline_variant_id=baseline_variant_id,
            ablated_variant_id=ablated_variant_id,
        )
        written = write_m2_forward_pair_preview(preview, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M2 forward preview blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("synthetic software test only; not a physical M2 prediction")
    typer.echo(
        f"selected attempts: {preview.baseline.attempt_index}, {preview.ablated.attempt_index}"
    )
    typer.echo(
        f"eligible pairs: {preview.eligible_pair_count}; skipped: {preview.skipped_pair_count}"
    )
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"pixels: {written.csv_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("overview-m2-forward")
def overview_m2_forward_ablation(
    report_path: Path,
    output_directory: Path,
    baseline_variant_id: str = "baseline",
    ablated_variant_id: str = "no_stepwise_4s_to_4p",
) -> None:
    """Summarize every matched condition in a validated synthetic M2 report."""

    try:
        overview = build_m2_forward_ablation_overview(
            report_path,
            baseline_variant_id=baseline_variant_id,
            ablated_variant_id=ablated_variant_id,
        )
        written = write_m2_forward_ablation_overview(overview, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M2 forward overview blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("synthetic software test only; not a physical M2 prediction")
    typer.echo(f"{len(overview.rows)} conditions from {overview.source_attempt_count} attempts")
    typer.echo(f"comparison statuses: {overview.comparison_status_counts}")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"table: {written.csv_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("sensitivity-m2-rate")
def sensitivity_m2_rate(
    replay_config_path: Path,
    grid_config_path: Path,
    atomic_snapshot_path: Path,
    topology_path: Path,
    rate_snapshot_path: Path,
    instrument_config_path: Path,
    process_group: str,
    output_directory: Path,
    low_factor: float = 0.9,
    high_factor: float = 1.1,
) -> None:
    """Rerun a synthetic M2 grid at three hypothetical rate scales."""

    try:
        audit = run_m2_rate_sensitivity_from_files(
            replay_config_path,
            grid_config_path,
            atomic_snapshot_path,
            topology_path,
            rate_snapshot_path,
            instrument_config_path,
            process_group=process_group,
            low_factor=low_factor,
            high_factor=high_factor,
        )
        written = write_m2_rate_sensitivity_audit(audit, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M2 rate sensitivity blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("synthetic software test only; rate factors are not physical uncertainty bounds")
    typer.echo(f"{len(audit.rows)} condition-variant rows; {len(audit.scenarios)} scale scenarios")
    typer.echo(f"comparison statuses: {audit.comparison_status_counts}")
    typer.echo(f"table: {written.csv_path}")
    typer.echo(f"report: {written.report_path}")


@simulate_app.command("rank-m2-rate-groups")
def rank_m2_rate_groups(
    replay_config_path: Path,
    grid_config_path: Path,
    atomic_snapshot_path: Path,
    topology_path: Path,
    rate_snapshot_path: Path,
    instrument_config_path: Path,
    output_directory: Path,
    baseline_variant_id: str = "baseline",
    low_factor: float = 0.9,
    high_factor: float = 1.1,
) -> None:
    """Compare every synthetic electron-impact rate group on the same grid."""

    try:
        ranking = run_m2_rate_group_ranking_from_files(
            replay_config_path,
            grid_config_path,
            atomic_snapshot_path,
            topology_path,
            rate_snapshot_path,
            instrument_config_path,
            baseline_variant_id=baseline_variant_id,
            low_factor=low_factor,
            high_factor=high_factor,
        )
        written = write_m2_rate_group_ranking(ranking, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M2 rate-group ranking blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("synthetic software test only; rankings are not physical Ar priorities")
    typer.echo(f"{len(ranking.groups)} groups; {len(ranking.rows)} summary rows")
    typer.echo(f"ranked: {sum(row.ranking_status == 'ranked' for row in ranking.rows)}")
    typer.echo(f"table: {written.csv_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("map-m2-pixel-sensitivity")
def map_m2_pixel_sensitivity(
    replay_config_path: Path,
    grid_config_path: Path,
    atomic_snapshot_path: Path,
    topology_path: Path,
    rate_snapshot_path: Path,
    instrument_config_path: Path,
    output_directory: Path,
    baseline_variant_id: str = "baseline",
    low_factor: float = 0.9,
    high_factor: float = 1.1,
    relative_support_floor: float = 1e-6,
) -> None:
    """Map synthetic rate-group sensitivity onto detector pixels."""

    try:
        if not math.isfinite(relative_support_floor) or not 0 < relative_support_floor < 1:
            raise ValueError("relative support floor must satisfy 0 < floor < 1")
        ranking = run_m2_rate_group_ranking_from_files(
            replay_config_path,
            grid_config_path,
            atomic_snapshot_path,
            topology_path,
            rate_snapshot_path,
            instrument_config_path,
            baseline_variant_id=baseline_variant_id,
            low_factor=low_factor,
            high_factor=high_factor,
        )
        atlas = build_m2_pixel_sensitivity_atlas(
            ranking, relative_support_floor=relative_support_floor
        )
        written = write_m2_pixel_sensitivity_atlas(atlas, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M2 pixel sensitivity blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("synthetic software test only; pixel map is not a real Ar OES diagnostic")
    typer.echo(f"{len(atlas.process_groups)} groups; {atlas.pixel_count} detector pixels")
    typer.echo(f"pixel comparison statuses: {atlas.row_status_counts}")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"rows: {written.rows_csv_path}")
    typer.echo(f"summary: {written.summary_csv_path}")
    typer.echo(f"manifest: {written.manifest_path}")

