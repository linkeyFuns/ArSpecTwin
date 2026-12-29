"""Human review packet and decision CLI commands."""

from __future__ import annotations

from pathlib import Path

import typer
from pydantic import ValidationError

from arspectwin.cli_commands.apps import review_app
from arspectwin.review import (
    load_physical_input_review_decision,
    load_physical_input_review_packet,
    validate_physical_input_review_decision,
)


@review_app.command("validate-physical-input-decision")
def validate_physical_input_decision(packet_path: Path, decision_path: Path) -> None:
    """Validate a separately authored human decision against an immutable review packet."""

    try:
        packet = load_physical_input_review_packet(packet_path)
        decision = load_physical_input_review_decision(decision_path)
        validate_physical_input_review_decision(packet, decision)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"physical-input decision invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid physical-input decision: {decision.decision_id}")
    typer.echo(f"packet: {packet.packet_id} sha256:{packet.content_sha256}")
    typer.echo(f"overall decision: {decision.overall_decision}")
    typer.echo(f"reviewer: {decision.reviewer}; reviewed at: {decision.reviewed_at.isoformat()}")

