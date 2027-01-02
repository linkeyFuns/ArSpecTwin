"""Run the production app with a temporary workbench store for browser tests."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from backend.coupled_cr_workbench import CoupledCRWorkbenchService
from backend.cr_research_archive import CrResearchArchiveService
from backend.main import app
from backend.routers import run, scene_lab
from backend.runs import PROJECT_ROOT
from backend.virtual_lab import VirtualLabService
from frontend.e2e.dcms_fixture import install_dcms_fixture


def main() -> None:
    with TemporaryDirectory(prefix="arspectwin-browser-tests-") as temporary:
        install_dcms_fixture(Path(temporary))
        service = VirtualLabService(PROJECT_ROOT, Path(temporary))
        run.virtual_lab_service = service
        scene_lab.virtual_lab_service = service
        scene_lab.coupled_cr_service = CoupledCRWorkbenchService(
            Path(temporary) / "coupled_cr"
        )
        archive_service = CrResearchArchiveService(Path(temporary) / "cr_research")
        scene_lab.cr_research_archive_service = archive_service
        run.cr_research_archive_service = archive_service
        uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("ARSPECTWIN_E2E_PORT", "18893")))


if __name__ == "__main__":
    main()
