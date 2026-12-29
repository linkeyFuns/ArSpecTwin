"""Workbench parameter sweep routes under /api/scene-lab."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from arspectwin.simulate.scientific_spec import ScientificModelSpec
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.routers.scene_lab_deps import get_virtual_lab_service
from backend.virtual_sweep import (
    WorkbenchSweepAxis,
    WorkbenchSweepReplay,
    WorkbenchSweepRequest,
    WorkbenchSweepResponse,
    workbench_sweep_artifact,
    workbench_sweep_axes,
)
from backend.workbench_operations import SWEEP, SWEEP_REPLAY

router = APIRouter()


@router.post("/virtual/sweep", response_model=WorkbenchSweepResponse)
def virtual_sweep(request: WorkbenchSweepRequest) -> WorkbenchSweepResponse:
    try:
        return SWEEP(get_virtual_lab_service(), request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except (SimulatorInvalidRequestError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/virtual/spec/sweep-axes", response_model=tuple[WorkbenchSweepAxis, ...])
def virtual_sweep_axes(request: ScientificModelSpec) -> tuple[WorkbenchSweepAxis, ...]:
    return workbench_sweep_axes(request)


@router.get("/virtual/sweeps/{run_id}/artifacts/{name}")
def virtual_sweep_artifact(run_id: str, name: str) -> FileResponse:
    try:
        path = workbench_sweep_artifact(get_virtual_lab_service(), run_id, name)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return FileResponse(path, filename=path.name)


@router.post("/virtual/sweeps/{run_id}/replay", response_model=WorkbenchSweepReplay)
def virtual_sweep_replay(run_id: str) -> WorkbenchSweepReplay:
    try:
        return SWEEP_REPLAY(get_virtual_lab_service(), run_id)
    except (SimulatorInvalidRequestError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
