"""Dynamic service lookup helpers preserving monkeypatch compatibility on scene_lab."""

from __future__ import annotations

import sys
from typing import Any, cast

from arspectwin.simulate.cr_research import (
    CRResearchRequest,
    CRResearchResult,
    load_cr_research_model,
    run_cr_research_spectrum,
)
from backend.coupled_cr_workbench import CoupledCRWorkbenchService, coupled_cr_service
from backend.cr_research_archive import CrResearchArchiveService, cr_research_archive_service
from backend.virtual_lab import VirtualLabService, virtual_lab_service


def get_virtual_lab_service() -> VirtualLabService:
    mod = sys.modules.get("backend.routers.scene_lab")
    if mod is not None and hasattr(mod, "virtual_lab_service"):
        return cast(VirtualLabService, mod.virtual_lab_service)
    return virtual_lab_service


def get_coupled_cr_service() -> CoupledCRWorkbenchService:
    mod = sys.modules.get("backend.routers.scene_lab")
    if mod is not None and hasattr(mod, "coupled_cr_service"):
        return cast(CoupledCRWorkbenchService, mod.coupled_cr_service)
    return coupled_cr_service


def get_cr_research_archive_service() -> CrResearchArchiveService:
    mod = sys.modules.get("backend.routers.scene_lab")
    if mod is not None and hasattr(mod, "cr_research_archive_service"):
        return cast(CrResearchArchiveService, mod.cr_research_archive_service)
    return cr_research_archive_service


def get_load_cr_research_model(model_id: str) -> Any:
    mod = sys.modules.get("backend.routers.scene_lab")
    fn = (
        mod.load_cr_research_model
        if mod is not None and hasattr(mod, "load_cr_research_model")
        else load_cr_research_model
    )
    return fn(model_id)


def get_run_cr_research_spectrum(
    request: CRResearchRequest, *, loaded: Any
) -> CRResearchResult:
    mod = sys.modules.get("backend.routers.scene_lab")
    fn = (
        mod.run_cr_research_spectrum
        if mod is not None and hasattr(mod, "run_cr_research_spectrum")
        else run_cr_research_spectrum
    )
    return cast(CRResearchResult, fn(request, loaded=loaded))
