"""Lazy service wrapper for the migrated M2 retrieval React page."""

from __future__ import annotations

from pathlib import Path
from threading import RLock
from typing import Any, cast
from uuid import uuid4

from backend.runs import REPORTS_ROOT, RUNS_ROOT, display_path, format_service_error


class M2RetrievalService:
    """Own one legacy retrieval queue without hiding missing local artifacts."""

    def __init__(self) -> None:
        self._app: Any | None = None
        self._error: str | None = None
        self._missing: list[str] = []
        self._lock = RLock()

    def _ensure(self) -> Any:
        with self._lock:
            if self._app is not None:
                return self._app
            if self._error is not None:
                raise RuntimeError(self._error)
            try:
                from arspectwin.platform.m2_retrieval_jobs import M2RetrievalJobs

                RUNS_ROOT.mkdir(parents=True, exist_ok=True)
                output = RUNS_ROOT / f"m2-retrieval-{uuid4().hex[:12]}"
                self._app = M2RetrievalJobs(output, reports_root=REPORTS_ROOT)
                return self._app
            except Exception as error:
                self._error, self._missing = format_service_error(error)
                raise RuntimeError(self._error) from error

    def status(self) -> dict[str, Any]:
        try:
            self._ensure()
        except RuntimeError as error:
            return {
                "available": False,
                "message": str(error),
                "missing": list(self._missing),
                "reports_root": display_path(REPORTS_ROOT),
            }
        return {
            "available": True,
            "message": None,
            "missing": [],
            "reports_root": display_path(REPORTS_ROOT),
        }

    def catalog(self) -> dict[str, Any]:
        return cast(dict[str, Any], self._ensure().catalog())

    def submit(self, source_id: str) -> dict[str, Any]:
        return cast(dict[str, Any], self._ensure().submit({"source_id": source_id}))

    def view(self, job_id: str) -> dict[str, Any]:
        return cast(dict[str, Any], self._ensure().view(job_id))

    def artifact(self, job_id: str, name: str) -> Path:
        return cast(Path, self._ensure().artifact(job_id, name))

    def close(self) -> None:
        with self._lock:
            if self._app is not None:
                self._app.close()
                self._app = None


service = M2RetrievalService()
