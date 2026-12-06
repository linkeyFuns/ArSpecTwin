"""Read-only REST routes for the preserved EXP-AR-v1.0.0 experimental data boundary."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.experiment_interface import (
    ExperimentIntakeInspectRequest,
    ExperimentIntakeInspectResponse,
    ExperimentInterfaceStatusResponse,
    service,
)
from backend.m1_simulator import SimulatorInvalidRequestError, SimulatorUnavailableError

router = APIRouter(prefix="/api/experiment", tags=["experiment"])


@router.get("/status", response_model=ExperimentInterfaceStatusResponse)
def status() -> ExperimentInterfaceStatusResponse:
    return service.status()


@router.post("/inspect-intake", response_model=ExperimentIntakeInspectResponse)
def inspect_intake(request: ExperimentIntakeInspectRequest) -> ExperimentIntakeInspectResponse:
    try:
        return service.inspect_intake(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
