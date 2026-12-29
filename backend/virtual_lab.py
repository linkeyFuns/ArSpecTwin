"""V08-D companion service facade: VirtualLabService coordinator and compatibility re-exports.

Schemas, cache helpers, synthesis operators, and archive/replay logic live in
``virtual_lab_schemas``, ``virtual_lab_cache``, ``virtual_lab_synthesis``, and
``virtual_lab_archive``. ``_verify_parent_source_run`` and ``_observe_with_entry``
remain on ``VirtualLabService`` to preserve Check 18 AST lineage guards.
"""

from __future__ import annotations

import json
from collections import OrderedDict
from collections.abc import Callable
from datetime import date
from pathlib import Path
from threading import RLock

import yaml

from arspectwin.atomic import file_sha256
from arspectwin.atomic.nist import snapshot_from_nist_asd_tsv
from arspectwin.common.filesystem import reject_linked_path
from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError
from arspectwin.instrument.virtual_twin import (
    DerivedGratingOptics,
    GratingOpticsSpec,
    VirtualInstrumentConfig,
    builtin_virtual_instrument_presets,
    derive_grating_spectrometer_parameters,
)
from arspectwin.schemas import AtomicSnapshot
from arspectwin.simulate.authoritative_entries import (
    observe_steady_spectrum_with_virtual_instrument,
    observe_transient_solution_with_virtual_instrument,
)
from arspectwin.simulate.capability_registry import (
    DomainIntersectionResult,
    evaluate_scientific_compatibility,
)
from arspectwin.simulate.dispatcher import (
    ScientificModelValidationError,
    ScientificTaskDispatcher,
    ValidatedModelContext,
)
from arspectwin.simulate.layer_contracts import (
    FivePartRunIdentity,
    build_spectral_domain_ledger,
)
from arspectwin.simulate.line_catalog import load_nist_line_source
from arspectwin.simulate.m2_public_sources import (
    M2PublicSourceRepository,
)
from arspectwin.simulate.scientific_spec import (
    PRESET_TEMPLATE_BY_ID,
    SCIENTIFIC_PRESETS,
    NumericalSynthesisOptions,
    PersistenceOptions,
    PresetTemplateId,
    ScientificModelSpec,
    ScientificSynthesisRequest,
    build_preset_scientific_spec,
)
from arspectwin.simulate.transient_source import TransientArSourceEngine
from arspectwin.simulate.virtual_observation import VirtualObservationResult
from arspectwin.spectra.contract_v2 import (
    SpectrumV2,
)
from backend import virtual_lab_archive as _arch
from backend import virtual_lab_synthesis as _synth
from backend.code_identity import UNIFIED_RUN_MANIFEST_SCHEMA
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.m2_eedf_rates import M2EEDFCRRequest
from backend.runs import PROJECT_ROOT, RUN_ID_PATTERN, RUNS_ROOT, display_path, sanitize_paths
from backend.virtual_lab_cache import (
    _argon_inventory_summary,
    _bounded_n2_grid,
    _bounded_n2_grid_from_rep,
    _broadband_summary_from_result,
    _entry_identity,
    _five_part_for_entry,
    _n2_applicability,
    _preview_indices,
    _recover_archived_doppler_temperature,
    _sha256_spectrum,
    _spectrum_curves,
)
from backend.virtual_lab_results import (
    VirtualSourceIdentity,
    observation_arrays,
    observation_identity,
    spectrum_record,
    transient_spectral_arrays,
)
from backend.virtual_lab_runs import VirtualLabRunStore
from backend.virtual_lab_schemas import (
    _AIR_NIST_SOURCES,
    _BOLTZMANN_FIELDS,
    _CR_WIDTHS,
    _HARDWARE_PROFILE_REL,
    _MAX_CACHE_ENTRIES,
    _N2_CATALOG_REL,
    _N2_FIELDS,
    _NM,
    _NO_BOOL_FLOAT,
    _PHYSICAL_FIELDS,
    _SAFE_CONFIG_ID_RE,
    _SOURCE_MANIFESTS,
    SWEEP_AXIS_BY_MODEL,
    AdaptInstrumentWindowRequest,
    ArchivedWorkbenchConfiguration,
    ArgonChargeInventorySummary,
    ArN2SourceConditions,
    BroadbandRadiationSummary,
    GratingOpticsWindowRequest,
    KineticsDiagnosticsSummary,
    M2MaxwellianSourceConditions,
    SavedInstrumentConfigSummary,
    SaveInstrumentConfigRequest,
    SaveInstrumentConfigResponse,
    ScientificCompatibilityRequest,
    ScientificObservationRequest,
    SourceDerivedGratingOptics,
    SourceWorkbenchPreset,
    SweepAxis,
    VirtualCapabilitiesResponse,
    VirtualCompatibilityCheckRequest,
    VirtualICCDReadout,
    VirtualLabPresetsResponse,
    VirtualObserveRequest,
    VirtualObserveResponse,
    VirtualPhysicsMode,
    VirtualPhysicsRequest,
    VirtualReplayVerificationResponse,
    VirtualSpectrumCurves,
    VirtualSynthesizeResponse,
    VirtualTimeResolvedCounts,
    VirtualTransientConditions,
    VirtualTransientDrive,
    VirtualTransientSourcePreview,
    _CachedPhysicsEntry,
    _RawV2,
    _reject_bool_num,
    migrate_legacy_virtual_observe_request,
    migrate_legacy_virtual_physics_request,
)

__all__ = [
    "AdaptInstrumentWindowRequest",
    "ArchivedWorkbenchConfiguration",
    "ArgonChargeInventorySummary",
    "ArN2SourceConditions",
    "BroadbandRadiationSummary",
    "GratingOpticsWindowRequest",
    "KineticsDiagnosticsSummary",
    "M2MaxwellianSourceConditions",
    "SWEEP_AXIS_BY_MODEL",
    "SavedInstrumentConfigSummary",
    "SaveInstrumentConfigRequest",
    "SaveInstrumentConfigResponse",
    "ScientificCompatibilityRequest",
    "ScientificObservationRequest",
    "SourceDerivedGratingOptics",
    "SourceWorkbenchPreset",
    "SweepAxis",
    "VirtualCapabilitiesResponse",
    "VirtualCompatibilityCheckRequest",
    "VirtualICCDReadout",
    "VirtualLabPresetsResponse",
    "VirtualLabService",
    "VirtualObserveRequest",
    "VirtualObserveResponse",
    "VirtualPhysicsMode",
    "VirtualPhysicsRequest",
    "VirtualReplayVerificationResponse",
    "VirtualSpectrumCurves",
    "VirtualSynthesizeResponse",
    "VirtualTimeResolvedCounts",
    "VirtualTransientConditions",
    "VirtualTransientDrive",
    "VirtualTransientSourcePreview",
    "_AIR_NIST_SOURCES",
    "_BOLTZMANN_FIELDS",
    "_CR_WIDTHS",
    "_HARDWARE_PROFILE_REL",
    "_MAX_CACHE_ENTRIES",
    "_N2_CATALOG_REL",
    "_N2_FIELDS",
    "_NM",
    "_NO_BOOL_FLOAT",
    "_PHYSICAL_FIELDS",
    "_SAFE_CONFIG_ID_RE",
    "_SOURCE_MANIFESTS",
    "_CachedPhysicsEntry",
    "_RawV2",
    "_argon_inventory_summary",
    "_bounded_n2_grid",
    "_bounded_n2_grid_from_rep",
    "_broadband_summary_from_result",
    "_entry_identity",
    "_five_part_for_entry",
    "_n2_applicability",
    "_preview_indices",
    "_recover_archived_doppler_temperature",
    "_reject_bool_num",
    "_sha256_spectrum",
    "_spectrum_curves",
    "migrate_legacy_virtual_observe_request",
    "migrate_legacy_virtual_physics_request",
    "virtual_lab_service",
]


class VirtualLabService:
    """Stateful facade coordinating synthesis, observation, caching, and archiving."""

    def __init__(
        self,
        source_root: Path,
        runs_root: Path,
        *,
        m2_repo: M2PublicSourceRepository | None = None,
    ) -> None:
        self.source_root = source_root
        self.runs_root = runs_root
        self.configs_root = runs_root / "virtual_instruments"
        self._artifacts = VirtualLabRunStore(runs_root / "virtual_lab")
        self._lock = RLock()
        self._cache: OrderedDict[str, _CachedPhysicsEntry] = OrderedDict()
        self._archived_source_runs: dict[str, str] = {}
        self._m2_repo = m2_repo or M2PublicSourceRepository.for_project_root(source_root)
        self._transient_engine = TransientArSourceEngine(self._m2_repo)
        self._dispatcher = self._build_dispatcher()

    def _build_dispatcher(self) -> ScientificTaskDispatcher[_CachedPhysicsEntry]:
        dispatcher: ScientificTaskDispatcher[_CachedPhysicsEntry] = ScientificTaskDispatcher()
        dispatcher.register("ar_boltzmann_broadband", self._op_ar_boltzmann_broadband)
        dispatcher.register("m2_cr_steady_maxwellian", self._op_m2_cr_maxwellian)
        dispatcher.register("m2_cr_steady_eedf", self._op_m2_cr_eedf)
        dispatcher.register("n2_sps_hund_b", self._op_n2_sps_hund_b)
        dispatcher.register("n2_sps_triplet_reference", self._op_n2_sps_triplet_reference)
        dispatcher.register("ar_n2_independent_superposition", self._op_ar_n2_superposition)
        dispatcher.register("transient_ar_i_stiff_cr", self._op_transient_ar_i)
        return dispatcher

    @property
    def dispatcher(self) -> ScientificTaskDispatcher[_CachedPhysicsEntry]:
        return self._dispatcher

    def _manifest_path(self, species: str) -> Path:
        return self.source_root / "data" / "manifests" / _SOURCE_MANIFESTS[species]

    def _species_available(self, species: str) -> bool:
        try:
            src = load_nist_line_source(self._manifest_path(species), self.source_root, species)
            return src.snapshot is not None
        except (FileNotFoundError, ValueError, OSError):
            return False

    def _config_file(self, config_id: str, *, create_dir: bool = False) -> Path:
        if not _SAFE_CONFIG_ID_RE.fullmatch(config_id):
            raise SimulatorInvalidRequestError("配置 ID 仅允许字母、数字、点、下划线和连字符")
        try:
            reject_linked_path(self.runs_root)
            reject_linked_path(self.configs_root)
        except ValueError as err:
            raise SimulatorInvalidRequestError("配置根目录不可使用符号链接") from err
        if create_dir:
            try:
                self.configs_root.mkdir(parents=True, exist_ok=True)
            except OSError as err:
                raise SimulatorUnavailableError(
                    f"无法创建仪器配置目录：{sanitize_paths(str(err))}"
                ) from err
        target = self.configs_root / f"{config_id}.json"
        try:
            reject_linked_path(target)
        except ValueError as err:
            raise SimulatorInvalidRequestError("配置路径不可使用符号链接") from err
        if not target.resolve().is_relative_to(self.configs_root.resolve()):
            raise SimulatorInvalidRequestError("配置路径超出受管根目录")
        return target

    def presets(self) -> VirtualLabPresetsResponse:
        hw_candidate = self.source_root / _HARDWARE_PROFILE_REL
        hw_path = hw_candidate if hw_candidate.is_file() else None
        builtins = builtin_virtual_instrument_presets(hardware_profile_yaml=hw_path)
        saved: list[SavedInstrumentConfigSummary] = []
        if self.configs_root.is_dir():
            try:
                reject_linked_path(self.configs_root)
                for path in sorted(self.configs_root.glob("*.json")):
                    try:
                        reject_linked_path(path)
                        cfg = VirtualInstrumentConfig.model_validate_json(
                            path.read_text(encoding="utf-8")
                        )
                        saved.append(
                            SavedInstrumentConfigSummary(
                                config_id=path.stem,
                                label=cfg.label,
                                mode=cfg.mode,
                                kind=cfg.kind,
                                config_sha256=cfg.config_sha256,
                                relative_path=display_path(path),
                            )
                        )
                    except (ValueError, OSError):
                        continue
            except ValueError:
                pass
        m2_available, m2_eedf_available = self._m2_repo.source_availability()
        ar_i_available = self._species_available("Ar I")
        ar_ii_available = self._species_available("Ar II")
        n2_available = (self.source_root / _N2_CATALOG_REL).is_file()
        uv_windows = ((332.0, 383.0), (334.0, 381.0))
        ar_windows = ((740.0, 820.0), (745.0, 815.0))
        workbench = {
            "ar_i": (ar_i_available, ar_windows),
            "ar_i_ar_ii": (ar_i_available and ar_ii_available, ((400.0, 500.0), (405.0, 495.0))),
            "n2_sps": (n2_available, uv_windows),
            "n2_triplet": (n2_available, uv_windows),
            "ar_n2": (n2_available, uv_windows),
            "m2_cr": (m2_available, ar_windows),
            "m2_eedf": (m2_eedf_available, ar_windows),
            "transient_ar_i": (m2_available, ((744.0, 756.0), (748.0, 754.0))),
        }
        return VirtualLabPresetsResponse(
            ar_i_available=ar_i_available,
            ar_ii_available=ar_ii_available,
            m2_available=m2_available,
            m2_eedf_available=m2_eedf_available,
            n2_sps_available=n2_available,
            hardware_profile_available=hw_path is not None,
            builtin_presets=builtins,
            saved_configs=tuple(saved),
            workbench_presets=tuple(
                SourceWorkbenchPreset(
                    preset_id=descriptor.preset_id,
                    available=workbench[descriptor.preset_id][0],
                    source_window_nm=workbench[descriptor.preset_id][1][0],
                    instrument_window_nm=workbench[descriptor.preset_id][1][1],
                    sweep_parameter=SWEEP_AXIS_BY_MODEL.get(descriptor.preset_id),
                    default_instrument_id=(
                        "iccd-gated-v08" if descriptor.temporal_regime == "transient"
                        else "array-standard-v08"
                    ),
                )
                for descriptor in SCIENTIFIC_PRESETS
            ),
        )

    def capabilities(self) -> VirtualCapabilitiesResponse:
        """Return authoritative backend scientific capability registry (G-R2)."""
        return VirtualCapabilitiesResponse()

    def _load_air_nist_snapshot(
        self,
        species: str,
        *,
        require_observed_wavelength: bool = False,
    ) -> tuple[AtomicSnapshot, str, str]:
        """Load and SHA-256 verify the local 200-1100 nm AIR NIST ASD export."""
        manifest_rel, raw_rel = _AIR_NIST_SOURCES[species]
        manifest_path = self.source_root / manifest_rel
        raw_path = self.source_root / raw_rel
        if not manifest_path.is_file() or not raw_path.is_file():
            raise FileNotFoundError(f"missing {species} AIR NIST manifest or raw export")
        manifest_data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest_data, dict):
            raise ValueError(f"invalid {species} NIST manifest")
        expected_sha = str(manifest_data.get("sha256", "")).strip()
        actual_sha = file_sha256(raw_path)
        if expected_sha and not expected_sha.startswith("sha256:"):
            expected_sha = f"sha256:{expected_sha}"
        if expected_sha and actual_sha != expected_sha:
            raise ValueError(f"{species} raw NIST export SHA-256 mismatch")
        access_raw = manifest_data.get("access_date")
        access_dt = (
            access_raw
            if isinstance(access_raw, date)
            else date.fromisoformat(str(access_raw or "2026-12-07"))
        )
        source_version = str(manifest_data.get("source_version", "5.12"))
        snapshot = snapshot_from_nist_asd_tsv(
            raw_path,
            wavelength_min_nm=200.0,
            wavelength_max_nm=1100.0,
            access_date=access_dt,
            source_version=source_version,
            require_observed_wavelength=require_observed_wavelength,
            expected_sha256=expected_sha or None,
            species=species,
        )
        return snapshot, file_sha256(manifest_path), actual_sha

    def build_preset_spec(self, template_id: PresetTemplateId) -> ScientificModelSpec:
        """Authoritative preset template factory returning a validated ScientificModelSpec."""
        if template_id not in PRESET_TEMPLATE_BY_ID:
            raise SimulatorInvalidRequestError(f"未知的科研预设模板：{template_id}")
        return build_preset_scientific_spec(template_id)

    def check_spec_compatibility(
        self, req: ScientificCompatibilityRequest, *, replaying_archive: bool = False,
    ) -> DomainIntersectionResult:
        """Authoritative V0.9.1 pre-flight domain intersection directly from ScientificModelSpec."""
        instrument = req.instrument if req.instrument_enabled else None
        numerical = req.numerical_options or NumericalSynthesisOptions()
        spec = ScientificSynthesisRequest(
            scientific_spec=req.scientific_spec, numerical_options=numerical,
        ).effective_spec()
        return evaluate_scientific_compatibility(
            spec,
            instrument,
            numerical_options=req.numerical_options,
            replaying_archive=replaying_archive,
        )

    def check_compatibility(
        self, req: VirtualCompatibilityCheckRequest
    ) -> DomainIntersectionResult:
        """Legacy compatibility check delegating to authoritative check_spec_compatibility."""
        return self.check_spec_compatibility(
            ScientificCompatibilityRequest(
                scientific_spec=req.physics.resolve_scientific_spec(),
                instrument_enabled=req.instrument_enabled,
                instrument=req.instrument,
            )
        )

    def synthesize_steady_source(
        self, request: VirtualPhysicsRequest,
    ) -> tuple[SpectrumV2, dict[str, str]]:
        """Execute the same instrument-free source transaction used by the single-run route."""
        migrated = migrate_legacy_virtual_physics_request(request)
        return self.synthesize_steady_spec(migrated.effective_spec(), migrated.numerical_options)

    def synthesize_steady_spec(
        self,
        spec: ScientificModelSpec,
        numerical: NumericalSynthesisOptions | None = None,
    ) -> tuple[SpectrumV2, dict[str, str]]:
        """Execute steady-state instrument-free synthesis directly from ScientificModelSpec."""
        if spec.temporal_regime != "steady_state":
            raise SimulatorInvalidRequestError("a steady batch requires a steady-state source")
        request = ScientificSynthesisRequest(
            scientific_spec=spec, numerical_options=numerical or NumericalSynthesisOptions(),
        )
        entry = self._synthesize_spec_entry(request.effective_spec(), request.numerical_options)
        return entry.emergent, entry.source_sha256_by_role or {}

    def _synthesize_entry(self, req: VirtualPhysicsRequest) -> _CachedPhysicsEntry:
        migrated = migrate_legacy_virtual_physics_request(req)
        return self._synthesize_spec_entry(
            migrated.effective_spec(), migrated.numerical_options, legacy_request=req,
        )

    def _synthesize_spec_entry(
        self,
        spec: ScientificModelSpec,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        try:
            return self._dispatcher.dispatch(
                spec,
                numerical,
                numerical_options=numerical,
                legacy_request=legacy_request,
            )
        except ScientificModelValidationError as err:
            raise SimulatorInvalidRequestError(str(err)) from err

    def _op_ar_n2_superposition(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        return _synth._op_ar_n2_superposition(self, ctx, numerical, legacy_request=legacy_request)

    def _op_transient_ar_i(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        return _synth._op_transient_ar_i(self, ctx, numerical, legacy_request=legacy_request)

    def _op_m2_cr_maxwellian(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        return _synth._op_m2_cr_maxwellian(self, ctx, numerical, legacy_request=legacy_request)

    def _op_m2_cr_eedf(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        return _synth._op_m2_cr_eedf(self, ctx, numerical, legacy_request=legacy_request)

    def _finalize_m2_steady_entry(
        self,
        spec: ScientificModelSpec,
        numerical: NumericalSynthesisOptions,
        conditions: M2MaxwellianSourceConditions | M2EEDFCRRequest,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        return _synth._finalize_m2_steady_entry(
            self, spec, numerical, conditions, legacy_request=legacy_request
        )

    def _op_n2_sps_hund_b(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        return _synth._op_n2_sps_hund_b(self, ctx, numerical, legacy_request=legacy_request)

    def _op_n2_sps_triplet_reference(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        return _synth._op_n2_sps_triplet_reference(
            self, ctx, numerical, legacy_request=legacy_request
        )

    def _op_ar_boltzmann_broadband(
        self,
        ctx: ValidatedModelContext,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        return _synth._op_ar_boltzmann_broadband(
            self, ctx, numerical, legacy_request=legacy_request
        )

    def _synthesize_transient_spec_entry(
        self,
        spec: ScientificModelSpec,
        numerical: NumericalSynthesisOptions,
        *,
        legacy_request: VirtualPhysicsRequest | None = None,
    ) -> _CachedPhysicsEntry:
        return _synth._synthesize_transient_spec_entry(
            self, spec, numerical, legacy_request=legacy_request
        )

    def _put_cache(self, entry: _CachedPhysicsEntry) -> None:
        with self._lock:
            self._cache[entry.cache_id] = entry
            self._cache.move_to_end(entry.cache_id)
            while len(self._cache) > _MAX_CACHE_ENTRIES:
                self._cache.popitem(last=False)

    def _get_cache(self, cache_id: str) -> _CachedPhysicsEntry | None:
        if not RUN_ID_PATTERN.fullmatch(cache_id):
            raise SimulatorInvalidRequestError("physics_cache_id 必须为 12 位十六进制")
        with self._lock:
            entry = self._cache.get(cache_id)
            if entry is not None:
                self._cache.move_to_end(cache_id)
            return entry

    def _build_synthesize_response(
        self,
        entry: _CachedPhysicsEntry,
        *,
        save_artifacts: bool,
        submitted_payload: dict[str, object],
    ) -> VirtualSynthesizeResponse:
        return _synth._build_synthesize_response(
            self, entry, save_artifacts=save_artifacts, submitted_payload=submitted_payload
        )

    def synthesize_spec(self, req: ScientificSynthesisRequest) -> VirtualSynthesizeResponse:
        """Authoritative V0.9.1 source synthesis directly from ScientificModelSpec."""
        spec = req.effective_spec()
        entry = self._synthesize_spec_entry(spec, req.numerical_options)
        self._put_cache(entry)
        normalized_req = ScientificSynthesisRequest(
            scientific_spec=spec,
            numerical_options=req.numerical_options,
            persistence_options=PersistenceOptions(save_artifacts=False),
        )
        return self._build_synthesize_response(
            entry,
            save_artifacts=req.persistence_options.save_artifacts,
            submitted_payload={
                "run_mode": "pure_physical_source",
                "schema_version": "v091_scientific_synthesis_request",
                "scientific_synthesis_request": normalized_req.model_dump(mode="json"),
            },
        )

    def synthesize(self, req: VirtualPhysicsRequest) -> VirtualSynthesizeResponse:
        """Legacy flat-request synthesis wrapper delegating to the authoritative engine."""
        entry = self._synthesize_entry(req)
        self._put_cache(entry)
        return self._build_synthesize_response(
            entry,
            save_artifacts=req.save_artifacts,
            submitted_payload={
                "run_mode": "pure_physical_source",
                "physics": {
                    **req.model_dump(mode="json"),
                    "save_artifacts": False,
                },
            },
        )

    def archived_configuration(self, run_id: str) -> ArchivedWorkbenchConfiguration:
        return _arch.archived_configuration(self, run_id)

    def replay_run(self, run_id: str) -> VirtualReplayVerificationResponse:
        return _arch.replay_run(self, run_id)

    def _verify_parent_source_run(
        self,
        parent_run_id: str,
        *,
        entry: _CachedPhysicsEntry,
        identity: VirtualSourceIdentity,
        five_part: FivePartRunIdentity,
    ) -> str:
        """Verify parent_run_id points to an intact, matching physical source run (V0.9.2 C04)."""
        if not RUN_ID_PATTERN.fullmatch(parent_run_id):
            raise SimulatorInvalidRequestError("parent_run_id 必须为系统签发的 12 位十六进制")
        try:
            manifest_path = self._artifacts.artifact(parent_run_id, "manifest.json")
            self._artifacts.artifact(parent_run_id, "result.json")
        except SimulatorNotFoundError as err:
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 不存在或缺少完整归档，拒绝绑定血缘"
            ) from err
        try:
            manifest = json.loads(manifest_path.read_bytes())
        except (OSError, ValueError) as err:
            raise SimulatorUnavailableError(
                f"父运行 {parent_run_id} 清单损坏，拒绝绑定血缘"
            ) from err
        if not isinstance(manifest, dict):
            raise SimulatorUnavailableError(f"父运行 {parent_run_id} 清单结构无效")
        artifacts_list = manifest.get("artifacts")
        if isinstance(artifacts_list, list) and any(
            isinstance(item, dict) and item.get("path") == "transient-spectra.npz"
            for item in artifacts_list
        ):
            try:
                self._artifacts.artifact(parent_run_id, "transient-spectra.npz")
            except SimulatorNotFoundError as err:
                raise SimulatorInvalidRequestError(
                    f"父运行 {parent_run_id} 缺少瞬态谱归档文件，拒绝绑定血缘"
                ) from err
        if (
            manifest.get("run_mode") != "pure_physical_source"
            or manifest.get("run_kind", "source") != "source"
        ):
            kind = manifest.get("run_kind")
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 不是纯物理源谱运行（run_kind={kind!r}），"
                "禁止作为观测父运行"
            )
        if manifest.get("execution_status", "completed") != "completed":
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 未处于 completed 状态，禁止绑定血缘"
            )
        parent_identities = manifest.get("identities")
        if not isinstance(parent_identities, dict):
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 缺少科学身份摘要，拒绝绑定血缘"
            )
        if parent_identities.get("spectrum_sha256") != entry.spectrum_sha256:
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 的源谱哈希与当前观测源谱不一致，拒绝绑定血缘"
            )
        if (
            parent_identities.get("physical_state_sha256") != identity.physical_state_sha256
            or parent_identities.get("spectral_representation_sha256")
            != identity.spectral_representation_sha256
        ):
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 的物理状态或谱表达身份与当前观测不一致，拒绝绑定血缘"
            )
        parent_fp = parent_identities.get("five_part_identity")
        if not isinstance(parent_fp, dict):
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 缺少五元运行身份，拒绝绑定血缘"
            )
        if parent_fp.get("instrument_observation_sha256") is not None:
            raise SimulatorInvalidRequestError(
                f"父运行 {parent_run_id} 包含仪器观测指纹，非纯物理源谱运行"
            )
        current_fp = five_part.model_dump(mode="json")
        for key in (
            "state_space_sha256",
            "kinetics_state_sha256",
            "radiation_model_sha256",
            "numerical_representation_sha256",
        ):
            if parent_fp.get(key) != current_fp.get(key):
                raise SimulatorInvalidRequestError(
                    f"父运行 {parent_run_id} 的五元身份字段 {key} 与当前观测不匹配，拒绝绑定血缘"
                )
        return parent_run_id

    def _observe_with_entry(
        self,
        entry: _CachedPhysicsEntry,
        *,
        kinetics_recomputed: bool,
        instrument_enabled: bool,
        instrument: VirtualInstrumentConfig | None,
        random_seed: int | None,
        save_artifacts: bool,
        submitted_payload_builder: Callable[[VirtualInstrumentConfig], dict[str, object]],
        parent_run_id: str | None = None,
        replaying_archive: bool = False,
    ) -> VirtualObserveResponse:
        spec = entry.resolved_spec()
        wl_src = entry.emergent.wavelength_m
        src_lo_nm = float(wl_src[0]) / _NM
        src_hi_nm = float(wl_src[-1]) / _NM

        if not instrument_enabled or instrument is None:
            cfg = VirtualInstrumentConfig(
                config_id="ideal-physical-off",
                label="无仪器（纯物理本征/出射谱）",
                mode="ideal",
                kind="ideal_spectrum",
                wavelength_medium=entry.emergent.grid.wavelength_medium,
                band_min_nm=src_lo_nm,
                band_max_nm=src_hi_nm,
                n_channels=min(int(wl_src.size), 2048),
            )
            enabled = False
        else:
            cfg = instrument
            enabled = cfg.kind != "ideal_spectrum"

        if enabled:
            compat = evaluate_scientific_compatibility(
                spec, cfg, numerical_options=entry.numerical_options,
                replaying_archive=replaying_archive,
            )
            if not compat.compatible:
                raise SimulatorInvalidRequestError("；".join(compat.rejection_reasons))

        try:
            if entry.transient_source is not None and enabled:
                obs = self._observe_transient(entry, cfg, random_seed=random_seed)
            else:
                obs = observe_steady_spectrum_with_virtual_instrument(
                    entry.emergent, cfg, random_seed=random_seed
                )
        except (ValueError, ScanAcquisitionBlockedError) as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

        obs_ax = obs.observation_axis_m
        obs_exp = obs.expected_observation
        obs_smp = obs.sampled_observation
        unit = obs.observation_unit
        time_resolved = None
        gate_mean = None
        iccd_readout = None
        sampled_unit = unit if obs_smp is not None else None
        convolved = obs.convolved_spectral_density
        if (scan := obs.native_transient_sr430) is not None:
            obs_exp = scan.expected_total_counts
            obs_smp = None if obs_smp is None else obs_smp.sum(axis=1)
            unit = "counts (sum over native time bins per setpoint)"
            sampled_unit = unit if obs_smp is not None else None
            time_resolved = VirtualTimeResolvedCounts(
                time_bin_edges_s=scan.time_bin_edges_s.tolist(),
                time_bin_centers_s=(
                    0.5 * (scan.time_bin_edges_s[:-1] + scan.time_bin_edges_s[1:])
                ).tolist(),
                bin_live_time_s=scan.bin_live_time_s.tolist(),
                expected_counts_by_wavelength_and_bin=scan.expected_counts_per_bin.tolist(),
                sampled_counts_by_wavelength_and_bin=(
                    None if scan.sampled_counts_per_bin is None
                    else scan.sampled_counts_per_bin.tolist()
                ),
                peak_instantaneous_rate_counts_s=scan.peak_instantaneous_rate_counts_s.tolist(),
                trigger_delay_s=scan.trigger_delay_s,
                trigger_jitter_std_s=scan.trigger_jitter_std_s,
            )
        elif (iccd := obs.iccd_readout) is not None:
            gate_mean = _spectrum_curves(
                obs.source_wavelength_m, obs.emergent_spectral_density,
                obs.emergent_spectral_density, convolved=convolved,
            )
            convolved = None
            unit = "linear counts (ICCD gain-amplified expectation)"
            sampled_unit = "ADC-quantized counts (full-well scale)" if obs_smp is not None else None
            assert obs.temporal_quadrature_panel_count is not None
            assert obs.temporal_quadrature_relative_error_estimate is not None
            iccd_readout = VirtualICCDReadout(
                expected_primary_photoelectrons=iccd.expected_primary_photoelectrons.tolist(),
                linear_variance_counts2=iccd.linear_variance_counts2.tolist(),
                expected_full_well_mask=iccd.expected_full_well_mask.tolist(),
                sampled_saturated_mask=(
                    None if iccd.sampled_readout is None
                    else iccd.sampled_readout.saturated_mask.tolist()
                ),
                gate_integration_panels=obs.temporal_quadrature_panel_count,
                gate_integration_relative_error_estimate=obs.temporal_quadrature_relative_error_estimate,
            )

        # Preview only the dense ideal axis. Instrument channels and time bins are native data.
        if not enabled and obs_ax.size > 2048:
            o_idx = _preview_indices(int(obs_ax.size), obs_exp)
            obs_ax = obs_ax[o_idx]
            obs_exp = obs_exp[o_idx]
            if obs_smp is not None:
                obs_smp = obs_smp[o_idx]

        hund_n2 = spec.radiation_structure.molecular_coupling == "hund_case_b_spin_summed"
        identity = _entry_identity(entry)
        full_observation_arrays = observation_arrays(obs)
        bound_observation = observation_identity(
            identity, config_sha256=cfg.config_sha256, seed=random_seed,
            observation=obs, arrays=full_observation_arrays,
        )
        five_part = _five_part_for_entry(
            entry,
            code_sha256=identity.code_sha256,
            observation_sha256=bound_observation if enabled else None,
        )
        phys_bounds_nm = (
            (
                float(obs.physical_integration_bounds_m[0]) / _NM,
                float(obs.physical_integration_bounds_m[1]) / _NM,
            )
            if obs.physical_integration_bounds_m is not None
            else (float(wl_src[0]) / _NM, float(wl_src[-1]) / _NM)
        )
        ledger = build_spectral_domain_ledger(
            spec,
            physical_integration_nm=phys_bounds_nm,
            instrument=cfg if enabled else None,
            detector_axis_nm=(
                (float(obs.observation_axis_m[0]) / _NM, float(obs.observation_axis_m[-1]) / _NM)
                if enabled and obs.observation_axis_m.size > 0
                else None
            ),
        )
        response = VirtualObserveResponse(
            physics_cache_id=entry.cache_id,
            kinetics_recomputed=kinetics_recomputed,
            species_mode=entry.species_mode,
            wavelength_medium=entry.emergent.grid.wavelength_medium.value,
            spectrum_sha256=entry.spectrum_sha256,
            source_identity=identity, observation_sha256=bound_observation,
            instrument_enabled=enabled,
            config_id=cfg.config_id,
            config_sha256=cfg.config_sha256,
            mode=cfg.mode,
            kind=cfg.kind,
            capability_level=obs.output_capability,
            calibrated_absolute_counts=obs.calibrated_absolute_counts,
            simulation_assumption_only=obs.simulation_assumption_only,
            degradation_reasons=obs.degradation_reasons,
            assumption_parameters=obs.capability.assumption_parameters,
            provenance_summary=obs.capability.provenance_summary,
            parameter_roles=obs.capability.parameter_roles,
            scientific_scope=entry.scientific_scope,
            review_status=entry.review_status,
            source_sha256_by_role=entry.source_sha256_by_role or {},
            missing_physics=entry.missing_physics, transient_source=entry.transient_preview,
            coupling_regime=entry.coupling_regime, n2_coupling_model=entry.n2_coupling_model,
            time_resolved_counts=time_resolved, gate_mean_spectrum=gate_mean,
            iccd_readout=iccd_readout,
            applicability_notes=_n2_applicability(cfg, obs.output_capability) if hund_n2 else (),
            line_counts=entry.line_counts,
            spectrum=_spectrum_curves(
                wl_src, entry.intrinsic.spectral_density, entry.emergent.spectral_density,
                convolved=convolved, species=entry.species_spectra,
            ),
            observation_axis_nm=(obs_ax / _NM).tolist(),
            observation_unit=unit,
            sampled_observation_unit=sampled_unit,
            expected_observation=obs_exp.tolist(),
            sampled_observation=(None if obs_smp is None else obs_smp.tolist()),
            photon_energy_convention=entry.emergent.grid.photon_energy_convention.value,
            five_part_identity=five_part,
            domain_ledger=ledger,
            resolved_scientific_spec=spec.model_dump(mode="json"),
            broadband_summary=entry.broadband_summary,
            composition_inventory=entry.composition_inventory,
            kinetics_diagnostics=entry.kinetics_diagnostics,
        )
        with self._lock:
            candidate_parent_run_id = parent_run_id or self._archived_source_runs.get(
                entry.cache_id
            )
        resolved_parent_run_id: str | None = None
        if candidate_parent_run_id is not None:
            resolved_parent_run_id = self._verify_parent_source_run(
                candidate_parent_run_id,
                entry=entry,
                identity=identity,
                five_part=five_part,
            )
        if not save_artifacts:
            return response.model_copy(update={"parent_run_id": resolved_parent_run_id})

        spectra = {"intrinsic": entry.intrinsic, "emergent": entry.emergent,
                   **(entry.species_spectra or {})}
        source_preview = entry.transient_preview
        transient_spectra = None
        if source_preview is not None and (transient := entry.transient_source) is not None:
            try:
                transient_spectra = transient_spectral_arrays(
                    transient.solution, transient.atomic, entry.emergent,
                    snapshot_s=source_preview.spectrum_time_s,
                    gaussian_sigma_m=float(spec.radiation_structure.gaussian_sigma_m or 20.0e-12),
                    lorentz_hwhm_m=float(spec.radiation_structure.lorentz_hwhm_m or 0.0),
                )
            except ValueError as error:
                raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error
        scope = {
            "scientific_scope": entry.scientific_scope, "missing_physics": entry.missing_physics,
            "review_status": entry.review_status,
            "applicability_notes": response.applicability_notes,
            "coupling_regime": entry.coupling_regime, "n2_coupling_model": entry.n2_coupling_model,
            "simulation_assumption_only": True, "experimental_validation": False,
        }
        identities = {
            **identity.model_dump(mode="json"),
            "five_part_identity": five_part.model_dump(mode="json"),
            "domain_ledger": ledger.model_dump(mode="json"),
            "photon_energy_convention": entry.emergent.grid.photon_energy_convention.value,
            "observation_sha256": bound_observation,
            "instrument_config_sha256": cfg.config_sha256, "spectrum_sha256": entry.spectrum_sha256,
        }
        run_id, artifacts = self._artifacts.write(
            submitted=submitted_payload_builder(cfg),
            result={
                "identities": identities,
                "wavelength_medium": entry.emergent.grid.wavelength_medium.value,
                "resolved_scientific_spec": spec.model_dump(mode="json"),
                "broadband_summary": (
                    None
                    if entry.broadband_summary is None
                    else entry.broadband_summary.model_dump(mode="json")
                ),
                "composition_inventory": (
                    None
                    if entry.composition_inventory is None
                    else entry.composition_inventory.model_dump(mode="json")
                ),
                "kinetics_diagnostics": (
                    None
                    if entry.kinetics_diagnostics is None
                    else entry.kinetics_diagnostics.model_dump(mode="json")
                ),
                "spectra": {name: spectrum_record(s) for name, s in spectra.items()},
                "transient_source": (
                    None if source_preview is None else source_preview.model_dump(mode="json")
                ),
                "transient_spectra": None if transient_spectra is None else {
                    "order": ["time_s", "wavelength_m"], "transfer": "optically_thin",
                    "artifact": "transient-spectra.npz",
                },
                "observation": {
                    "observation_unit": (
                        response.observation_unit if scan is None else obs.observation_unit
                    ),
                    "sampled_unit": (
                        obs.observation_unit
                        if scan is not None and obs.sampled_observation is not None
                        else response.sampled_observation_unit
                    ),
                    "temporal_regime": obs.temporal_regime, "capability": obs.output_capability,
                    "wavelength_medium": obs.wavelength_medium,
                    "temporal_quadrature_panel_count": obs.temporal_quadrature_panel_count,
                    "temporal_quadrature_relative_error_estimate": (
                        obs.temporal_quadrature_relative_error_estimate
                    ),
                    "arrays": {
                        name: array.tolist() for name, array in full_observation_arrays.items()
                    },
                },
                "scientific_scope": scope,
            },
            manifest={
                "unified_manifest_schema": UNIFIED_RUN_MANIFEST_SCHEMA,
                "task_id": "SPEC_OBSERVE",
                "run_kind": "observation",
                "parent_run_id": resolved_parent_run_id,
                "execution_status": "completed",
                "identities": identities, "sources": entry.source_sha256_by_role or {},
                "wavelength_medium": entry.emergent.grid.wavelength_medium.value,
                "science": scope, "instrument_configuration": cfg.model_dump(mode="json"),
            },
            transient_spectra=transient_spectra,
        )
        return response.model_copy(
            update={
                "run_id": run_id,
                "parent_run_id": resolved_parent_run_id,
                "artifacts": artifacts,
            }
        )

    def observe_spec(
        self, req: ScientificObservationRequest, *, replaying_archive: bool = False,
    ) -> VirtualObserveResponse:
        """Authoritative V0.9.1 observation directly from ScientificModelSpec or cache."""
        entry: _CachedPhysicsEntry | None = None
        kinetics_recomputed = False
        req_spec = req.effective_spec()
        if req.physics_cache_id is not None:
            entry = self._get_cache(req.physics_cache_id)
            if (
                entry is not None
                and req_spec is not None
                and (
                    entry.resolved_spec() != req_spec
                    or entry.numerical_options != req.numerical_options
                )
            ):
                raise SimulatorInvalidRequestError(
                    "物理输入与缓存不一致，请重新合成物理源谱"
                )
            if entry is not None and req_spec is None:
                supplied_options = req.numerical_options.model_dump(exclude_unset=True)
                if entry.numerical_options.model_dump(include=set(supplied_options)) != (
                    supplied_options
                ):
                    raise SimulatorInvalidRequestError(
                        "数值选项与缓存不一致，请重新合成物理源谱"
                    )
            if entry is None and (req.require_cached or req_spec is None):
                raise SimulatorNotFoundError(
                    "未找到对应的物理源谱缓存，请重新点击合成物理源谱或附带 "
                    "scientific_spec 参数"
                )
        if entry is None:
            assert req_spec is not None
            entry = self._synthesize_spec_entry(req_spec, req.numerical_options)
            self._put_cache(entry)
            kinetics_recomputed = True

        normalized_synth = ScientificSynthesisRequest(
            scientific_spec=entry.resolved_spec(),
            numerical_options=entry.numerical_options,
            persistence_options=PersistenceOptions(save_artifacts=False),
        )
        return self._observe_with_entry(
            entry,
            kinetics_recomputed=kinetics_recomputed,
            instrument_enabled=req.instrument_enabled,
            instrument=req.instrument,
            random_seed=req.random_seed,
            save_artifacts=req.persistence_options.save_artifacts,
            parent_run_id=req.parent_run_id,
            replaying_archive=replaying_archive,
            submitted_payload_builder=lambda cfg: {
                "schema_version": "v091_scientific_observation_request",
                "scientific_synthesis_request": normalized_synth.model_dump(mode="json"),
                "instrument_enabled": req.instrument_enabled and req.instrument is not None,
                "instrument": cfg.model_dump(mode="json"),
                "random_seed": req.random_seed,
            },
        )

    def observe(
        self, req: VirtualObserveRequest, *, replaying_archive: bool = False,
    ) -> VirtualObserveResponse:
        """Legacy flat-request observation wrapper delegating to the authoritative engine."""
        entry: _CachedPhysicsEntry | None = None
        kinetics_recomputed = False
        if req.physics_cache_id is not None:
            entry = self._get_cache(req.physics_cache_id)
            if entry is not None and req.physics is not None:
                if entry.request is not None:
                    cached_cmp = entry.request.model_copy(update={"save_artifacts": False})
                    req_cmp = req.physics.model_copy(update={"save_artifacts": False})
                    if cached_cmp != req_cmp:
                        raise SimulatorInvalidRequestError(
                            "物理输入与缓存不一致，请重新合成物理源谱"
                        )
                else:
                    migrated = migrate_legacy_virtual_physics_request(req.physics)
                    if (
                        entry.resolved_spec() != migrated.effective_spec()
                        or entry.numerical_options != migrated.numerical_options
                    ):
                        raise SimulatorInvalidRequestError(
                            "物理输入与缓存不一致，请重新合成物理源谱"
                        )
            if entry is None and (req.require_cached or req.physics is None):
                raise SimulatorNotFoundError(
                    "未找到对应的物理源谱缓存，请重新点击合成物理源谱或附带 physics 参数"
                )
        if entry is None:
            assert req.physics is not None
            entry = self._synthesize_entry(req.physics)
            self._put_cache(entry)
            kinetics_recomputed = True

        def _build_legacy_payload(cfg: VirtualInstrumentConfig) -> dict[str, object]:
            if entry.request is not None:
                return {
                    "physics": entry.request.model_dump(mode="json"),
                    "instrument_enabled": req.instrument_enabled and req.instrument is not None,
                    "instrument": cfg.model_dump(mode="json"),
                    "random_seed": req.random_seed,
                }
            normalized_synth = ScientificSynthesisRequest(
                scientific_spec=entry.resolved_spec(),
                numerical_options=entry.numerical_options,
                persistence_options=PersistenceOptions(save_artifacts=False),
            )
            return {
                "schema_version": "v091_scientific_observation_request",
                "scientific_synthesis_request": normalized_synth.model_dump(mode="json"),
                "instrument_enabled": req.instrument_enabled and req.instrument is not None,
                "instrument": cfg.model_dump(mode="json"),
                "random_seed": req.random_seed,
            }

        return self._observe_with_entry(
            entry,
            replaying_archive=replaying_archive,
            kinetics_recomputed=kinetics_recomputed,
            instrument_enabled=req.instrument_enabled,
            instrument=req.instrument,
            random_seed=req.random_seed,
            save_artifacts=req.save_artifacts,
            submitted_payload_builder=_build_legacy_payload,
        )

    @property
    def archive_root(self) -> Path:
        return self._artifacts.root

    def artifact(self, run_id: str, name: str) -> Path:
        return self._artifacts.artifact(run_id, name)

    def _observe_transient(
        self, entry: _CachedPhysicsEntry, config: VirtualInstrumentConfig, *,
        random_seed: int | None,
    ) -> VirtualObservationResult:
        source = entry.transient_source
        assert source is not None
        spec = entry.resolved_spec()
        if config.wavelength_medium != entry.emergent.grid.wavelength_medium:
            raise ValueError("瞬态工作台仪器与源谱必须使用相同的波长介质")
        return observe_transient_solution_with_virtual_instrument(
            source.solution, source.atomic, line_of_sight_m=source.solution.line_of_sight_m,
            config=config,
            intrinsic_gaussian_sigma_m=float(spec.radiation_structure.gaussian_sigma_m or 20.0e-12),
            intrinsic_lorentz_hwhm_m=float(spec.radiation_structure.lorentz_hwhm_m or 0.0),
            photon_energy_convention=entry.emergent.grid.photon_energy_convention,
            random_seed=random_seed,
        )

    def derive_optics(self, optics: GratingOpticsSpec) -> DerivedGratingOptics:
        try:
            return derive_grating_spectrometer_parameters(optics)
        except ValueError as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

    def save_config(
        self, request: SaveInstrumentConfigRequest,
    ) -> SaveInstrumentConfigResponse:
        return _arch.save_config(self, request)

    def load_config(self, config_id: str) -> SaveInstrumentConfigResponse:
        return _arch.load_config(self, config_id)


virtual_lab_service = VirtualLabService(PROJECT_ROOT, RUNS_ROOT)
