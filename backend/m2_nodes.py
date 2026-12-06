"""Lazy service wrapper for the migrated M2 direct-temperature-node React page."""

from __future__ import annotations

from pathlib import Path
from threading import RLock
from typing import Any, cast

from backend.runs import PROJECT_ROOT, format_service_error


class M2NodeService:
    """Own one read-only direct-forward node reader without hiding missing reports."""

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
                from arspectwin.platform.m2_saved_nodes import SavedTemperatureNodes

                self._app = SavedTemperatureNodes(PROJECT_ROOT)
                return self._app
            except Exception as error:
                self._error, self._missing = format_service_error(error)
                raise RuntimeError(self._error) from error

    def status(self) -> dict[str, Any]:
        try:
            self._ensure()
        except RuntimeError as error:
            return {"available": False, "message": str(error), "missing": list(self._missing)}
        return {"available": True, "message": None, "missing": []}

    def metadata(self) -> dict[str, Any]:
        return cast(dict[str, Any], self._ensure().metadata())

    def view(self, temperature: str, policy: str) -> dict[str, Any]:
        return cast(dict[str, Any], self._ensure().view(temperature, policy))

    def artifact(self, token: str) -> Path:
        return cast(Path, self._ensure().artifact(token))

    def close(self) -> None:
        with self._lock:
            self._app = None


service = M2NodeService()
