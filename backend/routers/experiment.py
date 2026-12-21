"""Read-only REST routes for the preserved EXP-AR-v1.0.0 experimental data boundary."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.errors import SimulatorInvalidRequestError, SimulatorUnavailableError
from backend.experiment_interface import (
    ExperimentIntakeInspectRequest,
    ExperimentIntakeInspectResponse,
    ExperimentInterfaceStatusResponse,
    service,
)
from backend.research_interface import (
    ResearchPreparationInspectRequest,
    ResearchPreparationInspectResponse,
    ResearchPreparationStatusResponse,
)
from backend.research_interface import (
    service as research_service,
)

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


@router.get("/research-preparation/status", response_model=ResearchPreparationStatusResponse)
def research_preparation_status() -> ResearchPreparationStatusResponse:
    """Read-only research preparation/workflow boundary status (interface E0 only)."""
    return research_service.preparation_status()


@router.post("/research-preparation/inspect", response_model=ResearchPreparationInspectResponse)
def inspect_research_preparation(
    request: ResearchPreparationInspectRequest,
) -> ResearchPreparationInspectResponse:
    """Validate a repo-relative synthetic/read-only preparation package without mutation."""
    try:
        return research_service.inspect_preparation(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
