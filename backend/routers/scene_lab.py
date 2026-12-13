"""Routes for the synthetic scene lab and its read-only run artifacts."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.m1_simulator import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.scene_lab import SceneLabRequest, SceneLabResult, SceneLabStatus, service

router = APIRouter(prefix="/api/scene-lab", tags=["scene-lab"])


@router.get("/status", response_model=SceneLabStatus)
def status() -> SceneLabStatus:
    return service.status()


@router.post("/run", response_model=SceneLabResult)
def run(request: SceneLabRequest) -> SceneLabResult:
    try:
        return service.run(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/runs/{run_id}/artifacts/{name}")
def artifact(run_id: str, name: str) -> FileResponse:
    try:
        path = service.artifact(run_id, name)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return FileResponse(path, filename=path.name)
