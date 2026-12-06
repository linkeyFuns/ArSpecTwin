"""REST API for the React M1 Demo Hub page."""

from __future__ import annotations

import mimetypes

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from backend.m1_demo_hub import service

router = APIRouter(prefix="/api/m1/demo", tags=["m1-demo"])


@router.get("/status", response_model=dict[str, object])
def status() -> dict[str, object]:
    return service.status()


@router.get("/overview", response_model=dict[str, object])
def overview() -> dict[str, object]:
    try:
        return service.overview()
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/simulation/{key}", response_model=dict[str, object])
def simulation(key: str) -> dict[str, object]:
    try:
        return service.simulation(key)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/recovery/catalog", response_model=dict[str, object])
def recovery_catalog() -> dict[str, object]:
    try:
        return service.recovery_catalog()
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/recovery/observations/{key}", response_model=dict[str, object])
def recovery_view(key: str) -> dict[str, object]:
    try:
        return service.recovery_view(key)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/recovery/download/{name}")
def recovery_download(name: str) -> Response:
    try:
        body = service.recovery_artifact(name)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    media_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
