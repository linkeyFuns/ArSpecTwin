"""REST route listing the legacy M1/M2 web portals for navigation."""

from __future__ import annotations

import ast
from pathlib import Path

from fastapi import APIRouter

from backend.schemas import PortalInfo, PortalListResponse

router = APIRouter(prefix="/api/portals", tags=["portals"])

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _docstring(path: Path) -> str:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return ""
    doc = ast.get_docstring(tree)
    return doc.strip() if doc else ""


@router.get("", response_model=PortalListResponse)
def list_portals() -> PortalListResponse:
    """Discover every ``workflows/serve_*.py`` and expose its name, description and script."""

    portals = []
    for path in sorted((PROJECT_ROOT / "workflows").glob("serve_*.py")):
        name = path.stem.removeprefix("serve_")
        portals.append(
            PortalInfo(
                name=name,
                description=_docstring(path),
                script=f"workflows/{path.name}",
                category="M2" if "m2" in name else "M1",
            )
        )
    return PortalListResponse(portals=portals)
