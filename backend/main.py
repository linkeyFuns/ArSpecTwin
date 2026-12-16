"""FastAPI application entry point for the ArSpecTwin full-stack backend."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from arspectwin import __version__
from backend.m1_demo_hub import service as m1_demo_hub_service
from backend.m1_exposure import service as m1_exposure_service
from backend.m1_prediction import service as m1_prediction_service
from backend.m1_recovery import service as m1_recovery_service
from backend.m1_research import service as m1_research_service
from backend.m2_mechanism import service as m2_mechanism_service
from backend.m2_mixing import service as m2_mixing_service
from backend.m2_nodes import service as m2_nodes_service
from backend.m2_retrieval import service as m2_retrieval_service
from backend.m2_saved import close_all as close_saved_m2
from backend.routers import (
    broadband_ar_i,
    diagnostics,
    experiment,
    fit,
    history,
    m1_demo_hub,
    m1_exposure,
    m1_prediction,
    m1_recovery,
    m1_recovery_sim,
    m1_research,
    m1_simulator,
    m2_mechanism,
    m2_mixing,
    m2_nodes,
    m2_retrieval,
    m2_saved,
    m2_simulator,
    portals,
    run,
    scene_lab,
    spectrum,
    transient_molecular,
)

FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    portals.manager.stop_all()
    m2_retrieval_service.close()
    m1_demo_hub_service.close()
    m1_research_service.close()
    m1_exposure_service.close()
    m1_prediction_service.close()
    m1_recovery_service.close()
    m2_mechanism_service.close()
    m2_mixing_service.close()
    m2_nodes_service.close()
    close_saved_m2()


def create_app(frontend_dist: Path | None = None) -> FastAPI:
    """Create the API app, optionally serving a built frontend from ``frontend_dist``."""

    dist = FRONTEND_DIST if frontend_dist is None else frontend_dist
    application = FastAPI(
        title="ArSpecTwin API",
        description="Thin REST adapter over the ArSpecTwin traceable forward/inference library.",
        version=__version__,
        lifespan=lifespan,
    )

    # Development only: the Vite dev server runs on a different origin. Production serves the
    # built frontend from the same origin, so CORS is harmless there.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(spectrum.router)
    application.include_router(run.router)
    application.include_router(fit.router)
    application.include_router(portals.router)
    application.include_router(m2_retrieval.router)
    application.include_router(m1_demo_hub.router)
    application.include_router(m1_research.router)
    application.include_router(m1_exposure.router)
    application.include_router(m1_prediction.router)
    application.include_router(m1_recovery.router)
    application.include_router(m1_recovery_sim.router)
    application.include_router(m1_simulator.router)
    application.include_router(broadband_ar_i.router)
    application.include_router(scene_lab.router)
    application.include_router(diagnostics.router)
    application.include_router(history.router)
    application.include_router(transient_molecular.router)
    application.include_router(experiment.router)
    application.include_router(m2_mechanism.router)
    application.include_router(m2_mixing.router)
    application.include_router(m2_nodes.router)
    application.include_router(m2_saved.router)
    application.include_router(m2_simulator.router)

    @application.get("/api/health")
    def health() -> dict[str, str]:
        """Liveness probe used by the frontend to confirm the backend is reachable."""

        return {"status": "ok"}

    # Production single-origin hosting. In development the Vite server proxies /api here; in
    # production the same FastAPI process serves both the API and the built React assets.
    # ``index.html`` without ``assets/`` is a half-built tree (e.g. an interrupted build):
    # mounting StaticFiles would raise at startup, so treat it as "not built" and answer 503.
    if (dist / "index.html").is_file() and (dist / "assets").is_dir():
        application.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @application.get("/", include_in_schema=False)
        def frontend_index() -> FileResponse:
            return FileResponse(dist / "index.html")

        @application.get("/index.html", include_in_schema=False)
        def frontend_index_alias() -> FileResponse:
            return FileResponse(dist / "index.html")

        if (dist / "favicon.svg").is_file():

            @application.get("/favicon.svg", include_in_schema=False)
            def frontend_favicon() -> FileResponse:
                return FileResponse(dist / "favicon.svg")

    else:

        @application.get("/", include_in_schema=False)
        def frontend_missing() -> JSONResponse:
            return JSONResponse(
                status_code=503,
                content={
                    "status": "frontend_not_built",
                    "message": "run `npm run build` in frontend/ or start `arspec-web`",
                },
            )

    return application


app = create_app()
