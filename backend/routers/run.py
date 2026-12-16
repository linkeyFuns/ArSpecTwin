"""REST routes for unified workbench run indexing (V09.1-F).

Legacy D6 HTTP demo routes (/execute, /validate-artifact, /backup, /restore) have been
retired from the web API; portable archive CLI remains available via ``arspec run *``.
"""

from __future__ import annotations

from functools import partial

from fastapi import APIRouter

from backend.diagnostics_engine import service as diagnostics
from backend.virtual_lab import virtual_lab_service
from backend.virtual_sweep import sweep_archive_root, workbench_sweep_artifact
from backend.workbench_run_index import RunStoreView, WorkbenchRunIndex, index_workbench_runs

router = APIRouter(prefix="/api/run", tags=["run"])


@router.get("/workbench-index", response_model=WorkbenchRunIndex)
def workbench_index() -> WorkbenchRunIndex:
    """List recent archived runs across active workbench stores."""
    return index_workbench_runs((
        RunStoreView("observation", virtual_lab_service.archive_root, virtual_lab_service.artifact),
        RunStoreView("analysis", diagnostics.runs_root, diagnostics.artifact),
        RunStoreView(
            "sweep",
            sweep_archive_root(virtual_lab_service),
            partial(workbench_sweep_artifact, virtual_lab_service),
        ),
    ))
