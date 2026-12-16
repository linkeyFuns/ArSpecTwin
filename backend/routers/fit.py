"""REST adapter for the instrument-free synthetic line fitting use case."""

from fastapi import APIRouter

from arspectwin.simulate.authoritative_entries import fit_synthetic_line
from backend.schemas import LineFitRequest, LineFitResponse

router = APIRouter(prefix="/api/fit", tags=["fit"])


@router.post("/line", response_model=LineFitResponse)
def fit_line(request: LineFitRequest) -> LineFitResponse:
    """Recover line centre and width from a synthetic noisy spectrum."""
    return fit_synthetic_line(request)
