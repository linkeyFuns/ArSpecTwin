"""REST API for the React M1 recovery-results page."""

from __future__ import annotations

import mimetypes

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from backend.m1_recovery import service

router = APIRouter(prefix="/api/m1/recovery", tags=["m1-recovery"])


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


@router.get("/download/{name}")
def download(name: str) -> Response:
    try:
        body = service.artifact(name)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    media_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
