"""FastAPI application entry point for the unified ArSpecTwin V0.9.1 backend.

Mounts ONLY the five authoritative domain routers:
- ``/api/scene-lab/virtual/*`` (ScientificModelSpec synthesis, observation, optics, sweeps, replay)
- ``/api/diagnostics/*`` (line ID, single-line fit, Ar I synthetic study, N2 T_rot recovery)
- ``/api/run/*`` (unified workbench run index & manifest/lineage access)
- ``/api/history/*`` (versioned read-only historical research archive reader)
- ``/api/experiment/*`` (read-only EXP-AR-v1.0.0 calibration/intake gate)
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from arspectwin import __version__
from backend.routers import (
    diagnostics,
    experiment,
    history,
    run,
    scene_lab,
)

FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


def _strict_json_safe(value: Any) -> Any:
    """Keep validation error responses strict JSON even when input contained NaN/Infinity."""
    if isinstance(value, float):
        return value if math.isfinite(value) else "non-finite number rejected"
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, BaseException):
        return type(value).__name__
    if isinstance(value, dict):
        return {str(key): _strict_json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_strict_json_safe(item) for item in value]
    return str(value)


def create_app(frontend_dist: Path | None = None) -> FastAPI:
    """Create the API app, optionally serving a built frontend from ``frontend_dist``."""

    dist = FRONTEND_DIST if frontend_dist is None else frontend_dist
    application = FastAPI(
        title="ArSpecTwin API",
        description=(
            "Unified scientific REST adapter over the ArSpecTwin OES "
            "simulation & diagnostics library."
        ),
        version=__version__,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(RequestValidationError)
    async def _validation_error_handler(
        _request: Request, exc: RequestValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": _strict_json_safe(exc.errors())},
        )

    application.include_router(scene_lab.router)
    application.include_router(diagnostics.router)
    application.include_router(run.router)
    application.include_router(history.router)
    application.include_router(experiment.router)

    @application.get("/api/health")
    def health() -> dict[str, str]:
        """Liveness probe used by the frontend to confirm the backend is reachable."""
        return {"status": "ok"}

    index_file = dist / "index.html"
    assets_dir = dist / "assets"
    if index_file.is_file() and assets_dir.is_dir():
        application.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @application.get("/", include_in_schema=False)
        def serve_root() -> FileResponse:
            return FileResponse(index_file)

        @application.get("/{full_path:path}", include_in_schema=False, response_model=None)
        def serve_spa(full_path: str) -> FileResponse | JSONResponse:
            if full_path.startswith("api/") or full_path == "api":
                return JSONResponse(status_code=404, content={"detail": "API endpoint not found"})
            candidate = (dist / full_path).resolve()
            if candidate.is_file() and candidate.is_relative_to(dist.resolve()):
                return FileResponse(candidate)
            return FileResponse(index_file)
    else:

        @application.get("/", include_in_schema=False)
        def serve_missing_or_incomplete_build() -> JSONResponse:
            return JSONResponse(
                status_code=503,
                content={
                    "status": "frontend_not_built",
                    "detail": (
                        "frontend/dist is missing or incomplete (missing index.html or assets/); "
                        "run `npm run build` inside frontend/"
                    ),
                },
            )

    return application


app = create_app()
