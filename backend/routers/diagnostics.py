"""FastAPI routes for the V0.6-A scientific diagnostics engine."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.diagnostics_engine import (
    DiagnosticsStatusResponse,
    LineIdentificationRequest,
    LineIdentificationResponse,
    SyntheticDiagnosticStudyRequest,
    SyntheticDiagnosticStudyResponse,
    service,
)
from backend.m1_simulator import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.workbench_operations import IDENTIFY_LINES, SYNTHETIC_STUDY

router = APIRouter(prefix="/api/diagnostics", tags=["diagnostics"])


@router.get("/status", response_model=DiagnosticsStatusResponse)
def status() -> DiagnosticsStatusResponse:
    return service.status()


@router.post("/identify-lines", response_model=LineIdentificationResponse)
def identify_lines(request: LineIdentificationRequest) -> LineIdentificationResponse:
    try:
        return IDENTIFY_LINES(service, request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/synthetic-study", response_model=SyntheticDiagnosticStudyResponse)
def synthetic_study(
    request: SyntheticDiagnosticStudyRequest,
) -> SyntheticDiagnosticStudyResponse:
    try:
        return SYNTHETIC_STUDY(service, request)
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
