"""REST API for the React M2 simulation-retrieval page."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.m2_retrieval import service

router = APIRouter(prefix="/api/m2/retrieval", tags=["m2-retrieval"])


@router.get("/status", response_model=dict[str, object])
def status() -> dict[str, object]:
    return service.status()


@router.get("/catalog", response_model=dict[str, object])
def catalog() -> dict[str, object]:
    try:
        return service.catalog()
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/jobs", response_model=dict[str, object])
def submit(source_id: str) -> dict[str, object]:
    try:
        return service.submit(source_id)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/jobs/{job_id}", response_model=dict[str, object])
def view(job_id: str) -> dict[str, object]:
    try:
        return service.view(job_id)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/jobs/{job_id}/artifacts/{name}")
def artifact(job_id: str, name: str) -> FileResponse:
    try:
        path = service.artifact(job_id, name)
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return FileResponse(path, filename=path.name)
