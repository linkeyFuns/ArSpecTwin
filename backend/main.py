"""FastAPI application entry point for the ArSpecTwin full-stack backend."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.routers import fit, portals, run, spectrum


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    portals.manager.stop_all()


app = FastAPI(
    title="ArSpecTwin API",
    description="Thin REST adapter over the ArSpecTwin traceable forward/inference library.",
    version="0.1.0",
    lifespan=lifespan,
)

# Development only: the Vite dev server runs on a different origin. Production serves the
# built frontend from the same origin, so CORS is harmless there.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(spectrum.router)
app.include_router(run.router)
app.include_router(fit.router)
app.include_router(portals.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Liveness probe used by the frontend to confirm the backend is reachable."""

    return {"status": "ok"}
