"""REST routes for simulation-only M1 noisy recovery and Fisher identifiability."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.m1_recovery_sim import (
    M1RecoverySimRequest,
    M1RecoverySimResponse,
    service,
)
from backend.m1_simulator import (
    M1SimulatorStatusResponse,
    SimulatorInvalidRequestError,
    SimulatorUnavailableError,
)

router = APIRouter(prefix="/api/m1/recovery-sim", tags=["m1-recovery-sim"])


@router.get("/status", response_model=M1SimulatorStatusResponse)
def status() -> M1SimulatorStatusResponse:
    return service.status()


@router.post("/run", response_model=M1RecoverySimResponse)
def run(request: M1RecoverySimRequest) -> M1RecoverySimResponse:
    try:
        return service.run(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
