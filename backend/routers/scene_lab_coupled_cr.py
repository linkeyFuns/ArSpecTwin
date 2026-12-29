"""Synthetic coupled CR workbench routes under /api/scene-lab."""

from fastapi import APIRouter, HTTPException

from backend.coupled_cr_workbench import (
    CoupledCRJointRequest,
    CoupledCRJointResponse,
    CoupledCRReplayResponse,
    CoupledCRRunDetailResponse,
    CoupledCRRunListResponse,
    CoupledCRScanRequest,
    CoupledCRScanResponse,
    CoupledCRSensitivityRequest,
    CoupledCRSensitivityResponse,
    CoupledCRSimulateRequest,
    CoupledCRSimulateResponse,
    CoupledCRStatusResponse,
)
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.routers.scene_lab_deps import get_coupled_cr_service
from backend.workbench_operations import (
    COUPLED_CR_JOINT,
    COUPLED_CR_REPLAY,
    COUPLED_CR_SCAN,
    COUPLED_CR_SENSITIVITY,
    COUPLED_CR_SIMULATE,
)

router = APIRouter()


@router.get("/virtual/coupled-cr/status", response_model=CoupledCRStatusResponse)
def coupled_cr_status() -> CoupledCRStatusResponse:
    return get_coupled_cr_service().status()


@router.post("/virtual/coupled-cr/simulate", response_model=CoupledCRSimulateResponse)
def coupled_cr_simulate(request: CoupledCRSimulateRequest) -> CoupledCRSimulateResponse:
    try:
        return COUPLED_CR_SIMULATE(get_coupled_cr_service(), request)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/virtual/coupled-cr/scan", response_model=CoupledCRScanResponse)
def coupled_cr_scan(request: CoupledCRScanRequest) -> CoupledCRScanResponse:
    try:
        return COUPLED_CR_SCAN(get_coupled_cr_service(), request)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/virtual/coupled-cr/sensitivity", response_model=CoupledCRSensitivityResponse)
def coupled_cr_sensitivity(
    request: CoupledCRSensitivityRequest,
) -> CoupledCRSensitivityResponse:
    try:
        return COUPLED_CR_SENSITIVITY(get_coupled_cr_service(), request)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/virtual/coupled-cr/joint", response_model=CoupledCRJointResponse)
def coupled_cr_joint(request: CoupledCRJointRequest) -> CoupledCRJointResponse:
    try:
        return COUPLED_CR_JOINT(get_coupled_cr_service(), request)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/virtual/coupled-cr/runs", response_model=CoupledCRRunListResponse)
def coupled_cr_runs() -> CoupledCRRunListResponse:
    return get_coupled_cr_service().list_runs()


@router.get("/virtual/coupled-cr/runs/{run_id}", response_model=CoupledCRRunDetailResponse)
def coupled_cr_run_detail(run_id: str) -> CoupledCRRunDetailResponse:
    try:
        return get_coupled_cr_service().get_run(run_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post(
    "/virtual/coupled-cr/runs/{run_id}/replay", response_model=CoupledCRReplayResponse,
)
def coupled_cr_run_replay(run_id: str) -> CoupledCRReplayResponse:
    try:
        return COUPLED_CR_REPLAY(get_coupled_cr_service(), run_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
