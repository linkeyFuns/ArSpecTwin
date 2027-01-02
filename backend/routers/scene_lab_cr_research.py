"""Registered CR research model and archive routes under /api/scene-lab."""

from threading import Lock
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Response

from arspectwin.simulate.cr_model_registry import (
    CRDatasetDigestError,
    CRDatasetMissingError,
    get_model_entry,
    load_registry,
)
from arspectwin.simulate.cr_research import (
    CRResearchModelCatalog,
    CRResearchRequest,
    CRResearchResult,
    list_cr_research_models,
)
from arspectwin.simulate.dcms_global import DCMSGlobalRequest, DCMSGlobalResult, run_dcms_global
from backend.cr_research_archive import (
    CRResearchArchiveDeleteResponse,
    CRResearchArchiveDetail,
    CRResearchArchiveList,
    CRResearchArchiveSaveRequest,
    CRResearchArchiveSummary,
    CRResearchVerifyResponse,
    compare_results,
)
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.routers.scene_lab_deps import (
    get_cr_research_archive_service,
    get_load_cr_research_model,
    get_run_cr_research_spectrum,
)

router = APIRouter()
_cr_research_lock = Lock()


def _load_research_model_or_http(model_id: str) -> Any:
    try:
        get_model_entry(load_registry(), model_id)
    except KeyError as error:
        raise HTTPException(
            status_code=422, detail=f"unknown CR research model id: {model_id}",
        ) from error
    try:
        return get_load_cr_research_model(model_id)
    except CRDatasetMissingError as error:
        raise HTTPException(
            status_code=409, detail=f"dataset missing for {model_id}; restore local assets",
        ) from error
    except CRDatasetDigestError as error:
        raise HTTPException(
            status_code=409, detail=f"dataset hash mismatch for {model_id}",
        ) from error
    except (KeyError, OSError, ValueError) as error:
        raise HTTPException(
            status_code=409,
            detail=(
                f"manifest or dataset invalid for {model_id}; "
                "verify the configured CR asset root and dataset digest"
            ),
        ) from error


@router.get("/virtual/coupled-cr/models", response_model=CRResearchModelCatalog)
def coupled_cr_models() -> CRResearchModelCatalog:
    """Return the registry-driven model catalog and current local asset availability."""
    return list_cr_research_models()


@router.post("/virtual/coupled-cr/dcms-global", response_model=DCMSGlobalResult)
def coupled_cr_dcms_global(request: DCMSGlobalRequest) -> DCMSGlobalResult:
    """Run the research global model using the server-configured CR asset root."""
    if request.physics_power is not None and (
        request.physics_power.puech_manifest_path is not None
        or request.physics_power.puech_raw_path is not None
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "HTTP dcms-global endpoint forbids custom puech_manifest_path or "
                "puech_raw_path; use server defaults"
            ),
        )
    if not _cr_research_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="another CR research calculation is running")
    try:
        return run_dcms_global(request, loaded=_load_research_model_or_http(request.model_id))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    finally:
        _cr_research_lock.release()


@router.post("/virtual/coupled-cr/research", response_model=CRResearchResult)
def coupled_cr_research(request: CRResearchRequest) -> CRResearchResult:
    """Run the local theoretical workflow with a server-configured asset root."""
    try:
        get_model_entry(load_registry(), request.model_id)
    except KeyError as error:
        raise HTTPException(
            status_code=422, detail=f"unknown CR research model id: {request.model_id}",
        ) from error
    # The explicit dataset is large. Limit concurrent model loads in this worker.
    if not _cr_research_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="another CR research calculation is running")
    try:
        try:
            model = get_load_cr_research_model(request.model_id)
        except CRDatasetMissingError as error:
            raise HTTPException(
                status_code=409,
                detail=f"dataset missing for {request.model_id}; restore local assets",
            ) from error
        except CRDatasetDigestError as error:
            raise HTTPException(
                status_code=409, detail=f"dataset hash mismatch for {request.model_id}",
            ) from error
        except (KeyError, OSError, ValueError) as error:
            raise HTTPException(
                status_code=409,
                detail=f"manifest or dataset invalid for {request.model_id}; "
                       "verify the configured CR asset root and dataset digest",
            ) from error
        try:
            return get_run_cr_research_spectrum(request, loaded=model)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    finally:
        _cr_research_lock.release()


@router.post("/virtual/coupled-cr/research/runs", response_model=CRResearchArchiveSummary)
def coupled_cr_research_run_save(request: CRResearchArchiveSaveRequest) -> CRResearchArchiveSummary:
    """Archive only after authoritative recomputation matches identity, numerics and quality."""
    submitted = request.result
    if not _cr_research_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="another CR research calculation is running")
    try:
        model = _load_research_model_or_http(submitted.model_id)
        try:
            authoritative = get_run_cr_research_spectrum(submitted.input, loaded=model)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    finally:
        _cr_research_lock.release()
    comparison = compare_results(submitted, authoritative, browser_submission=True)
    if not comparison.verified or not comparison.provenance_matched:
        mismatches = [
            ("identity", comparison.identity_mismatches),
            ("numerical", comparison.numerical_mismatches),
            ("quality", comparison.quality_mismatches),
            ("provenance", comparison.provenance_mismatches),
        ]
        fields = "；".join(f"{label}[{', '.join(items)}]" for label, items in mismatches if items)
        detail = (
            "submitted CR research result does not match authoritative recomputation: "
            f"{fields}"
        )
        raise HTTPException(status_code=422, detail=detail)
    try:
        return get_cr_research_archive_service().save(authoritative)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/virtual/coupled-cr/research/runs", response_model=CRResearchArchiveList)
def coupled_cr_research_runs(
    offset: int = Query(default=0, ge=0),
    limit: int | None = Query(default=None, ge=1, le=200),
) -> CRResearchArchiveList:
    return get_cr_research_archive_service().list_runs(offset=offset, limit=limit)


@router.get("/virtual/coupled-cr/research/runs/{run_id}", response_model=CRResearchArchiveDetail)
def coupled_cr_research_run_detail(run_id: str) -> CRResearchArchiveDetail:
    try:
        return get_cr_research_archive_service().detail(run_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/virtual/coupled-cr/research/runs/{run_id}/artifacts/{name}")
def coupled_cr_research_run_artifact(run_id: str, name: str) -> Response:
    try:
        data = get_cr_research_archive_service().download(run_id, name)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return Response(
        content=data,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.delete(
    "/virtual/coupled-cr/research/runs/{run_id}",
    response_model=CRResearchArchiveDeleteResponse,
)
def coupled_cr_research_run_delete(run_id: str) -> CRResearchArchiveDeleteResponse:
    try:
        return get_cr_research_archive_service().delete(run_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post(
    "/virtual/coupled-cr/research/runs/{run_id}/verify",
    response_model=CRResearchVerifyResponse,
)
def coupled_cr_research_run_verify(run_id: str) -> CRResearchVerifyResponse:
    """Recompute an archived request and compare identities, numerical output and quality."""
    try:
        stored = get_cr_research_archive_service().read_for_verify(run_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if not _cr_research_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="another CR research calculation is running")
    try:
        model = _load_research_model_or_http(stored.request.model_id)
        try:
            recomputed = get_run_cr_research_spectrum(stored.request, loaded=model)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    finally:
        _cr_research_lock.release()
    return get_cr_research_archive_service().compare(run_id, stored.result, recomputed)
