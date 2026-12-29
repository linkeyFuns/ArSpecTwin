"""REST routes for unified workbench run indexing and manifest inspection (V09.1-G).

Legacy D6 HTTP demo routes (/execute, /validate-artifact, /backup, /restore) have been
retired from the web API; portable archive CLI remains available via ``arspec run *``.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path

from fastapi import APIRouter, HTTPException

from arspectwin.common.filesystem import reject_linked_path
from backend.cr_research_archive import cr_research_archive_service
from backend.diagnostics_engine import service as diagnostics
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.run_store import UnifiedRunManifest, read_unified_run_manifest
from backend.runs import RUN_ID_PATTERN, RUNS_ROOT
from backend.virtual_lab import virtual_lab_service
from backend.virtual_sweep import sweep_archive_root, workbench_sweep_artifact
from backend.workbench_run_index import (
    RunKind,
    RunStoreView,
    WorkbenchRunIndex,
    index_workbench_runs,
)

router = APIRouter(prefix="/api/run", tags=["run"])


def _legacy_broadband_artifact(run_id: str, name: str) -> Path:
    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise SimulatorInvalidRequestError("运行 ID 必须为系统签发的 12 位十六进制")
    root = RUNS_ROOT / "broadband_ar_i"
    run_dir = root / run_id
    target = run_dir / name
    try:
        for candidate in (root.parent, root, run_dir, target):
            reject_linked_path(candidate)
        if not target.resolve().is_relative_to(root.resolve()):
            raise SimulatorInvalidRequestError("归档路径超出受管根目录")
    except ValueError as err:
        raise SimulatorInvalidRequestError(str(err)) from err
    if not target.is_file():
        raise SimulatorNotFoundError(f"未找到宽波段历史归档文件：{run_id}/{name}")
    return target


def _active_stores() -> tuple[RunStoreView, ...]:
    return (
        RunStoreView("observation", virtual_lab_service.archive_root, virtual_lab_service.artifact),
        RunStoreView("analysis", diagnostics.runs_root, diagnostics.artifact),
        RunStoreView(
            "sweep",
            sweep_archive_root(virtual_lab_service),
            partial(workbench_sweep_artifact, virtual_lab_service),
        ),
        RunStoreView(
            "cr_research",
            cr_research_archive_service.runs_root,
            cr_research_archive_service.artifact,
        ),
    )


def _store_for_kind(kind: RunKind) -> RunStoreView:
    if kind in ("source", "observation"):
        return RunStoreView(
            "observation", virtual_lab_service.archive_root, virtual_lab_service.artifact
        )
    if kind == "analysis":
        return RunStoreView("analysis", diagnostics.runs_root, diagnostics.artifact)
    if kind == "sweep":
        return RunStoreView(
            "sweep",
            sweep_archive_root(virtual_lab_service),
            partial(workbench_sweep_artifact, virtual_lab_service),
        )
    if kind == "cr_research":
        return RunStoreView(
            "cr_research",
            cr_research_archive_service.runs_root,
            cr_research_archive_service.artifact,
        )
    return RunStoreView("broadband", RUNS_ROOT / "broadband_ar_i", _legacy_broadband_artifact)


@router.get("/workbench-index", response_model=WorkbenchRunIndex)
def workbench_index() -> WorkbenchRunIndex:
    """List recent archived runs across active workbench stores."""
    return index_workbench_runs(_active_stores())


@router.get("/manifests/{kind}/{run_id}", response_model=UnifiedRunManifest)
def get_run_manifest(kind: RunKind, run_id: str) -> UnifiedRunManifest:
    """Inspect a verified UnifiedRunManifest (including lineage & provenance) for any run."""
    try:
        return read_unified_run_manifest(
            _store_for_kind(kind),
            run_id,
            requested_kind=kind,
        )
    except SimulatorInvalidRequestError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    except SimulatorNotFoundError as err:
        raise HTTPException(status_code=404, detail=str(err)) from err
    except SimulatorUnavailableError as err:
        raise HTTPException(status_code=409, detail=str(err)) from err
