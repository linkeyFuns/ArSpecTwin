"""REST routes for the M2 reduced-CR (NIST + LXCat) + configurable-instrument simulator."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.m1_simulator import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.m2_eedf_rates import M2EEDFCRRequest, M2EEDFRateRequest
from backend.m2_simulator import (
    M2EEDFCRResponse,
    M2EEDFOpticalRequest,
    M2EEDFOpticalResponse,
    M2EEDFRateResponse,
    M2SimulationRunRequest,
    M2SimulationRunResponse,
    M2SimulationValidateResponse,
    M2SimulatorCatalogResponse,
    M2SimulatorStatusResponse,
    service,
)
from backend.workbench_operations import EEDF_POPULATIONS

router = APIRouter(prefix="/api/m2/simulator", tags=["m2-simulator"])


@router.get("/status", response_model=M2SimulatorStatusResponse)
def status() -> M2SimulatorStatusResponse:
    return service.status()


@router.get("/catalog", response_model=M2SimulatorCatalogResponse)
def catalog() -> M2SimulatorCatalogResponse:
    try:
        return service.catalog()
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/eedf-rates", response_model=M2EEDFRateResponse)
def eedf_rates(request: M2EEDFRateRequest) -> M2EEDFRateResponse:
    try:
        return service.diagnose_eedf(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/eedf-cr", response_model=M2EEDFCRResponse)
def eedf_cr(request: M2EEDFCRRequest) -> M2EEDFCRResponse:
    try:
        return EEDF_POPULATIONS(service, request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/eedf-spectrum", response_model=M2EEDFOpticalResponse)
def eedf_spectrum(request: M2EEDFOpticalRequest) -> M2EEDFOpticalResponse:
    try:
        return service.simulate_eedf_spectrum(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/run", response_model=M2SimulationRunResponse)
def run(request: M2SimulationRunRequest) -> M2SimulationRunResponse:
    try:
        return service.run(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/runs/{run_id}/validate", response_model=M2SimulationValidateResponse)
def validate(run_id: str) -> M2SimulationValidateResponse:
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
