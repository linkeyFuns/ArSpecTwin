# ruff: noqa: E501
"""Explicit research-only CR spectrum orchestration shared by CLI and workbench."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Any, Literal, TypedDict

import numpy as np
from pydantic import Field, FiniteFloat, model_validator

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.instrument.general import (
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
)
from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance
from arspectwin.kinetics.rate_evaluation import MCELROY_TEMPERATURE_POLICY
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.cr_metrics import DEFAULT_LOS_M, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    condition_identity,
    get_asset_entry,
    get_model_entry,
    load_data_manifest,
    load_registry,
    match_condition,
    model_state_roles,
    resolve_model_asset,
    verify_model_dataset,
)
from arspectwin.spectra.cr_observables import KEY_LINES, thin_line_radiances
from arspectwin.spectra.lines import line_centers_for_medium, voigt_profile

DEFAULT_CR_MODEL_ID = "crv12_306state"
M10_MODEL_ID = "crv13_m10_explicit_560"
MCELROY45_MODEL_ID = "crv13_mcelroy45_explicit_560"
MCELROY250_INTERNAL_MODEL_ID = "crv13_mcelroy250_internal_ar2"
MCELROY_MODEL_IDS = (MCELROY45_MODEL_ID, MCELROY250_INTERNAL_MODEL_ID)
MCELROY_NODES_WARNING = (
    "McElroy 碰撞速率仅接受 1–4.5 eV、间隔 0.25 eV 的表节点。"
    "其余过程沿用各自的速率表求值规则。"
)
Positive = Annotated[float, Field(gt=0, allow_inf_nan=False, strict=True)]
DEFAULT_SUPPORTED_MODES = ["fixed_ne", "quasineutral"]


class _Condition(TypedDict):
    mode: str
    te_eV: float
    ne_m3: float | None
    total_ar_m3: float


class CRResearchRequest(StrictModel):
    """Electron conditions in eV and m⁻³, wavelength parameters in vacuum nm."""

    model_id: str = Field(min_length=1)
    mode: Literal["fixed_ne", "quasineutral"] = "fixed_ne"
    te_eV: Positive = 2.0
    ne_m3: Positive | None = None
    total_ar_m3: Positive = 1e18
    los_m: Positive = DEFAULT_LOS_M
    min_nm: Annotated[float, Field(ge=200, le=1100)] = 300.0
    max_nm: Annotated[float, Field(ge=200, le=1100)] = 900.0
    gaussian_sigma_nm: Annotated[float, Field(ge=0.01, le=2.0)] = 0.05
    instrument_fwhm_nm: Annotated[float, Field(ge=0.01, le=10.0)] = 0.2
    exposure_s: Positive = 0.01
    conversion_counts_m2_sr_per_joule: Positive = 1e3
    pixel_count: Annotated[int, Field(ge=2, le=4096, strict=True)] = 2048
    include_lines: bool = True

    @model_validator(mode="after")
    def check_conditions(self) -> CRResearchRequest:
        if (self.mode == "fixed_ne") != (self.ne_m3 is not None):
            raise ValueError("fixed_ne requires ne_m3; quasineutral derives ne_m3")
        if self.max_nm <= self.min_nm:
            raise ValueError("max_nm must be greater than min_nm")
        if self.grid_intervals > 300_000:
            raise ValueError("wavelength grid exceeds 300000 intervals; narrow the band")
        return self

    @property
    def grid_intervals(self) -> int:
        step = min(self.gaussian_sigma_nm / 4, self.instrument_fwhm_nm / 8)
        return max(2, int(np.ceil((self.max_nm - self.min_nm) / step)))


class CRResearchLine(StrictModel):
    transition_id: str
    upper_level_id: str
    lower_level_id: str
    wavelength_nm: float
    wavelength_medium: WavelengthMedium
    einstein_a_s: float
    radiance_W_m2_sr: FiniteFloat



class CRResearchKeyLine(StrictModel):
    name: str
    transition_id: str
    wavelength_nm: float | None
    radiance_W_m2_sr: FiniteFloat | None
    status: str


class CRResearchMainLine(StrictModel):
    transition_id: str
    upper_level_id: str
    lower_level_id: str
    wavelength_nm: float
    wavelength_medium: WavelengthMedium
    radiance_W_m2_sr: FiniteFloat


class CRResearchModelInfo(StrictModel):
    model_id: str
    version_label: str
    role: str
    scientific_meaning: str
    dataset_sha256: str
    level_count: int | None
    process_count: int | None = None
    ar1_level_count: int | None
    research_only: bool
    production_admission: bool
    asset_id: str | None
    availability: Literal["available", "missing", "hash_mismatch", "manifest_mismatch"]
    availability_detail: str
    resolution_mode: str | None
    license_access: str
    source_summary: str | None
    evidence_summary: str | None
    evidence_status: str
    temperature_domain_eV: list[float] | None
    temperature_bounds_eV: list[float] | None
    temperature_nodes_eV: list[float] | None
    supported_modes: list[str]
    scientific_warnings: list[str]
    applicability_basis: str | None
    model_scope: str
    derived_from_model_id: str | None


class CRResearchModelCatalog(StrictModel):
    default_model_id: str
    models: list[CRResearchModelInfo]
    research_only: Literal[True] = True
    production_admission: Literal[False] = False


def default_research_model_id(registry_path: Path | None = None) -> str:
    registry = load_registry(registry_path)
    current = [
        str(entry["model_id"])
        for entry in registry.get("models", [])
        if entry.get("role") == "current_research_candidate" and entry.get("model_id")
    ]
    return current[0] if current else DEFAULT_CR_MODEL_ID


def _evidence_temperature_domain(entry: dict[str, Any]) -> list[float] | None:
    explicit = entry.get("temperature_domain_eV")
    if isinstance(explicit, (list, tuple)) and len(explicit) == 2:
        return [float(explicit[0]), float(explicit[1])]
    applicability = entry.get("applicability")
    if isinstance(applicability, dict):
        bounds = applicability.get("temperature_eV") or applicability.get("temperature_K")
        if isinstance(bounds, (list, tuple)) and len(bounds) == 2:
            return [float(bounds[0]), float(bounds[1])]
    evidence_rel = entry.get("evidence_summary")
    if not evidence_rel:
        return None
    evidence_path = ROOT / str(evidence_rel)
    if not evidence_path.is_file():
        return None
    try:
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    rows = evidence.get("domain_rows") or evidence.get("convergence_rows") or []
    values = sorted(
        float(row["te_eV"])
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("te_eV"), (int, float))
    )
    if not values:
        return None
    return [values[0], values[-1]]


def _license_for_entry(entry: dict[str, Any], manifest: dict[str, Any] | None = None) -> str:
    explicit = entry.get("license_summary")
    if explicit:
        return str(explicit)
    asset_id = entry.get("asset_id")
    if not asset_id:
        return "unspecified; see configs/models/cr_model_registry_v1.0.0.json"
    try:
        loaded = manifest or load_data_manifest()
        asset = get_asset_entry(loaded, str(asset_id))
    except (KeyError, OSError, ValueError):
        return "unspecified; asset manifest entry unavailable"
    return str(asset.get("license_access") or "unspecified; see configs/models/cr_data_manifest_v1.0.0.json")


def _evidence_status(entry: dict[str, Any]) -> str:
    explicit = entry.get("evidence_status")
    if explicit:
        return str(explicit)
    evidence_rel = entry.get("evidence_summary")
    if not evidence_rel:
        return "no_evidence_summary_bound"
    path = ROOT / str(evidence_rel)
    if not path.is_file():
        return "evidence_summary_file_missing"
    basis = entry.get("applicability_basis")
    if basis == "same_source_cutoff_and_solver":
        return "same_source_cutoff_evidence_bound"
    if basis == "historical_adjacent_model_update":
        return "historical_adjacent_update_only"
    return "evidence_summary_bound"


def list_cr_research_models(
    *, asset_root: Path | str | None = None, registry_path: Path | None = None, verify_hashes: bool = True,
) -> CRResearchModelCatalog:
    """Return registry-driven model catalog with availability, license and evidence status."""
    registry = load_registry(registry_path)
    try:
        manifest = load_data_manifest()
    except (OSError, ValueError):
        manifest = None
    models: list[CRResearchModelInfo] = []
    for raw_entry in registry.get("models", []):
        entry = dict(raw_entry)
        model_id = str(entry.get("model_id", ""))
        if not model_id:
            continue
        availability = "manifest_mismatch"
        detail = "asset manifest entry unavailable"
        resolution_mode: str | None = None
        try:
            resolved = resolve_model_asset(entry, asset_root=asset_root, manifest=manifest)
            resolution_mode = str(resolved.get("resolution_mode"))
            path = Path(resolved["path"])
            if not path.is_file():
                availability = "missing"
                detail = f"dataset file missing: {path.name}"
            elif verify_hashes and sha256_file(path) != str(entry.get("dataset_sha256")):
                availability = "hash_mismatch"
                detail = "dataset SHA-256 does not match registry"
            else:
                availability = "available"
                detail = "verified local asset" if verify_hashes else "asset file present (hash not checked)"
        except (KeyError, OSError, ValueError) as error:
            availability = "manifest_mismatch"
            detail = str(error)
        supported_modes = [str(value) for value in entry.get("supported_modes", DEFAULT_SUPPORTED_MODES)]
        bounds = entry.get("temperature_bounds_eV")
        models.append(CRResearchModelInfo(
            model_id=model_id,
            version_label=str(entry.get("version_label", model_id)),
            role=str(entry.get("role", "unspecified")),
            scientific_meaning=str(entry.get("scientific_meaning", "")),
            dataset_sha256=str(entry.get("dataset_sha256", "")),
            level_count=entry.get("level_count"),
            process_count=entry.get("process_count"),
            ar1_level_count=entry.get("ar1_level_count"),
            research_only=bool(entry.get("research_only", True)),
            production_admission=bool(entry.get("production_admission", False)),
            asset_id=entry.get("asset_id"),
            availability=availability,  # type: ignore[arg-type]
            availability_detail=detail,
            resolution_mode=resolution_mode,
            license_access=_license_for_entry(entry, manifest),
            source_summary=entry.get("source_summary"),
            evidence_summary=entry.get("evidence_summary"),
            evidence_status=_evidence_status(entry),
            temperature_domain_eV=_evidence_temperature_domain(entry),
            temperature_bounds_eV=[float(bounds[0]), float(bounds[1])] if isinstance(bounds, (list, tuple)) and len(bounds) == 2 else None,
            temperature_nodes_eV=([round(1.0 + 0.25 * index, 2) for index in range(15)] if model_id in MCELROY_MODEL_IDS else None),
            supported_modes=supported_modes,
            scientific_warnings=[str(item) for item in entry.get("scientific_warnings", [])]
            + ([MCELROY_NODES_WARNING] if model_id in MCELROY_MODEL_IDS else []),
            applicability_basis=entry.get("applicability_basis"),
            model_scope=str(entry.get("model_scope", "full_coupled_cr")),
            derived_from_model_id=entry.get("derived_from_model_id"),
        ))
    return CRResearchModelCatalog(default_model_id=default_research_model_id(registry_path), models=models)

class CRResearchResult(StrictModel):
    model_id: str
    model_version: str
    dataset_sha256: str
    dataset_schema_version: str
    snapshot_id: str
    source_versions: dict[str, str]
    asset_resolution_mode: str
    condition_identity: str
    observation_identity: str
    input: CRResearchRequest
    applicability_status: str
    applicability_basis: str
    temperature_evaluation: str = "legacy_rate_tables"
    truncation_passed: bool | None
    adjacent_update_passed: bool | None
    observed_truncation_differences: dict[str, float] | None
    observed_net_flux_abs_differences_m3_s: dict[str, float] | None
    failed_criteria: list[str]
    warnings: list[str]
    research_only: Literal[True] = True
    production_admission: Literal[False] = False
    experimental_validation: Literal[False] = False
    ne_m3: float
    solver_acceptance: dict[str, bool | None]
    full_matrix_normalized_residual: FiniteFloat
    total_density_relative_error: FiniteFloat
    fractions: dict[str, FiniteFloat]
    populations_m3: dict[str, FiniteFloat]
    line_count: int
    lines: list[CRResearchLine] | None
    wavelength_medium: Literal["vacuum"] = "vacuum"
    theory_wavelength_nm: list[float]
    theory_radiance_W_m2_sr_nm: list[FiniteFloat]
    instrument_pixel_nm: list[float]
    instrument_expected_counts: list[FiniteFloat]
    instrument_saturated_pixels: int
    visible_line_radiance_W_m2_sr: float
    full_line_radiance_W_m2_sr: float
    key_lines: list[CRResearchKeyLine] = Field(default_factory=list)
    main_lines: list[CRResearchMainLine] = Field(default_factory=list)
    model_scope: str = "full_coupled_cr"
    license_access: str = "unspecified"
    timings_s: dict[str, float]


@dataclass(frozen=True)
class LoadedCRResearchModel:
    entry: dict[str, Any]
    dataset: AtomicKineticDataset
    resolution_mode: str
    load_s: float


def load_cr_research_model(
    model_id: str, *, asset_root: Path | str | None = None, registry_path: Path | None = None,
) -> LoadedCRResearchModel:
    """Resolve and verify the requested local model without a fallback after failure."""
    start = time.perf_counter()
    entry = get_model_entry(load_registry(registry_path), model_id)
    resolved = resolve_model_asset(entry, asset_root=asset_root)
    data = verify_model_dataset(entry, asset_root=asset_root)
    return LoadedCRResearchModel(
        entry, data, resolved["resolution_mode"], time.perf_counter() - start,
    )


def _make_spectrum(
    data: AtomicKineticDataset, radiance_by_id: dict[str, float], request: CRResearchRequest,
) -> tuple[list[float], list[float], list[float], list[float], int]:
    lo_m, hi_m = request.min_nm * 1e-9, request.max_nm * 1e-9
    wavelength = np.linspace(lo_m, hi_m, request.grid_intervals + 1)
    sigma_m = request.gaussian_sigma_nm * 1e-9
    support_m = 8 * sigma_m
    density = np.zeros_like(wavelength)
    # The source is Gaussian. ±8σ omits less than 1.3e-15 of each analytic profile.
    # Pre-filter only distant lines; source coordinates remain available in the line list.
    candidates = [t for t in data.snapshot.transitions if (
        request.min_nm - 8 * request.gaussian_sigma_nm - 1
        <= t.wavelength_nm <= request.max_nm + 8 * request.gaussian_sigma_nm + 1
    )]
    for medium in WavelengthMedium:
        transitions = [t for t in candidates if t.wavelength_medium is medium]
        if not transitions:
            continue
        centers, _ = line_centers_for_medium(transitions, WavelengthMedium.VACUUM)
        left = np.searchsorted(wavelength, centers - support_m, side="left")
        right = np.searchsorted(wavelength, centers + support_m, side="right")
        for t, center, start, stop in zip(transitions, centers, left, right, strict=True):
            if stop > start:
                density[start:stop] += radiance_by_id[t.transition_id] * voigt_profile(
                    wavelength[start:stop], float(center), sigma_m, 0.0,
                )
    instrument = build_generic_silicon_oes_model(
        exposure_s=request.exposure_s,
        conversion_counts_m2_sr_per_joule=request.conversion_counts_m2_sr_per_joule,
        ilsf_fwhm_m=request.instrument_fwhm_nm * 1e-9,
        dark_rate_counts_s=0.0, read_noise_std_counts=0.0, full_well_counts=2**32 - 1,
        wavelength_min_m=lo_m, wavelength_max_m=hi_m, pixel_count=request.pixel_count,
        adc_bits=32, wavelength_medium=WavelengthMedium.VACUUM,
    )
    obs = simulate_general_spectrometer(
        wavelength, density, instrument, wavelength_medium=WavelengthMedium.VACUUM,
    )
    return (
        (wavelength * 1e9).tolist(), (density * 1e-9).tolist(),
        (obs.pixel_centers_m * 1e9).tolist(), obs.expected_linear_counts.tolist(),
        int(np.count_nonzero(obs.saturated_mask)),
    )


def run_cr_research_spectrum(
    request: CRResearchRequest, *, asset_root: Path | str | None = None,
    registry_path: Path | None = None, loaded: LoadedCRResearchModel | None = None,
) -> CRResearchResult:
    """Return source radiance, virtual detector expectation and model-bound quality status."""
    model = loaded or load_cr_research_model(
        request.model_id, asset_root=asset_root, registry_path=registry_path,
    )
    entry, data = model.entry, model.dataset
    if request.model_id != entry["model_id"]:
        raise ValueError("loaded research model does not match the requested model id")
    supported_modes = [str(value) for value in entry.get("supported_modes", DEFAULT_SUPPORTED_MODES)]
    if request.mode not in supported_modes:
        raise ValueError(
            f"mode {request.mode!r} is not supported for model {request.model_id}; "
            f"supported modes: {', '.join(supported_modes)}"
        )
    hard_bounds = entry.get("temperature_bounds_eV")
    if isinstance(hard_bounds, (list, tuple)) and len(hard_bounds) == 2:
        lo, hi = float(hard_bounds[0]), float(hard_bounds[1])
        if not lo <= float(request.te_eV) <= hi:
            raise ValueError(
                f"electron temperature {float(request.te_eV):g} eV outside hard domain [{lo:g}, {hi:g}] eV "
                f"for model {request.model_id}"
            )
    identity = _Condition(
        mode=request.mode, te_eV=request.te_eV, ne_m3=request.ne_m3,
        total_ar_m3=request.total_ar_m3,
    )
    match = match_condition(entry, **identity)
    start = time.perf_counter()
    metrics = solve_and_measure(
        data, roles=model_state_roles(entry, data), los_m=request.los_m, **identity,
    )
    solve_s = time.perf_counter() - start
    acceptance = metrics.get("solution_acceptance")
    if not isinstance(acceptance, dict):
        raise ValueError("CR numerical solution failed validation: missing solver acceptance")
    require_solution_acceptance(acceptance, mode=request.mode)
    start = time.perf_counter()
    radiance = thin_line_radiances(data, metrics["populations_m3"], line_of_sight_m=request.los_m)
    theory_x, theory_y, pixel_x, expected, saturated = _make_spectrum(data, radiance, request)
    lines = None if not request.include_lines else [
        CRResearchLine(
            transition_id=t.transition_id, upper_level_id=t.upper_level_id,
            lower_level_id=t.lower_level_id, wavelength_nm=t.wavelength_nm,
            wavelength_medium=t.wavelength_medium, einstein_a_s=t.einstein_a_s,
            radiance_W_m2_sr=radiance[t.transition_id],
        ) for t in data.snapshot.transitions
    ]
    warnings = [
        "Theory only. Optically thin source with user-specified intrinsic Gaussian width.",
        "Virtual flat-response detector; expected counts are uncalibrated and pre-saturation.",
    ]
    pixel_spacing_nm = (request.max_nm - request.min_nm) / request.pixel_count
    if request.instrument_fwhm_nm < 2 * pixel_spacing_nm:
        warnings.append(
            f"Instrument FWHM covers fewer than two pixels "
            f"({request.instrument_fwhm_nm / pixel_spacing_nm:.2f} pixels). "
            "Use a narrower wavelength window or more pixels to resolve line shape.",
        )
    warnings.extend(str(item) for item in entry.get("scientific_warnings", []))
    if request.model_id in MCELROY_MODEL_IDS:
        warnings.append(MCELROY_NODES_WARNING)
    if not match["in_primary_applicability_domain"]:
        warnings.append(
            "Restricted, exploratory, or unverified condition; no high-confidence diagnosis.",
        )
    if match["observed_truncation_differences"] is not None:
        warnings.append(
            "Truncation differences are empirical comparisons, not mathematical error bounds.",
        )
    elif not match["scanned_condition"]:
        warnings.append("No model-bound truncation comparison at this condition.")
    model_scope = str(entry.get("model_scope", "full_coupled_cr"))
    if model_scope == "internal_ar2_fixed_density_comparison":
        warnings.append(
            "Internal Ar II fixed-density comparison only: total_ar_m3 is the fixed Ar II density; "
            "no Ar I/Ar III cross-charge closure is provided or claimed.",
        )
    row = match["matched_row"] or {}
    key_metric = metrics.get("key_lines_W_m2_sr", {})
    metric_status = metrics.get("metric_status", {})
    key_status = metric_status.get("key_line_status", {}) if isinstance(metric_status, dict) else {}
    key_lines = [
        CRResearchKeyLine(
            name=name, transition_id=str(spec["transition_id"]),
            wavelength_nm=float(spec["vacuum_nm"]),
            radiance_W_m2_sr=float(key_metric[name]) if name in key_metric else None,
            status=str(key_status.get(name, "defined" if name in key_metric else "missing")),
        )
        for name, spec in KEY_LINES.items()
    ]
    transition_by_id = {transition.transition_id: transition for transition in data.snapshot.transitions}
    main_lines: list[CRResearchMainLine] = []
    for item in metrics.get("main_lines", []):
        transition = transition_by_id.get(str(item.get("transition_id")))
        if transition is None:
            continue
        main_lines.append(CRResearchMainLine(
            transition_id=transition.transition_id,
            upper_level_id=transition.upper_level_id,
            lower_level_id=transition.lower_level_id,
            wavelength_nm=float(transition.wavelength_nm),
            wavelength_medium=transition.wavelength_medium,
            radiance_W_m2_sr=float(item["radiance_W_m2_sr"]),
        ))
    return CRResearchResult(
        model_id=request.model_id, model_version=entry["version_label"],
        dataset_sha256=entry["dataset_sha256"], dataset_schema_version=data.schema_version,
        snapshot_id=data.snapshot.snapshot_id,
        source_versions={s.source_id: s.source_version for s in data.snapshot.sources},
        asset_resolution_mode=model.resolution_mode,
        condition_identity=condition_identity(
            model_id=request.model_id, dataset_sha256=entry["dataset_sha256"], **identity,
        ),
        observation_identity=sha256(
            f"cr-research/1:{entry['dataset_sha256']}:{request.model_dump_json()}".encode(),
        ).hexdigest(),
        input=request, applicability_status=match["applicability_status"],
        applicability_basis=match["applicability_basis"],
        temperature_evaluation=(
            MCELROY_TEMPERATURE_POLICY if request.model_id in MCELROY_MODEL_IDS else "legacy_rate_tables"
        ),
        truncation_passed=match["truncation_passed"],
        adjacent_update_passed=match["adjacent_update_passed"],
        observed_truncation_differences=match["observed_truncation_differences"],
        observed_net_flux_abs_differences_m3_s=match["observed_net_flux_abs_differences_m3_s"],
        failed_criteria=row.get("failed_criteria", []), warnings=warnings,
        ne_m3=metrics["ne_m3"], solver_acceptance=acceptance,
        full_matrix_normalized_residual=metrics["full_matrix_normalized_residual"],
        total_density_relative_error=metrics["total_density_relative_error"],
        fractions=metrics["fractions"], populations_m3=metrics["populations_m3"],
        line_count=len(radiance), lines=lines, theory_wavelength_nm=theory_x,
        theory_radiance_W_m2_sr_nm=theory_y, instrument_pixel_nm=pixel_x,
        instrument_expected_counts=expected, instrument_saturated_pixels=saturated,
        visible_line_radiance_W_m2_sr=metrics["visible_NIR_300_900_line_sum_W_m2_sr"],
        full_line_radiance_W_m2_sr=metrics["full_band_line_sum_W_m2_sr"],
        key_lines=key_lines, main_lines=main_lines, model_scope=model_scope,
        license_access=_license_for_entry(entry),
        timings_s={"asset_load": model.load_s, "solve_and_metrics": solve_s,
                   "spectrum_and_instrument": time.perf_counter() - start},
    )
