"""Typer CLI entry point for ArSpecTwin.

Commands are implemented in ``arspectwin.cli_commands``; this module remains a
regular file (rather than a package directory) to preserve historical archive
source-location checks that pin ``src/arspectwin/cli.py``.
"""

from __future__ import annotations

import importlib
import subprocess

from arspectwin.cli_commands import (
    audit,
    core,
    data,
    experiment,
    gate,
    instrument,
    model,
    review,
    run,
    simulate,
)
from arspectwin.cli_commands.apps import (
    app,
    audit_app,
    data_app,
    experiment_app,
    gate_app,
    instrument_app,
    model_app,
    review_app,
    run_app,
    simulate_app,
)
from arspectwin.cli_commands.common import (
    _figure_python,
    _repository_workflow,
)

# Reference imported command modules so registrations execute unambiguously.
_REGISTERED_MODULES = (
    core,
    data,
    instrument,
    model,
    simulate,
    experiment,
    gate,
    review,
    audit,
    run,
)

app.add_typer(data_app, name="data")
app.add_typer(instrument_app, name="instrument")
app.add_typer(model_app, name="model")
app.add_typer(simulate_app, name="simulate")
app.add_typer(experiment_app, name="experiment")
app.add_typer(gate_app, name="gate")
app.add_typer(review_app, name="review")
app.add_typer(audit_app, name="audit")
app.add_typer(run_app, name="run")

__all__ = [
    "_figure_python",
    "_repository_workflow",
    "app",
    "audit_app",
    "data_app",
    "experiment_app",
    "gate_app",
    "importlib",
    "instrument_app",
    "model_app",
    "review_app",
    "run_app",
    "simulate_app",
    "subprocess",
]

if __name__ == "__main__":
    app()
