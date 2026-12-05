"""REST routes for the D6 synthetic-run and portable-artifact machinery."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend import runs
from backend.schemas import (
    RunArtifactResult,
    RunBackupResult,
    RunRestoreResult,
    RunResultResponse,
    SyntheticRunRequest,
)

router = APIRouter(prefix="/api/run", tags=["run"])


class _RunId(BaseModel):
    """A run id is always the 12-character hexadecimal token issued by ``execute``.

    The pattern stops absolute paths and ``..`` from reaching the filesystem at the HTTP
    boundary; ``backend.runs._run_dir`` repeats the check plus a containment assertion.
    """

    run_id: str = Field(pattern=r"^[0-9a-f]{12}$")


@router.post("/execute", response_model=RunResultResponse)
def execute(request: SyntheticRunRequest) -> RunResultResponse:
    """Run one synthetic pipeline and return its arrays plus identity summary."""

    return runs.execute(request)


@router.post("/validate-artifact", response_model=RunArtifactResult)
def validate_artifact(body: _RunId) -> RunArtifactResult:
    """Revalidate a completed run's identity and inventory."""

    return runs.validate_artifact(body.run_id)


@router.post("/backup", response_model=RunBackupResult)
def backup(body: _RunId) -> RunBackupResult:
    """Create a portable ZIP backup plus sidecar receipt."""

    return runs.backup(body.run_id)


@router.post("/restore", response_model=RunRestoreResult)
def restore(body: _RunId) -> RunRestoreResult:
    """Restore a completed run from its portable archive."""

    return runs.restore(body.run_id)
