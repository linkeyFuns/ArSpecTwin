"""Shared helpers for split ArSpecTwin CLI command modules."""

from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

import typer


def _run_error(error: Exception) -> None:
    typer.echo(str(error), err=True)
    raise typer.Exit(code=1) from error


def _repository_workflow(module: str, filename: str) -> object:
    """Load a repository-only workflow, with a clear installed-package boundary."""

    checkout = Path.cwd()
    if (
        (checkout / "pyproject.toml").is_file()
        and (checkout / "workflows" / filename).is_file()
        and str(checkout) not in sys.path
    ):
        sys.path.insert(0, str(checkout))
    try:
        cli_mod = sys.modules.get("arspectwin.cli")
        importer = getattr(cli_mod, "importlib", importlib) if cli_mod is not None else importlib
        return importer.import_module(module)
    except ModuleNotFoundError as error:
        if error.name not in {"workflows", module}:
            raise
        typer.echo("This command requires the project checkout; run from its root.", err=True)
        raise typer.Exit(code=1) from error


def call_repository_workflow(module: str, filename: str) -> object:
    """Invoke ``_repository_workflow`` via ``arspectwin.cli`` if present."""
    cli_mod = sys.modules.get("arspectwin.cli")
    fn = (
        getattr(cli_mod, "_repository_workflow", _repository_workflow)
        if cli_mod is not None
        else _repository_workflow
    )
    return fn(module, filename)


def call_figure_python() -> Path:
    """Invoke ``_figure_python`` via ``arspectwin.cli`` if present."""
    cli_mod = sys.modules.get("arspectwin.cli")
    fn = (
        getattr(cli_mod, "_figure_python", _figure_python)
        if cli_mod is not None
        else _figure_python
    )
    result = fn()
    assert isinstance(result, Path)
    return result


def call_subprocess_run(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[Any]:
    """Invoke ``subprocess.run`` via ``arspectwin.cli`` if present."""
    cli_mod = sys.modules.get("arspectwin.cli")
    sp = getattr(cli_mod, "subprocess", subprocess) if cli_mod is not None else subprocess
    return cast(subprocess.CompletedProcess[Any], sp.run(*args, **kwargs))


def _figure_python() -> Path:
    return Path.home() / ".workbuddy/binaries/python/envs/default/Scripts/python.exe"


def _emit_experiment_json(content: str, output: Path | None) -> None:
    if output is None:
        typer.echo(content)
        return
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content + "\n")

