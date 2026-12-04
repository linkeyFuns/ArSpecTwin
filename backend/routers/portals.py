"""REST routes for launching and navigating the legacy M1/M2 portals."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.portal_manager import PortalManager
from backend.schemas import PortalLaunchRequest, PortalLaunchResult, PortalListResponse

router = APIRouter(prefix="/api/portals", tags=["portals"])
manager = PortalManager()


@router.get("", response_model=PortalListResponse)
def list_portals() -> PortalListResponse:
    """List every legacy portal plus its live status and launch arguments."""

    return PortalListResponse(portals=manager.list())


@router.post("/{name}/launch", response_model=PortalLaunchResult)
def launch_portal(name: str, request: PortalLaunchRequest) -> PortalLaunchResult:
    """Start one allowlisted ``serve_*.py`` process with validated arguments."""

    try:
        running = manager.launch(name, request.values)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return PortalLaunchResult(
        name=name,
        status="running" if running.url else "started",
        url=running.url,
        pid=running.process.pid,
        message=None if running.url else "process started; no URL detected yet",
    )


@router.post("/{name}/stop", response_model=PortalLaunchResult)
def stop_portal(name: str) -> PortalLaunchResult:
    """Stop one portal process owned by this backend."""

    manager.stop(name)
    return PortalLaunchResult(name=name, status="stopped")


@router.get("/{name}/logs")
def portal_logs(name: str) -> dict[str, str]:
    """Return the tail of a portal's log for launch diagnostics."""

    running = manager._running.get(name)
    if running is None:
        raise HTTPException(status_code=404, detail="portal is not running")
    return {"log": running.log_path.read_text(encoding="utf-8", errors="replace")[-4000:]}
