"""REST API for the React M1 frozen-prediction page."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.m1_prediction import service

router = APIRouter(prefix="/api/m1/prediction", tags=["m1-prediction"])


@router.get("/status", response_model=dict[str, object])
def status() -> dict[str, object]:
    return service.status()


@router.get("/catalog", response_model=dict[str, object])
def catalog() -> dict[str, object]:
    try:
        return service.catalog()
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/views/{index}/{model_id}", response_model=dict[str, object])
def view(index: int, model_id: str) -> dict[str, object]:
    try:
        return service.view(index, model_id)
    except (RuntimeError, ValueError, KeyError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/spectra/{index}", response_model=dict[str, object])
def spectrum(index: int) -> dict[str, object]:
    try:
        return service.spectrum(index)
    except (RuntimeError, ValueError, KeyError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
