"""Read-only replay and context integrity audit CLI commands."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from arspectwin.cli_commands.apps import audit_app
from arspectwin.learn.context_identity_v2 import load_context_identity_sidecar
from arspectwin.learn.protocol_replay_v2 import inspect_protocol_replay_sidecar


@audit_app.command("protocol-replay")
def audit_protocol_replay(
    sidecar_path: Path,
    project_root: Annotated[
        Path, typer.Option(help="Root used to resolve sidecar file references.")
    ],
) -> None:
    """Print a read-only JSON audit of a protocol replay sidecar and its file bindings."""

    try:
        report = inspect_protocol_replay_sidecar(sidecar_path, project_root=project_root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"protocol replay audit failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(report.model_dump_json(indent=2, by_alias=True))


@audit_app.command("context-identity")
def audit_context_identity(
    sidecar_path: Path,
    project_root: Annotated[
        Path, typer.Option(help="Root used to resolve sidecar source references.")
    ],
) -> None:
    """Print a read-only audit of context identity and explicitly supplied sources."""

    try:
        sidecar = load_context_identity_sidecar(sidecar_path, project_root=project_root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"context identity audit failed: {error}", err=True)
        raise typer.Exit(code=1) from error

    checked = [role.role for role in sidecar.identity.roles if role.source_ref is not None]
    not_provided = [role.role for role in sidecar.identity.roles if role.source_ref is None]
    typer.echo(
        json.dumps(
            {
                "schema": "arspectwin.context-identity-audit/1.0.0",
                "status": "audit_completed",
                "legacy_context_id": sidecar.legacy_context_id,
                "legacy_relation": sidecar.legacy_relation,
                "context_v2_id": sidecar.identity.id,
                "sources_checked": checked,
                "sources_not_provided": not_provided,
            },
            ensure_ascii=False,
            indent=2,
        )
    )

