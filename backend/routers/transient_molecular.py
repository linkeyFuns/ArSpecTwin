"""FastAPI routes for the V07-D06 Transient CR, N2 SPS Molecular & Ar/N2 Workbench."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.m1_simulator import SimulatorInvalidRequestError, SimulatorUnavailableError
from backend.transient_molecular_workbench import (
    ArN2MixedRequest,
    ArN2MixedResponse,
    N2SPSRequest,
    N2SPSResponse,
    TransientHiPIMSRequest,
    TransientHiPIMSResponse,
    WorkbenchV07StatusResponse,
    service,
)

router = APIRouter(prefix="/api/workbench-v07", tags=["workbench-v07"])


@router.get("/status", response_model=WorkbenchV07StatusResponse)
def status() -> WorkbenchV07StatusResponse:
    return service.status()


@router.post("/n2-sps", response_model=N2SPSResponse)
def n2_sps(request: N2SPSRequest) -> N2SPSResponse:
    try:
        return service.run_n2_sps(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/ar-n2-mixed", response_model=ArN2MixedResponse)
def ar_n2_mixed(request: ArN2MixedRequest) -> ArN2MixedResponse:
    try:
        return service.run_ar_n2_mixed(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/transient-hipims", response_model=TransientHiPIMSResponse)
def transient_hipims(request: TransientHiPIMSRequest) -> TransientHiPIMSResponse:
    try:
        return service.run_transient_hipims(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
