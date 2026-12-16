"""Read-only versioned routes for historical research archives (V09.1-E / Decision D-02)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.history_reader import (
    ArchiveCategory,
    HistoricalArchiveCatalogResponse,
    HistoricalArchiveDetailResponse,
    history_reader_service,
)

router = APIRouter(prefix="/api/history", tags=["history"])


@router.get("/archives", response_model=HistoricalArchiveCatalogResponse)
def list_historical_archives(
    category: ArchiveCategory | None = None,
) -> HistoricalArchiveCatalogResponse:
    """List local read-only historical research archives under ``reports/``."""
    return history_reader_service.list_archives(category=category)


@router.get("/archives/{archive_id}", response_model=HistoricalArchiveDetailResponse)
def inspect_historical_archive(archive_id: str) -> HistoricalArchiveDetailResponse:
    """Inspect versioned metadata, manifest preview, and files for one historical archive."""
    try:
        return history_reader_service.inspect_archive(archive_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/archives/{archive_id}/files/{filename:path}")
def download_historical_archive_file(archive_id: str, filename: str) -> FileResponse:
    """Download one read-only file from a verified historical archive."""
    try:
        path = history_reader_service.resolve_file(archive_id, filename)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return FileResponse(path, filename=path.name)
