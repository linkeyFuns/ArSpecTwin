"""REST API for the React M2 direct-temperature-node page."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.m2_nodes import service

router = APIRouter(prefix="/api/m2/nodes", tags=["m2-nodes"])


@router.get("/status", response_model=dict[str, object])
def status() -> dict[str, object]:
    return service.status()


@router.get("/metadata", response_model=dict[str, object])
def metadata() -> dict[str, object]:
    try:
        return service.metadata()
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/views/{temperature}/{policy}", response_model=dict[str, object])
def view(temperature: str, policy: str) -> dict[str, object]:
    try:
        return service.view(temperature, policy)
    except (RuntimeError, ValueError, KeyError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/download/{token}")
def download(token: str) -> FileResponse:
    try:
        path = service.artifact(token)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return FileResponse(path, filename=path.name)
