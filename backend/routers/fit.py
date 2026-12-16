"""REST adapter for the instrument-free synthetic line fitting use case."""

from fastapi import APIRouter

from backend.schemas import LineFitRequest, LineFitResponse
from backend.workbench_operations import FIT_LINE

router = APIRouter(prefix="/api/fit", tags=["fit"])


@router.post("/line", response_model=LineFitResponse)
def fit_line(request: LineFitRequest) -> LineFitResponse:
    """Recover line centre and width from a synthetic noisy spectrum."""
    return FIT_LINE(request)
