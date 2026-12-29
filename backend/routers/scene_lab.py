"""Aggregator router for /api/scene-lab (virtual lab, sweeps, coupled CR, CR research)."""

from fastapi import APIRouter

from arspectwin.simulate.cr_research import (
    load_cr_research_model,
    run_cr_research_spectrum,
)
from backend.coupled_cr_workbench import coupled_cr_service
from backend.cr_research_archive import cr_research_archive_service
from backend.routers import (
    scene_lab_coupled_cr,
    scene_lab_cr_research,
    scene_lab_sweep,
    scene_lab_virtual,
)
from backend.virtual_lab import virtual_lab_service

router = APIRouter(prefix="/api/scene-lab", tags=["scene-lab"])
router.include_router(scene_lab_virtual.router)
router.include_router(scene_lab_sweep.router)
router.include_router(scene_lab_coupled_cr.router)
router.include_router(scene_lab_cr_research.router)

__all__ = [
    "coupled_cr_service",
    "cr_research_archive_service",
    "load_cr_research_model",
    "router",
    "run_cr_research_spectrum",
    "virtual_lab_service",
]
