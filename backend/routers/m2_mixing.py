"""REST API for the React M2 mixing-perturbation page."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.m2_mixing import service

router = APIRouter(prefix="/api/m2/mixing", tags=["m2-mixing"])


@router.get("/status", response_model=dict[str, object])
def status() -> dict[str, object]:
    return service.status()


@router.get("/metadata", response_model=dict[str, object])
def metadata() -> dict[str, object]:
    try:
        return service.metadata()
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/views/{policy}", response_model=dict[str, object])
def view(policy: str) -> dict[str, object]:
    try:
        return service.view(policy)
    except (RuntimeError, ValueError, KeyError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/download/{token}")
def download(token: str) -> FileResponse:
    try:
        path = service.artifact(token)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return FileResponse(path, filename=path.name)
