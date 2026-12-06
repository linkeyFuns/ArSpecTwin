"""Lazy service wrapper for the migrated M1 Demo Hub React page."""

from __future__ import annotations

from threading import RLock
from typing import Any, cast

from backend.runs import PROJECT_ROOT, display_path, format_service_error

CONFIG = PROJECT_ROOT / "configs" / "platform" / "ar_i_m1_demo_hub_v0.1.0.yaml"


class M1DemoHubService:
    """Own one read-only DemoHub without hiding missing saved artifacts."""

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
                from arspectwin.platform.m1_demo_hub import DemoHub

                self._app = DemoHub(CONFIG)
                return self._app
            except Exception as error:
                self._error, self._missing = format_service_error(error, config=CONFIG)
                raise RuntimeError(self._error) from error

    def status(self) -> dict[str, Any]:
        try:
            self._ensure()
        except RuntimeError as error:
            return {
                "available": False,
                "message": str(error),
                "missing": list(self._missing),
                "config": display_path(CONFIG),
            }
        return {
            "available": True,
            "message": None,
            "missing": [],
            "config": display_path(CONFIG),
        }

    def overview(self) -> dict[str, Any]:
        return cast(dict[str, Any], self._ensure().metadata())

    def simulation(self, key: str) -> dict[str, Any]:
        return cast(dict[str, Any], self._ensure().simulation(key))

    def recovery_catalog(self) -> dict[str, Any]:
        return cast(dict[str, Any], self._ensure().results.catalog())

    def recovery_view(self, key: str) -> dict[str, Any]:
        return cast(dict[str, Any], self._ensure().results.view(key))

    def recovery_artifact(self, name: str) -> bytes:
        return cast(bytes, self._ensure().results.artifact_bytes(name))

    def close(self) -> None:
        with self._lock:
            if self._app is not None:
                self._app.close()
                self._app = None


service = M1DemoHubService()
