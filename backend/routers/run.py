"""REST routes for the D6 synthetic-run and portable-artifact machinery."""

from __future__ import annotations

from functools import partial

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend import runs
from backend.broadband_ar_i import service as broadband
from backend.diagnostics_engine import service as diagnostics
from backend.schemas import (
    RunArtifactResult,
    RunBackupResult,
    RunRestoreResult,
    RunResultResponse,
    SyntheticRunRequest,
)
from backend.virtual_lab import virtual_lab_service
from backend.virtual_sweep import sweep_archive_root, workbench_sweep_artifact
from backend.workbench_run_index import RunStoreView, WorkbenchRunIndex, index_workbench_runs

router = APIRouter(prefix="/api/run", tags=["run"])


class _RunId(BaseModel):
    """A run id is always the 12-character hexadecimal token issued by ``execute``.

    The pattern stops absolute paths and ``..`` from reaching the filesystem at the HTTP
    boundary; ``backend.runs._run_dir`` repeats the check plus a containment assertion.
    """

    run_id: str = Field(pattern=r"^[0-9a-f]{12}$")


@router.get("/workbench-index", response_model=WorkbenchRunIndex)
def workbench_index() -> WorkbenchRunIndex:
    """Find recent archived workbench runs through their original stores."""
    return index_workbench_runs((
        RunStoreView("observation", virtual_lab_service.archive_root, virtual_lab_service.artifact),
        RunStoreView("analysis", diagnostics.runs_root, diagnostics.artifact),
        RunStoreView("broadband", broadband.runs_root, broadband.artifact),
        RunStoreView("sweep", sweep_archive_root(virtual_lab_service),
                     partial(workbench_sweep_artifact, virtual_lab_service)),
    ))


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
