"""Root Typer app and sub-app registry for ArSpecTwin CLI."""

from __future__ import annotations

import typer

app = typer.Typer(help='Traceable low-temperature argon OES research workflows.')
data_app = typer.Typer(help='Validate and inspect versioned data snapshots.')
instrument_app = typer.Typer(help='Validate and inspect spectrometer models.')
model_app = typer.Typer(help='Validate and inspect physical model configurations.')
simulate_app = typer.Typer(help='Validate and run reproducible synthetic-data workflows.')
experiment_app = typer.Typer(help='Inspect real OES and calibration files without modifying them.')
gate_app = typer.Typer(help='Audit research-stage prerequisites without promoting claims.')
review_app = typer.Typer(help='Inspect machine review packets and validate human decisions.')
audit_app = typer.Typer(help='Read-only integrity audits for versioned replay sidecars.')
run_app = typer.Typer(help='Validate, execute and port explicit software-only runs.')
