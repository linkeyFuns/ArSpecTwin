"""Software-only run validation, backup, and restore CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import typer

from arspectwin.cli_commands.apps import run_app
from arspectwin.cli_commands.common import (
    _run_error,
)
from arspectwin.portable import backup_run, restore_run, validate_portable_receipt
from arspectwin.run import validate_run_artifact, validate_run_spec
from arspectwin.simulate.authoritative_entries import execute_synthetic_run


@run_app.command("validate")
def run_validate(spec: Path) -> None:
    """Validate a RunSpec and its hash-bound configuration without executing it."""

    result = validate_run_spec(spec)
    typer.echo(json.dumps(result, ensure_ascii=False, sort_keys=True))
    if result["status"] != "valid":
        raise typer.Exit(code=1)


@run_app.command("synthetic")
def run_synthetic(spec: Path) -> None:
    """Execute an explicitly synthetic run; no scientific validation is implied."""

    try:
        result = execute_synthetic_run(spec)
    except (OSError, ValueError, RuntimeError) as error:
        _run_error(error)
    typer.echo(json.dumps(result, ensure_ascii=False, sort_keys=True))


@run_app.command("validate-artifact")
def run_validate_artifact(directory: Path) -> None:
    """Rebuild and verify a completed synthetic run receipt and inventory."""

    try:
        result = validate_run_artifact(directory)
    except (OSError, ValueError, RuntimeError) as error:
        _run_error(error)
    typer.echo(json.dumps(result, ensure_ascii=False, sort_keys=True))


@run_app.command("backup")
def run_backup(directory: Path, archive: Path) -> None:
    """Create a hash-bound portable ZIP and sidecar receipt."""

    try:
        result = backup_run(directory, archive)
    except (OSError, ValueError, RuntimeError) as error:
        _run_error(error)
    typer.echo(json.dumps(result, ensure_ascii=False, sort_keys=True))


@run_app.command("restore")
def run_restore(archive: Path, output: Path) -> None:
    """Verify every ZIP entry before restoring into a new directory."""

    try:
        result = restore_run(archive, output)
    except (OSError, ValueError, RuntimeError) as error:
        _run_error(error)
    typer.echo(json.dumps(result, ensure_ascii=False, sort_keys=True))


@run_app.command("validate-portable")
def run_validate_portable(receipt: Path, archive: Path) -> None:
    """Verify a portable sidecar receipt against its archive."""

    try:
        result = validate_portable_receipt(receipt, archive)
    except (OSError, ValueError, RuntimeError) as error:
        _run_error(error)
    typer.echo(json.dumps(result, ensure_ascii=False, sort_keys=True))

