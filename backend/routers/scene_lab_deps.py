"""Dynamic service lookup helpers preserving monkeypatch compatibility on scene_lab."""

from __future__ import annotations

import sys
from typing import cast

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
