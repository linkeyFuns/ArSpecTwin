"""REST API for the React M2 mechanism-diagnostics page."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.m2_mechanism import service

router = APIRouter(prefix="/api/m2/mechanism", tags=["m2-mechanism"])


@router.get("/status", response_model=dict[str, object])
def status() -> dict[str, object]:
    return service.status()


@router.get("/metadata", response_model=dict[str, object])
def metadata() -> dict[str, object]:
    try:
        return service.metadata()
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/lines/{wavelength_nm}", response_model=dict[str, object])
def line(wavelength_nm: float) -> dict[str, object]:
    try:
        return service.line(wavelength_nm)
    except (RuntimeError, ValueError, KeyError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/download/{name}")
def download(name: str) -> FileResponse:
    try:
        path = service.artifact(name)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return FileResponse(path, filename=path.name)
