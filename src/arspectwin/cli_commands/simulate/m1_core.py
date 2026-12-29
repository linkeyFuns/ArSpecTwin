"""Core M1, window, detector-band, and portal CLI commands."""

from __future__ import annotations

from pathlib import Path

import typer
from pydantic import ValidationError

from arspectwin.cli_commands.apps import simulate_app
from arspectwin.cli_commands.common import (
    call_figure_python,
    call_repository_workflow,
    call_subprocess_run,
)


@simulate_app.command("export-instrument-window")
def export_instrument_window(source: Path, output: Path) -> None:
    """Export a repository detector-window result as a pixel CSV."""

    workflow = call_repository_workflow(
        "workflows.export_m2_instrument_window", "export_m2_instrument_window.py"
    )
    try:
        workflow.export(source, output)  # type: ignore[attr-defined]
    except (OSError, ValueError, ValidationError, RuntimeError) as error:
        typer.echo(f"Instrument-window export failed: {error}", err=True)
        raise typer.Exit(code=1) from error


@simulate_app.command("plot-instrument-window")
def plot_instrument_window(source: Path, output: Path) -> None:
    """Plot an existing repository detector window without recomputing it."""

    checkout = Path.cwd()
    if (
        not (checkout / "pyproject.toml").is_file()
        or not (checkout / "workflows/plot_m2_instrument_window.py").is_file()
    ):
        typer.echo("This command requires the project checkout; run from its root.", err=True)
        raise typer.Exit(code=1)
    try:
        completed = call_subprocess_run(
            [
                str(call_figure_python()),
                "-B",
                "-X",
                "utf8",
                "-m",
                "workflows.plot_m2_instrument_window",
                str(source),
                str(output),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as error:
        typer.echo(f"Figure environment unavailable: {error}", err=True)
        raise typer.Exit(code=1) from error
    if completed.returncode:
        typer.echo(f"Instrument-window plot failed: {completed.stderr.strip()}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Saved bilingual spectrum figures to {output}")

