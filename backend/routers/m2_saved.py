"""REST API for the remaining saved M2 report pages."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.m2_saved import SERVICES, SavedM2Service

router = APIRouter(prefix="/api/m2/saved", tags=["m2-saved"])


def _service(kind: str) -> SavedM2Service:
    service = SERVICES.get(kind)
    if service is None:
        raise HTTPException(status_code=404, detail=f"unknown saved M2 report: {kind}")
    return service


@router.get("/{kind}/status", response_model=dict[str, object])
def status(kind: str) -> dict[str, object]:
    return _service(kind).status()


@router.get("/{kind}/metadata", response_model=dict[str, object])
def metadata(kind: str) -> dict[str, object]:
    try:
        return _service(kind).metadata()
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/{kind}/views/{policy}", response_model=dict[str, object])
def view(kind: str, policy: str) -> dict[str, object]:
    try:
        return _service(kind).view(policy)
    except (RuntimeError, ValueError, KeyError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/{kind}/download/{token}")
def download(kind: str, token: str) -> FileResponse:
    try:
        path = _service(kind).artifact(token)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return FileResponse(path, filename=path.name)
