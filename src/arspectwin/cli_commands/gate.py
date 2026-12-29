"""Research-stage readiness gate CLI commands."""

from __future__ import annotations

from pathlib import Path

import typer
from pydantic import ValidationError

from arspectwin.cli_commands.apps import gate_app
from arspectwin.gates import (
    audit_m2_g2_readiness,
    load_m2_g2_readiness_config,
    write_m2_g2_readiness_report,
)


@gate_app.command("audit-m2-g2")
def audit_m2_g2_gate(
    config_path: Path,
    project_root: Path,
    report_path: Path,
) -> None:
    """Audit every M2/G2 prerequisite and write a non-overwriting readiness report."""

    try:
        loaded = load_m2_g2_readiness_config(config_path)
        report = audit_m2_g2_readiness(loaded, project_root=project_root)
        written = write_m2_g2_readiness_report(report, report_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"G2 readiness audit failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"gate: {report.gate_id}")
    typer.echo(f"status: {report.status}")
    typer.echo(
        f"requirements: {report.requirement_count}; satisfied: {report.satisfied_count}; "
        f"blocked: {report.blocked_count}; failed: {report.failed_count}"
    )
    typer.echo(f"scientific decision: {report.scientific_gate_decision}")
    for record in report.requirements:
        if record.status != "satisfied":
            typer.echo(
                f"{record.status}: {record.requirement_id} [{record.reason_code}]",
                err=record.status == "failed",
            )
    typer.echo(f"report: {written}")
    if report.status == "failed":
        raise typer.Exit(code=1)
    if report.status == "blocked":
        raise typer.Exit(code=2)

