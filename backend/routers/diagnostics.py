"""FastAPI routes for the V0.6-A scientific diagnostics engine."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from arspectwin.infer.molecular_recovery import N2TrotRecoveryRequest, N2TrotRecoveryResult
from arspectwin.simulate.synthetic_line_fit import LineFitRequest, LineFitResponse
from backend.diagnostics_engine import (
    DiagnosticsStatusResponse,
    LineIdentificationRequest,
    LineIdentificationResponse,
    SpeciesRecoveryRequest,
    SpeciesRecoveryResponse,
    SyntheticDiagnosticStudyRequest,
    SyntheticDiagnosticStudyResponse,
    service,
)
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.workbench_operations import (
    FIT_LINE,
    IDENTIFY_LINES,
    MOLECULAR_STUDY,
    SPECIES_RECOVERY,
    SYNTHETIC_STUDY,
)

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


@router.post("/molecular-study", response_model=N2TrotRecoveryResult)
def molecular_study(request: N2TrotRecoveryRequest) -> N2TrotRecoveryResult:
    """Synthetic N2 SPS cross-model T_rot recovery diagnostic (migrated from legacy V0.7)."""
    try:
        return MOLECULAR_STUDY(service, request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/species-recovery", response_model=SpeciesRecoveryResponse)
def species_recovery(request: SpeciesRecoveryRequest) -> SpeciesRecoveryResponse:
    """Synthetic closed-loop recovery of a generic species Boltzmann component."""
    try:
        return SPECIES_RECOVERY(service, request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/fit-line", response_model=LineFitResponse)
def diagnostics_fit_line(request: LineFitRequest) -> LineFitResponse:
    """Single-line Voigt/Gaussian synthetic profile fit under the unified diagnostics prefix."""
    try:
        return FIT_LINE(request)
    except ValueError as error:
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
