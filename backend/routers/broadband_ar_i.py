"""REST routes for the Layer-1 broadband Ar I (200-1100 nm) full-spectrum simulator."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.broadband_ar_i import (
    BroadbandArICatalogResponse,
    BroadbandArIRunRequest,
    BroadbandArIRunResponse,
    BroadbandArIStatusResponse,
    BroadbandArIValidateResponse,
    service,
)
from backend.m1_simulator import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)

router = APIRouter(prefix="/api/broadband/ar-i", tags=["broadband-ar-i"])


@router.get("/status", response_model=BroadbandArIStatusResponse)
def status() -> BroadbandArIStatusResponse:
    return service.status()


@router.get("/catalog", response_model=BroadbandArICatalogResponse)
def catalog() -> BroadbandArICatalogResponse:
    try:
        return service.catalog()
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/run", response_model=BroadbandArIRunResponse)
def run(request: BroadbandArIRunRequest) -> BroadbandArIRunResponse:
    try:
        return service.run(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/runs/{run_id}/validate", response_model=BroadbandArIValidateResponse)
def validate(run_id: str) -> BroadbandArIValidateResponse:
    try:
        return service.validate(run_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/runs/{run_id}/artifacts/{name}")
def artifact(run_id: str, name: str) -> FileResponse:
    try:
        path = service.artifact(run_id, name)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return FileResponse(path, filename=path.name)
