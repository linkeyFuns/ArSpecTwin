"""Lazy service wrapper for the migrated M1 frozen-prediction React page."""

from __future__ import annotations

from threading import RLock
from typing import Any, cast
from uuid import uuid4

from backend.runs import PROJECT_ROOT, RUNS_ROOT, display_path, format_service_error

CONFIG = PROJECT_ROOT / "configs" / "platform" / "ar_i_m1_platform_prediction_v0.1.0.yaml"


class M1PredictionService:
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
                from arspectwin.learn.m1_prediction_browser import PredictionBrowser

                app = PredictionBrowser(CONFIG)
                RUNS_ROOT.mkdir(parents=True, exist_ok=True)
                app.reserve(RUNS_ROOT / f"prediction-{uuid4().hex[:12]}")
                self._app = app
                return app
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

    def catalog(self) -> dict[str, Any]:
        return cast(dict[str, Any], self._ensure().catalog())

    def view(self, index: int, model_id: str) -> dict[str, Any]:
        return cast(dict[str, Any], self._ensure().view(index, model_id))

    def spectrum(self, index: int) -> dict[str, Any]:
        return cast(dict[str, Any], self._ensure().spectrum(index))

    def close(self) -> None:
        with self._lock:
            self._app = None


service = M1PredictionService()
