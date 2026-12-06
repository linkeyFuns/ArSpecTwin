"""REST API for the React M1 exposure-browser page."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.m1_exposure import service

router = APIRouter(prefix="/api/m1/exposure", tags=["m1-exposure"])


@router.get("/status", response_model=dict[str, object])
def status() -> dict[str, object]:
    return service.status()


@router.get("/catalog", response_model=dict[str, object])
def catalog() -> dict[str, object]:
    try:
        return service.catalog()
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/views/{key}", response_model=dict[str, object])
def view(key: str) -> dict[str, object]:
    try:
        return service.view(key)
    except (RuntimeError, ValueError, KeyError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/downloads/{key}/{name}")
def download(key: str, name: str) -> FileResponse:
    try:
        path = service.artifact(key, name)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return FileResponse(path, filename=path.name)
