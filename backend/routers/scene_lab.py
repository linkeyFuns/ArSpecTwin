"""Routes for the synthetic scene lab, V08-D virtual instrument lab, and run artifacts."""

from threading import Lock
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import FileResponse

from arspectwin.instrument.virtual_twin import (
    DerivedGratingOptics,
    GratingOpticsSpec,
    VirtualInstrumentConfig,
)
from arspectwin.schemas import StrictModel
from arspectwin.simulate.capability_registry import DomainIntersectionResult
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
    load_cr_research_model,
    run_cr_research_spectrum,
)
from arspectwin.simulate.scientific_spec import (
    NoBoolFloat,
    PresetTemplateId,
    ScientificModelSpec,
    ScientificSynthesisRequest,
    ion_density_ratio_from_ionization_fraction,
    ionization_fraction_from_ion_density_ratio,
)
from backend.coupled_cr_workbench import (
    CoupledCRJointRequest,
    CoupledCRJointResponse,
    CoupledCRReplayResponse,
    CoupledCRRunDetailResponse,
    CoupledCRRunListResponse,
    CoupledCRScanRequest,
    CoupledCRScanResponse,
    CoupledCRSensitivityRequest,
    CoupledCRSensitivityResponse,
    CoupledCRSimulateRequest,
    CoupledCRSimulateResponse,
    CoupledCRStatusResponse,
    coupled_cr_service,
)
from backend.cr_research_archive import (
    CRResearchArchiveDeleteResponse,
    CRResearchArchiveDetail,
    CRResearchArchiveList,
    CRResearchArchiveSaveRequest,
    CRResearchArchiveSummary,
    CRResearchVerifyResponse,
    compare_results,
    cr_research_archive_service,
)
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.virtual_lab import (
    AdaptInstrumentWindowRequest,
    ArchivedWorkbenchConfiguration,
    GratingOpticsWindowRequest,
    SaveInstrumentConfigRequest,
    SaveInstrumentConfigResponse,
    ScientificCompatibilityRequest,
    ScientificObservationRequest,
    SourceDerivedGratingOptics,
    VirtualCapabilitiesResponse,
    VirtualCompatibilityCheckRequest,
    VirtualLabPresetsResponse,
    VirtualObserveRequest,
    VirtualObserveResponse,
    VirtualPhysicsRequest,
    VirtualReplayVerificationResponse,
    VirtualSynthesizeResponse,
    virtual_lab_service,
)
from backend.virtual_sweep import (
    WorkbenchSweepAxis,
    WorkbenchSweepReplay,
    WorkbenchSweepRequest,
    WorkbenchSweepResponse,
    workbench_sweep_artifact,
    workbench_sweep_axes,
)
from backend.workbench_operations import (
    COUPLED_CR_JOINT,
    COUPLED_CR_REPLAY,
    COUPLED_CR_SCAN,
    COUPLED_CR_SENSITIVITY,
    COUPLED_CR_SIMULATE,
    OBSERVE,
    REPLAY,
    SPEC_OBSERVE,
    SPEC_SYNTHESIZE,
    SWEEP,
    SWEEP_REPLAY,
    SYNTHESIZE,
)

router = APIRouter(prefix="/api/scene-lab", tags=["scene-lab"])

_SUNSET_PHASE_LEGACY_FLAT = "V1.0.0"
_cr_research_lock = Lock()


def _mark_deprecated_flat_route(response: Response, *, successor: str) -> None:
    """Attach standard deprecation metadata headers to legacy flat virtual-lab routes (C08)."""
    response.headers["Deprecation"] = "true"
    response.headers["X-ArSpecTwin-Deprecated-Endpoint"] = "true"
    response.headers["X-ArSpecTwin-Successor-Endpoint"] = successor
    response.headers["X-ArSpecTwin-Sunset-Phase"] = _SUNSET_PHASE_LEGACY_FLAT


class ArIIAbundance(StrictModel):
    kind: Literal["density_ratio", "ionization_fraction"]
    value: NoBoolFloat


@router.post("/virtual/convert-ar-ii-abundance", response_model=ArIIAbundance)
def convert_ar_ii_abundance(request: ArIIAbundance) -> ArIIAbundance:
    """Convert the entered dimensionless abundance to its other representation."""
    try:
        if request.kind == "density_ratio":
            return ArIIAbundance(
                kind="ionization_fraction",
                value=ionization_fraction_from_ion_density_ratio(request.value),
            )
        return ArIIAbundance(
            kind="density_ratio",
            value=ion_density_ratio_from_ionization_fraction(request.value),
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/virtual/presets", response_model=VirtualLabPresetsResponse)
def virtual_presets() -> VirtualLabPresetsResponse:
    return virtual_lab_service.presets()


@router.get("/virtual/preset-spec/{template_id}", response_model=ScientificModelSpec)
def virtual_preset_spec(template_id: PresetTemplateId) -> ScientificModelSpec:
    """Return an initial ScientificModelSpec constructed from a named preset template."""
    try:
        return virtual_lab_service.build_preset_spec(template_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/virtual/capabilities", response_model=VirtualCapabilitiesResponse)
def virtual_capabilities() -> VirtualCapabilitiesResponse:
    return virtual_lab_service.capabilities()


@router.post("/virtual/spec/check-compatibility", response_model=DomainIntersectionResult)
def virtual_spec_check_compatibility(
    request: ScientificCompatibilityRequest,
) -> DomainIntersectionResult:
    """Authoritative V0.9.1 pre-flight domain intersection directly from ScientificModelSpec."""
    return virtual_lab_service.check_spec_compatibility(request)


@router.post("/virtual/spec/synthesize", response_model=VirtualSynthesizeResponse)
def virtual_spec_synthesize(
    request: ScientificSynthesisRequest,
) -> VirtualSynthesizeResponse:
    """Authoritative V0.9.1 source synthesis directly from ScientificModelSpec."""
    try:
        return SPEC_SYNTHESIZE(virtual_lab_service, request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/virtual/spec/observe", response_model=VirtualObserveResponse)
def virtual_spec_observe(
    request: ScientificObservationRequest,
) -> VirtualObserveResponse:
    """Authoritative V0.9.1 observation directly from ScientificModelSpec or cache."""
    try:
        return SPEC_OBSERVE(virtual_lab_service, request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post(
    "/virtual/check-compatibility",
    response_model=DomainIntersectionResult,
    deprecated=True,
)
def virtual_check_compatibility(
    request: VirtualCompatibilityCheckRequest,
    response: Response,
) -> DomainIntersectionResult:
    _mark_deprecated_flat_route(
        response, successor="/api/scene-lab/virtual/spec/check-compatibility",
    )
    return virtual_lab_service.check_compatibility(request)


@router.post("/virtual/adapt-instrument-window", response_model=VirtualInstrumentConfig)
def virtual_adapt_window(request: AdaptInstrumentWindowRequest) -> VirtualInstrumentConfig:
    try:
        return request.resolve()
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/virtual/sweep", response_model=WorkbenchSweepResponse)
def virtual_sweep(request: WorkbenchSweepRequest) -> WorkbenchSweepResponse:
    try:
        return SWEEP(virtual_lab_service, request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except (SimulatorInvalidRequestError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/virtual/spec/sweep-axes", response_model=tuple[WorkbenchSweepAxis, ...])
def virtual_sweep_axes(request: ScientificModelSpec) -> tuple[WorkbenchSweepAxis, ...]:
    return workbench_sweep_axes(request)


@router.get("/virtual/sweeps/{run_id}/artifacts/{name}")
def virtual_sweep_artifact(run_id: str, name: str) -> FileResponse:
    try:
        path = workbench_sweep_artifact(virtual_lab_service, run_id, name)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return FileResponse(path, filename=path.name)


@router.post("/virtual/sweeps/{run_id}/replay", response_model=WorkbenchSweepReplay)
def virtual_sweep_replay(run_id: str) -> WorkbenchSweepReplay:
    try:
        return SWEEP_REPLAY(virtual_lab_service, run_id)
    except (SimulatorInvalidRequestError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post(
    "/virtual/synthesize",
    response_model=VirtualSynthesizeResponse,
    deprecated=True,
)
def virtual_synthesize(
    request: VirtualPhysicsRequest,
    response: Response,
) -> VirtualSynthesizeResponse:
    _mark_deprecated_flat_route(response, successor="/api/scene-lab/virtual/spec/synthesize")
    try:
        return SYNTHESIZE(virtual_lab_service, request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post(
    "/virtual/observe",
    response_model=VirtualObserveResponse,
    deprecated=True,
)
def virtual_observe(
    request: VirtualObserveRequest,
    response: Response,
) -> VirtualObserveResponse:
    _mark_deprecated_flat_route(response, successor="/api/scene-lab/virtual/spec/observe")
    try:
        return OBSERVE(virtual_lab_service, request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/virtual/derive-optics", response_model=DerivedGratingOptics)
def virtual_derive_optics(request: GratingOpticsSpec) -> DerivedGratingOptics:
    try:
        return virtual_lab_service.derive_optics(request)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/virtual/derive-optics-for-source", response_model=SourceDerivedGratingOptics)
def virtual_derive_source_optics(request: GratingOpticsWindowRequest) -> SourceDerivedGratingOptics:
    try:
        geometry = request.resolve()
        result = virtual_lab_service.derive_optics(geometry)
        return SourceDerivedGratingOptics(**result.model_dump(), evaluated_geometry=geometry)
    except (SimulatorInvalidRequestError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/virtual/runs/{run_id}/artifacts/{name}")
def virtual_artifact(run_id: str, name: str) -> FileResponse:
    try:
        path = virtual_lab_service.artifact(run_id, name)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return FileResponse(path, filename=path.name)


@router.get("/virtual/runs/{run_id}/configuration", response_model=ArchivedWorkbenchConfiguration)
def virtual_archived_configuration(run_id: str) -> ArchivedWorkbenchConfiguration:
    try:
        return virtual_lab_service.archived_configuration(run_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/virtual/runs/{run_id}/replay", response_model=VirtualReplayVerificationResponse)
def virtual_replay_run(run_id: str) -> VirtualReplayVerificationResponse:
    try:
        return REPLAY(virtual_lab_service, run_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/virtual/configs", response_model=SaveInstrumentConfigResponse)
def virtual_save_config(request: SaveInstrumentConfigRequest) -> SaveInstrumentConfigResponse:
    try:
        return virtual_lab_service.save_config(request)
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/virtual/configs/{config_id}", response_model=SaveInstrumentConfigResponse)
def virtual_load_config(config_id: str) -> SaveInstrumentConfigResponse:
    try:
        return virtual_lab_service.load_config(config_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.get("/virtual/coupled-cr/status", response_model=CoupledCRStatusResponse)
def coupled_cr_status() -> CoupledCRStatusResponse:
    return coupled_cr_service.status()


@router.post("/virtual/coupled-cr/simulate", response_model=CoupledCRSimulateResponse)
def coupled_cr_simulate(request: CoupledCRSimulateRequest) -> CoupledCRSimulateResponse:
    try:
        return COUPLED_CR_SIMULATE(coupled_cr_service, request)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/virtual/coupled-cr/models", response_model=CRResearchModelCatalog)
def coupled_cr_models() -> CRResearchModelCatalog:
    """Return the registry-driven model catalog and current local asset availability."""
    return list_cr_research_models()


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
            model = load_cr_research_model(request.model_id)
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
            return run_cr_research_spectrum(request, loaded=model)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    finally:
        _cr_research_lock.release()


def _load_research_model_or_http(model_id: str) -> Any:
    try:
        get_model_entry(load_registry(), model_id)
    except KeyError as error:
        raise HTTPException(
            status_code=422, detail=f"unknown CR research model id: {model_id}",
        ) from error
    try:
        return load_cr_research_model(model_id)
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


@router.post("/virtual/coupled-cr/research/runs", response_model=CRResearchArchiveSummary)
def coupled_cr_research_run_save(request: CRResearchArchiveSaveRequest) -> CRResearchArchiveSummary:
    """Archive only after authoritative recomputation matches identity, numerics and quality."""
    submitted = request.result
    if not _cr_research_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="another CR research calculation is running")
    try:
        model = _load_research_model_or_http(submitted.model_id)
        try:
            authoritative = run_cr_research_spectrum(submitted.input, loaded=model)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    finally:
        _cr_research_lock.release()
    comparison = compare_results(submitted, authoritative)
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
        return cr_research_archive_service.save(authoritative)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/virtual/coupled-cr/research/runs", response_model=CRResearchArchiveList)
def coupled_cr_research_runs(
    offset: int = Query(default=0, ge=0),
    limit: int | None = Query(default=None, ge=1, le=200),
) -> CRResearchArchiveList:
    return cr_research_archive_service.list_runs(offset=offset, limit=limit)


@router.get("/virtual/coupled-cr/research/runs/{run_id}", response_model=CRResearchArchiveDetail)
def coupled_cr_research_run_detail(run_id: str) -> CRResearchArchiveDetail:
    try:
        return cr_research_archive_service.detail(run_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/virtual/coupled-cr/research/runs/{run_id}/artifacts/{name}")
def coupled_cr_research_run_artifact(run_id: str, name: str) -> Response:
    try:
        data = cr_research_archive_service.download(run_id, name)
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
        return cr_research_archive_service.delete(run_id)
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
        stored = cr_research_archive_service.read_for_verify(run_id)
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
            recomputed = run_cr_research_spectrum(stored.request, loaded=model)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    finally:
        _cr_research_lock.release()
    return cr_research_archive_service.compare(run_id, stored.result, recomputed)


@router.post("/virtual/coupled-cr/scan", response_model=CoupledCRScanResponse)
def coupled_cr_scan(request: CoupledCRScanRequest) -> CoupledCRScanResponse:
    try:
        return COUPLED_CR_SCAN(coupled_cr_service, request)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/virtual/coupled-cr/sensitivity", response_model=CoupledCRSensitivityResponse)
def coupled_cr_sensitivity(
    request: CoupledCRSensitivityRequest,
) -> CoupledCRSensitivityResponse:
    try:
        return COUPLED_CR_SENSITIVITY(coupled_cr_service, request)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/virtual/coupled-cr/joint", response_model=CoupledCRJointResponse)
def coupled_cr_joint(request: CoupledCRJointRequest) -> CoupledCRJointResponse:
    try:
        return COUPLED_CR_JOINT(coupled_cr_service, request)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/virtual/coupled-cr/runs", response_model=CoupledCRRunListResponse)
def coupled_cr_runs() -> CoupledCRRunListResponse:
    return coupled_cr_service.list_runs()


@router.get("/virtual/coupled-cr/runs/{run_id}", response_model=CoupledCRRunDetailResponse)
def coupled_cr_run_detail(run_id: str) -> CoupledCRRunDetailResponse:
    try:
        return coupled_cr_service.get_run(run_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post(
    "/virtual/coupled-cr/runs/{run_id}/replay", response_model=CoupledCRReplayResponse,
)
def coupled_cr_run_replay(run_id: str) -> CoupledCRReplayResponse:
    try:
        return COUPLED_CR_REPLAY(coupled_cr_service, run_id)
    except SimulatorInvalidRequestError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except SimulatorNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SimulatorUnavailableError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
