"""REST routes for the M1 public-DB + configurable-instrument forward simulator."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.m1_simulator import (
    M1SimulationRunRequest,
    M1SimulationRunResponse,
    M1SimulationValidateResponse,
    M1SimulatorCatalogResponse,
    M1SimulatorStatusResponse,
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
    service,
)

router = APIRouter(prefix="/api/m1/simulator", tags=["m1-simulator"])


@router.get("/status", response_model=M1SimulatorStatusResponse)
def status() -> M1SimulatorStatusResponse:
    return service.status()


@router.get("/catalog", response_model=M1SimulatorCatalogResponse)
def catalog() -> M1SimulatorCatalogResponse:
    try:
        return service.catalog()
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/run", response_model=M1SimulationRunResponse)
def run(request: M1SimulationRunRequest) -> M1SimulationRunResponse:
    try:
        return service.run(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/runs/{run_id}/validate", response_model=M1SimulationValidateResponse)
def validate(run_id: str) -> M1SimulationValidateResponse:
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
