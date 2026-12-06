"""Generic lazy services for the remaining saved M2 report pages."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from threading import RLock
from typing import Any, cast

from backend.runs import PROJECT_ROOT, REPORTS_ROOT, format_service_error

POLICIES = ("zero_onset", "clipped_table")


class SavedM2Service:
    """Read-only access to one registered saved M2 report family."""

    def __init__(self, kind: str, factory: Callable[[], Any], supports_views: bool) -> None:
        self.kind = kind
        self._factory = factory
        self._supports_views = supports_views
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
                self._app = self._factory()
                return self._app
            except Exception as error:
                self._error, self._missing = format_service_error(error)
                raise RuntimeError(self._error) from error

    def status(self) -> dict[str, Any]:
        try:
            self._ensure()
        except RuntimeError as error:
            return {"available": False, "message": str(error), "missing": list(self._missing)}
        return {
            "available": True,
            "message": None,
            "missing": [],
            "supports_views": self._supports_views,
        }

    def metadata(self) -> dict[str, Any]:
        app = self._ensure()
        if hasattr(app, "metadata"):
            value = dict(app.metadata())
        else:
            value = {"artifacts": sorted(app.artifacts)}
        value["supports_views"] = self._supports_views
        if self._supports_views:
            value["policies"] = list(POLICIES)
        return value

    def view(self, policy: str) -> dict[str, Any]:
        if not self._supports_views:
            raise ValueError("this saved report family has no policy views")
        return cast(dict[str, Any], self._ensure().view(policy))

    def artifact(self, token: str) -> Path:
        return cast(Path, self._ensure().artifact(token))

    def close(self) -> None:
        with self._lock:
            self._app = None


def _comparison() -> Any:
    from arspectwin.platform.m2_saved_comparison import SavedTemperatureComparison

    return SavedTemperatureComparison(reports_root=REPORTS_ROOT)


def _inversion() -> Any:
    from arspectwin.platform.m2_saved_inversion import SavedInversionDiagnostics

    return SavedInversionDiagnostics(PROJECT_ROOT)


def _nodes() -> Any:
    from arspectwin.platform.m2_saved_nodes import SavedTemperatureNodes

    return SavedTemperatureNodes(PROJECT_ROOT)


def _node_comparison() -> Any:
    from arspectwin.platform.m2_saved_node_comparison import SavedNodeComparison

    return SavedNodeComparison(_nodes())


def _pixel_residuals() -> Any:
    from arspectwin.platform.m2_saved_pixel_residuals import SavedPixelResiduals

    return SavedPixelResiduals(_nodes())


SERVICES: dict[str, SavedM2Service] = {
    "comparison": SavedM2Service("comparison", _comparison, False),
    "inversion": SavedM2Service("inversion", _inversion, False),
    "node_comparison": SavedM2Service("node_comparison", _node_comparison, True),
    "pixel_residuals": SavedM2Service("pixel_residuals", _pixel_residuals, True),
}


def close_all() -> None:
    for service in SERVICES.values():
        service.close()
