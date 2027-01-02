# ruff: noqa: E501
"""Explicit research-only CR spectrum orchestration shared by CLI and workbench."""

from __future__ import annotations

import json
import math
import time
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Any, Literal, TypedDict

import numpy as np
from numpy.typing import NDArray
from pydantic import Field, FiniteFloat, model_validator
from scipy.constants import c as speed_of_light
from scipy.constants import e as elementary_charge
from scipy.constants import k as boltzmann_k
from scipy.optimize import brentq
from scipy.special import ndtr

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.instrument.general import (
    build_generic_silicon_oes_model,
    digitize_array_counts,
    simulate_general_spectrometer,
)
from arspectwin.kinetics.atomic_dataset_solver import (
    require_solution_acceptance,
    solve_cr_condition,
)
from arspectwin.kinetics.continuous_temperature import (
    CONTINUOUS_TEMPERATURE_POLICIES,
    TemperatureEvaluationPolicy,
)
from arspectwin.kinetics.dcms_boundary import (
    DEFAULT_RESONANCE_1S2_ID,
    DEFAULT_RESONANCE_1S4_ID,
    LOWER_TRAPPING_LEVEL_IDS,
    DCMSBoundarySpec,
    EscapeEvaluator,
    mewe_escape_factor,
    solve_atomic_kinetic_dataset_open_boundary,
)
from arspectwin.kinetics.rate_evaluation import MCELROY_TEMPERATURE_POLICY
from arspectwin.kinetics.specified_species_solver import (
    solve_atomic_kinetic_dataset_specified_species,
)
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.cr_broadening import (
    compute_cr_physical_broadening,
    render_voigt_line,
    voigt_fwhm_estimate,
    voigt_window_fraction,
)
from arspectwin.simulate.cr_metrics import DEFAULT_LOS_M, compute_cr_metrics, solve_and_measure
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
from arspectwin.spectra import integrate_pixels
from arspectwin.spectra.continuum import electron_ion_continuum_spectrum
from arspectwin.spectra.cr_observables import (
    KEY_LINES,
    band_radiance_sum,
    key_line_radiances_checked,
    thin_line_radiances,
)
from arspectwin.spectra.lines import line_centers_for_medium, voigt_profile
from arspectwin.spectra.self_absorption import (
    signed_line_center_optical_depth,
    voigt_slab_escape_factor,
)
from arspectwin.spectra.transfer import propagate_uniform_slab_on_grid

DEFAULT_CR_MODEL_ID = "crv12_306state"
M10_MODEL_ID = "crv13_m10_explicit_560"
MCELROY45_MODEL_ID = "crv13_mcelroy45_explicit_560"
MCELROY45_R42_T03_MODEL_ID = "crv13_mcelroy45_r42_t03_candidate"
MCELROY45_TOP25_CONTROL_ID = "crv13_mcelroy45_r44_top25_internal_extension_control"
MCELROY45_R491_MODEL_ID = "crv13_mcelroy45_r491_ar1_ar2_candidate"
MCELROY45_R494_MODEL_ID = "crv13_mcelroy45_r494_integrated_research_candidate"
MCELROY250_INTERNAL_MODEL_ID = "crv13_mcelroy250_internal_ar2"
MCELROY250_R42_ZERO_GAP_MODEL_ID = "crv13_mcelroy250_r42_zero_gap_candidate"
MCELROY_MODEL_IDS = (
    MCELROY45_MODEL_ID,
    MCELROY45_R42_T03_MODEL_ID,
    MCELROY45_TOP25_CONTROL_ID,
    MCELROY45_R491_MODEL_ID,
    MCELROY45_R494_MODEL_ID,
    MCELROY250_INTERNAL_MODEL_ID,
    MCELROY250_R42_ZERO_GAP_MODEL_ID,
)
MCELROY_NODES_WARNING = (
    "McElroy 碰撞速率仅接受 1–4.5 eV、间隔 0.25 eV 的表节点。"
    "其余过程沿用各自的速率表求值规则。"
)
Positive = Annotated[float, Field(gt=0, allow_inf_nan=False, strict=True)]
Nonnegative = Annotated[float, Field(ge=0, allow_inf_nan=False, strict=True)]
DEFAULT_SUPPORTED_MODES = ["fixed_ne", "quasineutral"]
QUASINEUTRAL_RTOL = 1.0e-6
NON_QUASINEUTRAL_COUPLED_CR_WARNING_PREFIX = "Coupled CR fixed_ne charge imbalance:"


class _Condition(TypedDict):
    mode: str
    te_eV: float
    ne_m3: float | None
    total_ar_m3: float


class CRForwardOptions(StrictModel):
    """Versioned, instrument-independent source sampling."""

    policy: Literal["thin_gaussian_v1", "physical_voigt_v1"] = "thin_gaussian_v1"
    observe: bool = False
    include_natural: bool | None = Field(default=None, exclude_if=lambda value: value is None)
    include_van_der_waals: bool | None = Field(default=None, exclude_if=lambda value: value is None)
    include_stark: bool | None = Field(default=None, exclude_if=lambda value: value is None)
    extra_lorentz_hwhm_nm: Annotated[float, Field(ge=0.0, le=5.0)] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    transfer: Literal["optically_thin", "uniform_slab_isolated_v1", "uniform_slab_grid_v1"] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )


class CROpticalDiagnosticOptions(StrictModel):
    continuum: bool = False
    signed_line_depth: bool = False

    @model_validator(mode="after")
    def require_selection(self) -> CROpticalDiagnosticOptions:
        if not (self.continuum or self.signed_line_depth):
            raise ValueError("select at least one optical diagnostic")
        return self


class CRResearchRequest(StrictModel):
    """Electron conditions in eV and m⁻³, wavelength parameters in vacuum nm."""

    model_id: str = Field(min_length=1)
    mode: Literal["fixed_ne", "quasineutral", "specified_state"] = "fixed_ne"
    te_eV: Positive = 2.0
    ne_m3: Positive | None = None
    total_ar_m3: Positive = 1e18
    species_densities_m3: dict[Literal["ArI", "ArII", "ArIII"], Nonnegative] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    gas_temperature_K: Positive | None = Field(default=None, exclude_if=lambda value: value is None)
    pressure_Pa: Positive | None = Field(default=None, exclude_if=lambda value: value is None)
    pressure_eos: Literal["heavy_ideal_gas", "two_temperature_ideal_gas"] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    los_m: Positive = DEFAULT_LOS_M
    min_nm: Annotated[float, Field(ge=200, le=1100)] = 300.0
    max_nm: Annotated[float, Field(ge=200, le=1100)] = 900.0
    gaussian_sigma_nm: Annotated[float, Field(ge=0.01, le=2.0)] = 0.05
    instrument_fwhm_nm: Annotated[float, Field(ge=0.01, le=10.0)] = 0.2
    exposure_s: Positive = 0.01
    conversion_counts_m2_sr_per_joule: Positive = 1e3
    pixel_count: Annotated[int, Field(ge=2, le=4096, strict=True)] = 2048
    include_lines: bool = True
    forward: CRForwardOptions | None = Field(default=None, exclude_if=lambda value: value is None)
    temperature_policy: TemperatureEvaluationPolicy | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )

    optical_diagnostics: CROpticalDiagnosticOptions | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    boundary: DCMSBoundarySpec | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )

    @model_validator(mode="after")
    def check_conditions(self) -> CRResearchRequest:
        if self.mode == "specified_state":
            if self.ne_m3 is None:
                raise ValueError("specified_state requires ne_m3")
            if not self.species_densities_m3:
                raise ValueError("specified_state requires non-empty species_densities_m3")
            if sum(float(value) for value in self.species_densities_m3.values()) <= 0.0:
                raise ValueError("sum of species_densities_m3 must be > 0")
            if self.pressure_Pa is not None or self.pressure_eos is not None:
                raise ValueError(
                    "specified_state forbids pressure_Pa and pressure_eos; "
                    "specify species_densities_m3 directly"
                )
        else:
            if (self.mode == "fixed_ne") != (self.ne_m3 is not None):
                raise ValueError("fixed_ne requires ne_m3; quasineutral derives ne_m3")
            if self.species_densities_m3 is not None:
                raise ValueError("species_densities_m3 requires mode='specified_state'")
        if self.max_nm <= self.min_nm:
            raise ValueError("max_nm must be greater than min_nm")
        if self.pressure_Pa is not None and self.gas_temperature_K is None:
            raise ValueError("pressure_Pa requires gas_temperature_K for ideal-gas density conversion")
        if self.forward is not None and self.forward.policy == "physical_voigt_v1" and self.gas_temperature_K is None:
            raise ValueError("physical_voigt_v1 requires gas_temperature_K for thermal Doppler broadening")
        if self.boundary is not None:
            if self.mode == "specified_state":
                if self.boundary.ion_loss_mode != "none":
                    raise ValueError(
                        "specified_state forbids cross-charge ion wall recycling; "
                        "set boundary.ion_loss_mode='none'"
                    )
            elif self.mode != "fixed_ne":
                raise ValueError("open-boundary DCMS mode currently requires mode='fixed_ne'")
            if (
                self.boundary.escape_factor_mode
                in ("voigt_slab_self_consistent_v1", "mewe_self_consistent_v1")
                and self.gas_temperature_K is None
            ):
                raise ValueError("self-consistent radiation trapping requires gas_temperature_K")
            if (
                self.boundary.hot_electron_temperature_eV is not None
                and self.boundary.hot_electron_temperature_eV <= self.te_eV
            ):
                raise ValueError("hot_electron_temperature_eV must exceed bulk te_eV")
        if self.forward is not None and self.forward.transfer in (
            "uniform_slab_isolated_v1", "uniform_slab_grid_v1",
        ):
            if self.gas_temperature_K is None:
                raise ValueError("uniform-slab self-absorption transfer requires gas_temperature_K")
            if self.forward.transfer == "uniform_slab_grid_v1" and self.forward.policy != "physical_voigt_v1":
                raise ValueError("uniform_slab_grid_v1 requires forward.policy='physical_voigt_v1'")
        if self.forward is None or self.forward.policy == "thin_gaussian_v1":
            if self.grid_intervals > 300_000:
                raise ValueError("wavelength grid exceeds 300000 intervals; narrow the band")
            if self.forward and self.forward.observe and self.instrument_grid_intervals > 300_000:
                raise ValueError("instrument convolution grid exceeds 300000 intervals; narrow the observation band")
        if self.optical_diagnostics is not None:
            if self.forward is None:
                raise ValueError("optical diagnostics require an explicit source policy")
            if self.optical_diagnostics.signed_line_depth and self.forward.policy != "physical_voigt_v1":
                raise ValueError("signed line optical depth requires physical_voigt_v1 and gas temperature")
        return self

    @property
    def grid_intervals(self) -> int:
        if self.forward is not None:
            return max(2, int(np.ceil((self.max_nm - self.min_nm) / (self.gaussian_sigma_nm / 4))))
        return self.instrument_grid_intervals

    @property
    def instrument_grid_intervals(self) -> int:
        step = min(self.gaussian_sigma_nm / 4, self.instrument_fwhm_nm / 8)
        return max(2, int(np.ceil((self.max_nm - self.min_nm) / step)))


class CRStandardCase(StrictModel):
    case_id: str
    label: str
    request: CRResearchRequest


def standard_cr_cases() -> list[CRStandardCase]:
    """R4.0 conditions with the full vacuum source band and no detector."""
    return [
        CRStandardCase(
            case_id=case_id, label=label,
            request=CRResearchRequest(
                model_id=MCELROY45_MODEL_ID, mode="quasineutral" if ne is None else "fixed_ne",
                te_eV=te, ne_m3=ne, min_nm=200.0, max_nm=1100.0, forward=CRForwardOptions(),
            ),
        )
        for case_id, label, te, ne in (
            ("strict-fixed", "有限适用域 · 固定电子密度", 1.0, 1e18),
            ("strict-quasineutral", "有限适用域 · 准中性", 1.0, None),
            ("restricted-fixed", "受限探索 · 固定电子密度", 1.5, 1e17),
        )
    ]


class CRResearchLine(StrictModel):
    transition_id: str
    upper_level_id: str
    lower_level_id: str
    wavelength_nm: float
    wavelength_medium: WavelengthMedium
    einstein_a_s: float
    radiance_W_m2_sr: FiniteFloat
    emission_W_m3_sr: FiniteFloat | None = Field(default=None, exclude_if=lambda value: value is None)
    vacuum_center_nm: FiniteFloat | None = Field(default=None, exclude_if=lambda value: value is None)
    species: str | None = Field(default=None, exclude_if=lambda value: value is None)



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
    supports_specified_state: bool = False
    scientific_warnings: list[str]
    applicability_basis: str | None
    model_scope: str
    derived_from_model_id: str | None


class CRResearchModelCatalog(StrictModel):
    default_model_id: str
    models: list[CRResearchModelInfo]
    research_only: Literal[True] = True
    production_admission: Literal[False] = False
    standard_cases: list[CRStandardCase] = Field(default_factory=list)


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
            supports_specified_state=(
                str(entry.get("model_scope", "full_coupled_cr")) == "full_coupled_cr"
                and "fixed_ne" in supported_modes
            ),
            scientific_warnings=[str(item) for item in entry.get("scientific_warnings", [])]
            + ([MCELROY_NODES_WARNING] if model_id in MCELROY_MODEL_IDS else []),
            applicability_basis=entry.get("applicability_basis"),
            model_scope=str(entry.get("model_scope", "full_coupled_cr")),
            derived_from_model_id=entry.get("derived_from_model_id"),
        ))
    return CRResearchModelCatalog(
        default_model_id=default_research_model_id(registry_path), models=models,
        standard_cases=standard_cr_cases(),
    )

class CRSpeciesSpectralSummary(StrictModel):
    species: str
    number_density_m3: FiniteFloat
    density_fraction: FiniteFloat
    line_count_total: int
    line_count_in_window: int
    peak_emissivity_W_m3_sr_nm: FiniteFloat
    peak_radiance_W_m2_sr_nm: FiniteFloat
    peak_wavelength_nm: FiniteFloat | None
    sampled_window_radiance_W_m2_sr: FiniteFloat
    full_line_radiance_W_m2_sr: FiniteFloat
    radiance_share_of_window: FiniteFloat | None
    instrument_peak_counts: FiniteFloat | None = None
    instrument_total_counts: FiniteFloat | None = None


class CRQuantitySemantics(StrictModel):
    intrinsic_emissivity_field: Literal["emissivity_W_m3_sr_nm"] = "emissivity_W_m3_sr_nm"
    intrinsic_emissivity_unit: str = "W m^-3 sr^-1 nm^-1"
    intrinsic_emissivity_basis: Literal["intrinsic_optically_thin"] = "intrinsic_optically_thin"
    emergent_radiance_field: Literal["theory_radiance_W_m2_sr_nm"] = "theory_radiance_W_m2_sr_nm"
    emergent_radiance_unit: str = "W m^-2 sr^-1 nm^-1"
    emergent_radiance_transfer: Literal[
        "optically_thin", "uniform_slab_isolated_v1", "uniform_slab_grid_v1"
    ]
    instrument_observed_field: Literal["instrument_expected_counts"] = "instrument_expected_counts"
    instrument_observed_unit: str = "uncalibrated expected counts"
    instrument_observed_computed: bool
    discrete_line_radiance_basis: Literal["optically_thin", "emergent_isolated_line"]
    species_components_additive: Literal[True] = True
    available_species: list[str]


class CRChargeBalanceDiagnostics(StrictModel):
    forward_regime: Literal["specified_state", "coupled_cr_closed", "coupled_cr_open_boundary"]
    electron_density_m3: FiniteFloat
    ion_charge_density_m3: FiniteFloat
    charge_density_residual_m3: FiniteFloat
    charge_balance_ratio_ni_over_ne: FiniteFloat
    charge_neutrality_relative_error: FiniteFloat
    quasineutral_rtol: FiniteFloat = QUASINEUTRAL_RTOL
    quasineutral_satisfied: bool
    status: Literal[
        "quasineutral_solved",
        "quasineutral_satisfied",
        "non_quasineutral_coupled_cr",
        "non_quasineutral_specified_state",
        "not_applicable_single_species_model",
    ]
    note: str


class CRStateConstraintSummary(StrictModel):
    forward_regime: Literal["specified_state", "coupled_cr_closed", "coupled_cr_open_boundary"]
    mode: str
    total_argon_density_m3: FiniteFloat
    species_densities_m3: dict[str, FiniteFloat]
    species_totals_externally_fixed: bool
    cross_charge_processes_active: bool
    excluded_cross_charge_process_count: int = 0
    excluded_cross_charge_kinds: dict[str, int] = Field(default_factory=dict)
    per_species_matrix_normalized_residual: dict[str, FiniteFloat] | None = None
    per_species_density_relative_error: dict[str, FiniteFloat] | None = None
    constraint_description: str


class CRForwardSpectrum(StrictModel):
    source_identity: str
    instrument_identity: str | None
    species_radiance_W_m2_sr_nm: dict[str, list[FiniteFloat]]
    emissivity_W_m3_sr_nm: list[FiniteFloat] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    species_emissivity_W_m3_sr_nm: dict[str, list[FiniteFloat]] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    emissivity_basis: Literal["intrinsic"] | None = Field(
        default=None, exclude_if=lambda value: value is None,
        description="For slab results, distinguishes intrinsic emissivity from legacy path-normalized radiance.",
    )
    species_instrument_expected_counts: dict[str, list[FiniteFloat]] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    species_summary: dict[str, CRSpeciesSpectralSummary] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    quantity_semantics: CRQuantitySemantics | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    peak_normalization_W_m2_sr_nm: FiniteFloat
    relative_to_total_peak: list[FiniteFloat] | None
    analytic_window_radiance_W_m2_sr: FiniteFloat = Field(
        description="Line-profile integral over the window; optically thin for grid slab transfer.",
    )
    sampled_window_radiance_W_m2_sr: FiniteFloat = Field(
        description="Integral of the returned sampled spectrum, after transfer where enabled.",
    )
    out_of_window_line_radiance_W_m2_sr: FiniteFloat = Field(
        description="Outside-window line radiance on the discrete-line basis, optically thin for grid slab transfer.",
    )
    charge_neutrality_relative_error: FiniteFloat | None
    broadening_summary: dict[str, Any] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    transfer_summary: dict[str, Any] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )


class CRContinuumDiagnostic(StrictModel):
    free_free_W_m2_sr_nm: list[FiniteFloat]
    approximate_free_bound_W_m2_sr_nm: list[FiniteFloat]
    integrated_free_free_W_m2_sr: FiniteFloat
    integrated_approximate_free_bound_W_m2_sr: FiniteFloat


class CRLineDepthDiagnostic(StrictModel):
    transition_ids: list[str]
    vacuum_centers_nm: list[FiniteFloat]
    signed_line_center_depth: list[FiniteFloat]
    negative_depth_count: int
    above_advisory_count: int
    advisory_threshold: FiniteFloat = 0.1


class CROpticalDiagnostics(StrictModel):
    diagnostic_identity: str
    policy: Literal["thin_continuum_and_signed_line_center_v1"] = "thin_continuum_and_signed_line_center_v1"
    continuum: CRContinuumDiagnostic | None
    line_depth: CRLineDepthDiagnostic | None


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
    forward: CRForwardSpectrum | None = Field(default=None, exclude_if=lambda value: value is None)
    optical_diagnostics: CROpticalDiagnostics | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    state_conversion: dict[str, Any] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    process_fluxes_m3_s: dict[str, FiniteFloat] | None = Field(
        default=None, exclude_if=lambda value: value is None,
        description="Directed event rates in m^-3 s^-1 for the candidate's new processes.",
    )
    boundary_diagnostics: dict[str, Any] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    charge_balance: CRChargeBalanceDiagnostics | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    state_constraint: CRStateConstraintSummary | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )


@dataclass(frozen=True)
class PrecomputedCRState:
    """Verified CR steady-state solution handed into spectrum synthesis without re-solving."""

    dataset_sha256: str
    mode: str
    te_eV: float
    ne_m3: float
    total_ar_m3: float
    temperature_policy: TemperatureEvaluationPolicy
    boundary_json: str | None
    solved: Mapping[str, Any]
    state_conversion: dict[str, Any] | None = None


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
    wavelength, density, _, _, _ = _render_source(data, radiance_by_id, request, request.grid_intervals)
    pixels, expected, saturated = _observe_source(wavelength, density, request)
    return (wavelength * 1e9).tolist(), (density * 1e-9).tolist(), pixels, expected, saturated


def _render_source(
    data: AtomicKineticDataset,
    radiance_by_id: dict[str, float],
    request: CRResearchRequest,
    intervals: int,
    *,
    decompose: bool = False,
) -> tuple[NDArray[np.float64], NDArray[np.float64], dict[str, NDArray[np.float64]], float, dict[str, float]]:
    lo_m, hi_m = request.min_nm * 1e-9, request.max_nm * 1e-9
    wavelength = np.linspace(lo_m, hi_m, intervals + 1)
    sigma_m = request.gaussian_sigma_nm * 1e-9
    support_m = 8 * sigma_m
    density = np.zeros_like(wavelength)
    species_by_id = {level.level_id: level.species for level in data.snapshot.levels} if decompose else {}
    components = {species: np.zeros_like(wavelength) for species in sorted(set(species_by_id.values()))}
    centers_nm: dict[str, float] = {}
    window_radiance = 0.0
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
        if decompose:
            areas = ndtr((hi_m - centers) / sigma_m) - ndtr((lo_m - centers) / sigma_m)
            window_radiance += float(np.dot(areas, [radiance_by_id[t.transition_id] for t in transitions]))
        left = np.searchsorted(wavelength, centers - support_m, side="left")
        right = np.searchsorted(wavelength, centers + support_m, side="right")
        for t, center, start, stop in zip(transitions, centers, left, right, strict=True):
            if decompose and lo_m <= center <= hi_m:
                centers_nm[t.transition_id] = float(center * 1e9)
            if stop > start:
                contribution = radiance_by_id[t.transition_id] * voigt_profile(
                    wavelength[start:stop], float(center), sigma_m, 0.0,
                )
                density[start:stop] += contribution
                if decompose:
                    components[species_by_id[t.upper_level_id]][start:stop] += contribution
    return wavelength, density, components, window_radiance, centers_nm


def _build_instrument_model(request: CRResearchRequest) -> Any:
    return build_generic_silicon_oes_model(
        exposure_s=request.exposure_s,
        conversion_counts_m2_sr_per_joule=request.conversion_counts_m2_sr_per_joule,
        ilsf_fwhm_m=request.instrument_fwhm_nm * 1e-9,
        dark_rate_counts_s=0.0, read_noise_std_counts=0.0, full_well_counts=2**32 - 1,
        wavelength_min_m=request.min_nm * 1e-9, wavelength_max_m=request.max_nm * 1e-9,
        pixel_count=request.pixel_count,
        adc_bits=32, wavelength_medium=WavelengthMedium.VACUUM,
    )


def _observe_source(
    wavelength: NDArray[np.float64], density: NDArray[np.float64], request: CRResearchRequest,
) -> tuple[list[float], list[float], int]:
    instrument = _build_instrument_model(request)
    obs = simulate_general_spectrometer(
        wavelength, density, instrument, wavelength_medium=WavelengthMedium.VACUUM,
    )
    return (
        (obs.pixel_centers_m * 1e9).tolist(), obs.expected_linear_counts.tolist(),
        int(np.count_nonzero(obs.saturated_mask)),
    )


def _observe_source_with_species(
    wavelength: NDArray[np.float64],
    density: NDArray[np.float64],
    components: Mapping[str, NDArray[np.float64]],
    request: CRResearchRequest,
) -> tuple[list[float], list[float], int, dict[str, list[float]]]:
    instrument = _build_instrument_model(request)
    obs = simulate_general_spectrometer(
        wavelength, density, instrument, wavelength_medium=WavelengthMedium.VACUUM,
    )
    species_counts: dict[str, list[float]] = {}
    for sp_key in sorted(components.keys()):
        sp_obs = simulate_general_spectrometer(
            wavelength, components[sp_key], instrument, wavelength_medium=WavelengthMedium.VACUUM,
        )
        species_counts[sp_key] = sp_obs.expected_linear_counts.tolist()
    return (
        (obs.pixel_centers_m * 1e9).tolist(),
        obs.expected_linear_counts.tolist(),
        int(np.count_nonzero(obs.saturated_mask)),
        species_counts,
    )


def cr_spectrum_identities(request: CRResearchRequest, dataset_sha256: str) -> tuple[str, str | None, str | None]:
    """Return result/observation key, source ID and optional instrument configuration ID."""
    return _cr_spectrum_identities(request, dataset_sha256, legacy_rounded=False)


def legacy_cr_spectrum_identities(request: CRResearchRequest, dataset_sha256: str) -> tuple[str, str | None, str | None]:
    """Read-only compatibility for archives written before exact-state IDs."""
    return _cr_spectrum_identities(request, dataset_sha256, legacy_rounded=True)


def _effective_temperature_policy(request: CRResearchRequest) -> TemperatureEvaluationPolicy:
    return request.temperature_policy or "frozen_default"


def _resolve_total_ar_density(
    request: CRResearchRequest,
    data: AtomicKineticDataset,
    temp_policy: TemperatureEvaluationPolicy,
) -> tuple[float, dict[str, Any] | None]:
    """Resolve total_ar_m3 directly or from (pressure_Pa, gas_temperature_K, pressure_eos)."""
    if request.pressure_Pa is None:
        return float(request.total_ar_m3), None
    assert request.gas_temperature_K is not None
    tg_k = float(request.gas_temperature_K)
    p_pa = float(request.pressure_Pa)
    eos = request.pressure_eos or "heavy_ideal_gas"
    kbt_g = float(boltzmann_k) * tg_k
    kbt_e = float(request.te_eV) * float(elementary_charge)
    n_heavy = p_pa / kbt_g
    if eos == "heavy_ideal_gas":
        ne_est = float(request.ne_m3) if request.ne_m3 is not None else 0.0
        return n_heavy, {
            "pressure_Pa": p_pa,
            "gas_temperature_K": tg_k,
            "pressure_eos": eos,
            "resolved_total_ar_m3": n_heavy,
            "heavy_pressure_Pa": p_pa,
            "electron_pressure_Pa": ne_est * kbt_e if request.mode == "fixed_ne" else None,
            "assumption_note": (
                "Ideal heavy-gas conversion p = n_Ar_tot * k_B * T_g used only to initialize "
                "total argon density; does not add pressure-dependent collisional kinetics."
            ),
        }
    if request.mode == "fixed_ne":
        assert request.ne_m3 is not None
        p_e = float(request.ne_m3) * kbt_e
        if p_e >= p_pa:
            raise ValueError(
                f"electron pressure ({p_e:.3e} Pa) >= total pressure ({p_pa:.3e} Pa) "
                "under two_temperature_ideal_gas EOS"
            )
        n_tot = (p_pa - p_e) / kbt_g
        return n_tot, {
            "pressure_Pa": p_pa,
            "gas_temperature_K": tg_k,
            "pressure_eos": eos,
            "resolved_total_ar_m3": n_tot,
            "heavy_pressure_Pa": n_tot * kbt_g,
            "electron_pressure_Pa": p_e,
            "assumption_note": (
                "Two-temperature ideal gas p = n_Ar_tot * k_B * T_g + n_e * k_B * T_e; "
                "does not add pressure-dependent collisional kinetics."
            ),
        }

    def residual(log_n: float) -> float:
        n_try = float(np.exp(log_n))
        solved = solve_cr_condition(
            data, mode="quasineutral", te_eV=request.te_eV, total_ar_m3=n_try,
            temperature_policy=temp_policy,
        )
        return n_try * kbt_g + float(solved["ne_m3"]) * kbt_e - p_pa

    lo_log = float(np.log(max(n_heavy * 1e-6, 1e12)))
    hi_log = float(np.log(n_heavy))
    if residual(lo_log) > 0.0:
        raise ValueError("quasineutral two-temperature pressure EOS bracket failed at lower bound")
    n_sol = float(np.exp(brentq(residual, lo_log, hi_log, xtol=1e-11, rtol=1e-11, maxiter=40)))
    p_heavy = n_sol * kbt_g
    p_elec = p_pa - p_heavy
    return n_sol, {
        "pressure_Pa": p_pa,
        "gas_temperature_K": tg_k,
        "pressure_eos": eos,
        "resolved_total_ar_m3": n_sol,
        "heavy_pressure_Pa": p_heavy,
        "electron_pressure_Pa": p_elec,
        "assumption_note": (
            "Coupled quasineutral two-temperature ideal gas p = n_Ar_tot * k_B * T_g + n_e * k_B * T_e; "
            "does not add pressure-dependent collisional kinetics."
        ),
    }


def _render_source_voigt(
    data: AtomicKineticDataset,
    radiance_by_id: dict[str, float],
    request: CRResearchRequest,
    *,
    neutral_ar_density_m3: float,
    electron_density_m3: float,
    intrinsic_radiance_by_id: dict[str, float] | None = None,
) -> tuple[
    NDArray[np.float64], NDArray[np.float64], dict[str, NDArray[np.float64]],
    float, dict[str, float], dict[str, Any], tuple[list[float], list[float], int, dict[str, list[float]]],
    NDArray[np.float64], dict[str, NDArray[np.float64]],
]:
    assert request.forward is not None and request.gas_temperature_K is not None
    lo_m, hi_m = request.min_nm * 1e-9, request.max_nm * 1e-9
    inc_nat = True if request.forward.include_natural is None else request.forward.include_natural
    inc_vdw = True if request.forward.include_van_der_waals is None else request.forward.include_van_der_waals
    inc_stark = False if request.forward.include_stark is None else request.forward.include_stark
    extra_nm = 0.0 if request.forward.extra_lorentz_hwhm_nm is None else request.forward.extra_lorentz_hwhm_nm
    species_by_id = {level.level_id: level.species for level in data.snapshot.levels}
    transitions = []
    center_parts = []
    for medium in WavelengthMedium:
        group = [t for t in data.snapshot.transitions if t.wavelength_medium is medium]
        if group:
            centers, _ = line_centers_for_medium(group, WavelengthMedium.VACUUM)
            transitions.extend(group)
            center_parts.append(centers)
    centers = np.concatenate(center_parts) if center_parts else np.empty(0, dtype=np.float64)
    broadened = compute_cr_physical_broadening(
        data, transitions, centers,
        gas_temperature_K=request.gas_temperature_K,
        neutral_ar_density_m3=neutral_ar_density_m3,
        electron_density_m3=electron_density_m3,
        electron_temperature_eV=request.te_eV,
        include_natural=inc_nat, include_van_der_waals=inc_vdw,
        include_stark=inc_stark, extra_lorentz_hwhm_nm=extra_nm,
    )
    line_power = np.asarray([radiance_by_id[t.transition_id] for t in transitions])
    line_species = np.asarray([species_by_id[t.upper_level_id] for t in transitions], dtype=str)
    prepared = []
    for species in sorted(set(species_by_id.values())):
        mask = line_species == species
        prepared.append((species, centers[mask], broadened.sigma_m[mask], broadened.gamma_m[mask], line_power[mask]))
    centers_nm = {
        t.transition_id: float(center) * 1e9
        for t, center in zip(transitions, centers, strict=True) if lo_m <= center <= hi_m
    }
    wavelength, density, components, window, omitted = _sample_voigt_band(lo_m, hi_m, prepared)
    intrinsic_density, intrinsic_components = density, components
    if intrinsic_radiance_by_id is not None:
        thin_power = np.asarray([intrinsic_radiance_by_id[t.transition_id] for t in transitions])
        thin_prepared = [
            (species, center, sigma, gamma, thin_power[line_species == species])
            for species, center, sigma, gamma, _ in prepared
        ]
        # Both curves share a grid that passes each curve's own Voigt area check.
        while True:
            intrinsic_x, intrinsic_density, intrinsic_components, _, _ = _sample_voigt_band(
                lo_m, hi_m, thin_prepared, minimum_intervals=len(wavelength) - 1,
            )
            if len(intrinsic_x) == len(wavelength):
                break
            wavelength, density, components, window, omitted = _sample_voigt_band(
                lo_m, hi_m, prepared, minimum_intervals=len(intrinsic_x) - 1,
            )
    combined_summary = dict(broadened.summary)
    combined_summary["grid_intervals"] = len(wavelength) - 1
    combined_summary["window_integration_method"] = "voigt_window_area_v1"
    combined_summary["sampled_omitted_window_radiance_W_m2_sr"] = omitted
    if request.forward.observe:
        # The existing virtual detector has a constant, Gaussian ILSF and flat
        # response. Gaussian convolution adds variances exactly for each Voigt
        # line, including incident radiation outside the detector window.
        ilsf_sigma_m = request.instrument_fwhm_nm * 1e-9 / math.sqrt(8 * math.log(2))
        convolved = [
            (species, center, np.hypot(sigma, ilsf_sigma_m), gamma, power)
            for species, center, sigma, gamma, power in prepared
        ]
        obs_x, obs_y, obs_components, obs_area, obs_omitted = _sample_voigt_band(lo_m, hi_m, convolved)
        edges = np.linspace(lo_m, hi_m, request.pixel_count + 1)
        scale = request.exposure_s * request.conversion_counts_m2_sr_per_joule
        integrated = integrate_pixels(obs_x, obs_y, edges)
        expected = integrated * scale
        species_expected = {
            sp_key: (integrate_pixels(obs_x, obs_components[sp_key], edges) * scale).tolist()
            for sp_key in sorted(obs_components.keys())
        }
        saturated = digitize_array_counts(
            expected, full_well_counts=2**32 - 1, adc_bits=32, nonlinearity_curvature=0.0,
        )
        observation = (
            ((edges[1:] + edges[:-1]) * 0.5e9).tolist(),
            expected.tolist(),
            int(np.count_nonzero(saturated.saturated_mask)),
            species_expected,
        )
        combined_summary.update(
            observation_grid_intervals=len(obs_x) - 1,
            observation_window_radiance_W_m2_sr=obs_area,
            observation_sampled_omitted_window_radiance_W_m2_sr=obs_omitted,
            observation_sampled_window_radiance_W_m2_sr=float(np.sum(integrated)),
        )
    else:
        observation = ([], [], 0, {})
    return (
        wavelength, density, components, window, centers_nm, combined_summary, observation,
        intrinsic_density, intrinsic_components,
    )


_VoigtLines = tuple[str, NDArray[np.float64], NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]


def _sample_voigt_band(
    low: float, high: float, prepared: list[_VoigtLines], *, minimum_intervals: int = 2,
) -> tuple[NDArray[np.float64], NDArray[np.float64], dict[str, NDArray[np.float64]], float, float]:
    """Sample the Voigt sum with an explicit per-species omitted area budget."""
    intervals = minimum_intervals
    budget_fraction = 1e-10
    sampling_tolerance = 2e-4
    band_power = omitted_power = 0.0
    retained_area: dict[str, float] = {}
    retained = []
    for species, centers, sigma, gamma, power in prepared:
        areas = power * voigt_window_fraction(low, high, centers, sigma, gamma)
        total = float(np.sum(areas))
        band_power += total
        by_area = np.argsort(areas)
        omitted = int(np.searchsorted(np.cumsum(areas[by_area]), budget_fraction * total, side="right"))
        discarded_area = float(np.sum(areas[by_area[:omitted]]))
        omitted_power += discarded_area
        retained_area[species] = retained_area.get(species, 0.0) + total - discarded_area
        keep = by_area[omitted:]
        if not keep.size:
            continue
        center, s, g, strength = centers[keep], sigma[keep], gamma[keep], power[keep]
        distance = np.maximum(0.0, np.maximum(low - center, center - high))
        # Remote Lorentz wings vary on their distance to the window. A Gaussian
        # tail instead decays on the shorter local scale sigma**2 / distance.
        fwhm = voigt_fwhm_estimate(s, g)
        width = np.maximum(fwhm, distance)
        remote = distance > fwhm
        width[remote] = 0.25 * (fwhm + distance)[remote]
        edge_distance = np.minimum(np.abs(low - center), np.abs(high - center))
        gaussian_tail = ((g == 0) & (distance > 0)) | ((g <= s) & (edge_distance <= 12 * s))
        width[gaussian_tail] = np.minimum(
            width[gaussian_tail], 0.5 * s[gaussian_tail]**2 / (s + edge_distance)[gaussian_tail],
        )
        lorentz_edge = (g > s) & (edge_distance <= 4 * fwhm)
        width[lorentz_edge] = np.minimum(
            width[lorentz_edge], 0.5 * np.maximum(g, distance)[lorentz_edge],
        )
        intervals = max(intervals, math.ceil(16 * (high - low) / float(np.min(width))))
        retained.append((species, center, s, g, strength))
    while True:
        if intervals > 300_000:
            raise ValueError(f"physical_voigt_v1 requires {intervals} intervals (>300000 limit). Narrow the wavelength window.")
        wavelength = np.linspace(low, high, intervals + 1)
        components = {species: np.zeros_like(wavelength) for species, *_ in prepared}
        for species, centers, sigma, gamma, power in retained:
            for center, s, g, strength in zip(centers, sigma, gamma, power, strict=True):
                components[species] += strength * render_voigt_line(wavelength, float(center), float(s), float(g))
        if all(
            abs(float(np.trapezoid(components[species], wavelength)) - area)
            <= sampling_tolerance * max(area, np.finfo(np.float64).tiny)
            for species, area in retained_area.items()
        ):
            break
        intervals *= 2
    density = np.zeros_like(wavelength)
    for component in components.values():
        density += component
    return wavelength, density, components, band_power, omitted_power


def _cr_condition_identity(request: CRResearchRequest, dataset_sha256: str, *, legacy_rounded: bool) -> str:
    temp_policy = _effective_temperature_policy(request)
    is_specified = request.mode == "specified_state" or request.species_densities_m3 is not None
    has_state_ext = (
        request.gas_temperature_K is not None
        or request.pressure_Pa is not None
        or request.pressure_eos is not None
        or request.boundary is not None
        or is_specified
    )
    if temp_policy in CONTINUOUS_TEMPERATURE_POLICIES or has_state_ext:
        resolved_total = (
            float(sum(float(v) for v in request.species_densities_m3.values()))
            if is_specified and request.species_densities_m3 is not None
            else request.total_ar_m3
        )
        exact_state: list[Any] = [
            request.model_id, dataset_sha256, temp_policy, request.mode,
            request.te_eV, request.ne_m3, resolved_total,
        ]
        if is_specified and request.species_densities_m3 is not None:
            sp_map = {str(k): float(v) for k, v in request.species_densities_m3.items()}
            exact_state.append(
                [[sp, sp_map.get(sp, 0.0)] for sp in ("ArI", "ArII", "ArIII")]
            )
        if (
            request.gas_temperature_K is not None
            or request.pressure_Pa is not None
            or request.pressure_eos is not None
            or request.boundary is not None
        ):
            exact_state.extend([request.gas_temperature_K, request.pressure_Pa, request.pressure_eos])
        if request.boundary is not None:
            exact_state.append(request.boundary.model_dump(mode="json"))
            if (
                request.boundary.escape_factor_mode
                in ("voigt_slab_self_consistent_v1", "mewe_self_consistent_v1")
                and request.boundary.escape_length_m is None
            ):
                exact_state.append(request.los_m)
        if is_specified:
            tag = (
                "continuous-te-specified-state-v1"
                if temp_policy in CONTINUOUS_TEMPERATURE_POLICIES
                else "specified-state-v1"
            )
        elif temp_policy in CONTINUOUS_TEMPERATURE_POLICIES:
            tag = "continuous-te-state-v1"
        elif request.boundary is not None:
            tag = "open-boundary-v1"
        else:
            tag = "state-ext-v1"
        return sha256(json.dumps([tag, exact_state], separators=(",", ":")).encode()).hexdigest()
    state_id = condition_identity(
        model_id=request.model_id, dataset_sha256=dataset_sha256, mode=request.mode,
        te_eV=request.te_eV, ne_m3=request.ne_m3, total_ar_m3=request.total_ar_m3,
    )
    rounded_ne = None if request.ne_m3 is None else float(f"{request.ne_m3:.12g}")
    if not legacy_rounded and (
        request.te_eV != round(request.te_eV, 12)
        or request.ne_m3 != rounded_ne
        or request.total_ar_m3 != float(f"{request.total_ar_m3:.12g}")
    ):
        exact_state = [request.model_id, dataset_sha256, request.mode, request.te_eV,
                       request.ne_m3, request.total_ar_m3]
        state_id = sha256(json.dumps(["exact-state-v1", exact_state], separators=(",", ":")).encode()).hexdigest()
    return state_id


def _cr_spectrum_identities(
    request: CRResearchRequest, dataset_sha256: str, *, legacy_rounded: bool,
) -> tuple[str, str | None, str | None]:
    if request.forward is None:
        legacy = f"cr-research/1:{dataset_sha256}:{request.model_dump_json()}"
        return sha256(legacy.encode()).hexdigest(), None, None
    state_id = _cr_condition_identity(request, dataset_sha256, legacy_rounded=legacy_rounded)
    source_key: list[Any] = [
        request.forward.policy, state_id, "vacuum", request.los_m, request.min_nm, request.max_nm,
        request.gaussian_sigma_nm,
    ]
    if request.forward.policy == "physical_voigt_v1":
        source_key.extend([
            "voigt_window_area_v1", request.gas_temperature_K,
            request.forward.include_natural,
            request.forward.include_van_der_waals,
            request.forward.include_stark,
            request.forward.extra_lorentz_hwhm_nm,
        ])
    if request.forward.transfer is not None and request.forward.transfer != "optically_thin":
        source_key.extend([
            request.forward.transfer, request.gas_temperature_K,
            request.forward.include_natural,
            request.forward.include_van_der_waals,
            request.forward.include_stark,
            request.forward.extra_lorentz_hwhm_nm,
        ])
    source_id = sha256(json.dumps(source_key, separators=(",", ":")).encode()).hexdigest()
    if not request.forward.observe:
        return source_id, source_id, None
    instrument_key = [
        ("generic_flat_gaussian_voigt_v1" if request.forward.policy == "physical_voigt_v1"
         else "generic_flat_oes_v1"), source_id, request.instrument_fwhm_nm, request.pixel_count,
        request.exposure_s, request.conversion_counts_m2_sr_per_joule,
    ]
    instrument_id = sha256(json.dumps(instrument_key, separators=(",", ":")).encode()).hexdigest()
    return instrument_id, source_id, instrument_id


def optical_diagnostic_identity(source_id: str, options: CROpticalDiagnosticOptions) -> str:
    """Bind an optical diagnostic result to its source, method and requested components."""
    return sha256(f"optical-diagnostics/1:{source_id}:{options.model_dump_json()}".encode()).hexdigest()


def _calculate_optical_diagnostics(
    data: AtomicKineticDataset,
    request: CRResearchRequest,
    source_id: str,
    wavelength_m: NDArray[np.float64],
    populations: dict[str, float],
    ne_m3: float,
) -> CROpticalDiagnostics:
    options = request.optical_diagnostics
    assert options is not None
    levels = {level.level_id: level for level in data.snapshot.levels}
    continuum = None
    depth = None
    if options.continuum:
        density_by_species = {species.species_id: 0.0 for species in data.species}
        for level_id, population in populations.items():
            density_by_species[levels[level_id].species] += population
        free_free = np.zeros_like(wavelength_m)
        free_bound = np.zeros_like(wavelength_m)
        for species in data.species:
            if species.charge <= 0:
                continue
            result = electron_ion_continuum_spectrum(
                wavelength_m, wavelength_medium=WavelengthMedium.VACUUM,
                electron_density_m3=ne_m3, ion_density_m3=density_by_species[species.species_id],
                electron_temperature_eV=request.te_eV, line_of_sight_m=request.los_m,
                effective_ion_charge=species.charge,
            )
            free_free += result.free_free_W_m2_sr_m
            free_bound += result.free_bound_W_m2_sr_m
        continuum = CRContinuumDiagnostic(
            free_free_W_m2_sr_nm=(free_free * 1e-9).tolist(),
            approximate_free_bound_W_m2_sr_nm=(free_bound * 1e-9).tolist(),
            integrated_free_free_W_m2_sr=float(np.trapezoid(free_free, wavelength_m)),
            integrated_approximate_free_bound_W_m2_sr=float(np.trapezoid(free_bound, wavelength_m)),
        )
    if options.signed_line_depth:
        assert request.gas_temperature_K is not None and request.forward is not None
        low_m, high_m = request.min_nm * 1e-9, request.max_nm * 1e-9
        transition_ids: list[str] = []
        centers_nm: list[float] = []
        depths: list[float] = []
        neutral = sum(value for key, value in populations.items() if levels[key].species == "ArI")
        for medium in WavelengthMedium:
            transitions = [tr for tr in data.snapshot.transitions if tr.wavelength_medium is medium]
            if not transitions:
                continue
            centers, _ = line_centers_for_medium(transitions, WavelengthMedium.VACUUM)
            mask = (centers >= low_m) & (centers <= high_m)
            centers = centers[mask]
            selected = [transitions[i] for i in np.flatnonzero(mask)]
            if not selected:
                continue
            widths = compute_cr_physical_broadening(
                data, selected, centers, gas_temperature_K=request.gas_temperature_K,
                neutral_ar_density_m3=neutral, electron_density_m3=ne_m3,
                electron_temperature_eV=request.te_eV,
                include_natural=request.forward.include_natural is not False,
                include_van_der_waals=request.forward.include_van_der_waals is not False,
                include_stark=request.forward.include_stark is True,
                extra_lorentz_hwhm_nm=request.forward.extra_lorentz_hwhm_nm or 0.0,
            )
            values = signed_line_center_optical_depth(
                centers, np.asarray([tr.einstein_a_s for tr in selected]),
                np.asarray([populations[tr.lower_level_id] for tr in selected]),
                np.asarray([populations[tr.upper_level_id] for tr in selected]),
                np.asarray([levels[tr.upper_level_id].degeneracy / levels[tr.lower_level_id].degeneracy for tr in selected]),
                widths.sigma_m, widths.gamma_m, request.los_m,
            )
            transition_ids.extend(tr.transition_id for tr in selected)
            centers_nm.extend((centers * 1e9).tolist())
            depths.extend(values.tolist())
        depth = CRLineDepthDiagnostic(
            transition_ids=transition_ids, vacuum_centers_nm=centers_nm, signed_line_center_depth=depths,
            negative_depth_count=sum(value < 0 for value in depths),
            above_advisory_count=sum(value > 0.1 for value in depths),
        )
    return CROpticalDiagnostics(
        diagnostic_identity=optical_diagnostic_identity(source_id, options),
        continuum=continuum, line_depth=depth,
    )


_SLAB_SUMMARY_LINES: tuple[tuple[str, str], ...] = (
    ("ArI_811p75", "rad:ArI:T07->ArI:T02"),
    ("ArI_750p59", "rad:ArI:T15->ArI:T05"),
    ("ArI_763p72", "rad:ArI:T10->ArI:T02"),
    ("ArI_912p55", "rad:ArI:T06->ArI:T02"),
    ("ArII_434p93", "rad:ArII:T27->ArII:T08"),
    ("ArII_480p74", "rad:ArII:T24->ArII:T08"),
)


def _group_transitions_with_vacuum_centers(
    data: AtomicKineticDataset,
    predicate: Any | None = None,
) -> list[tuple[Any, NDArray[np.float64]]]:
    groups: list[tuple[Any, NDArray[np.float64]]] = []
    for medium in WavelengthMedium:
        selected = [
            tr for tr in data.snapshot.transitions
            if tr.wavelength_medium is medium and (predicate is None or predicate(tr))
        ]
        if not selected:
            continue
        centers, _ = line_centers_for_medium(selected, WavelengthMedium.VACUUM)
        groups.append((selected, centers))
    return groups


def _build_escape_evaluator(
    data: AtomicKineticDataset,
    request: CRResearchRequest,
    *,
    ne_m3: float,
) -> EscapeEvaluator:
    assert request.boundary is not None and request.gas_temperature_K is not None
    levels = {level.level_id: level for level in data.snapshot.levels}
    ar1_ids = [lv.level_id for lv in data.snapshot.levels if lv.species == "ArI"]
    if request.boundary.trapping_scope == "vuv_resonance_4s":
        allowed = {DEFAULT_RESONANCE_1S4_ID, DEFAULT_RESONANCE_1S2_ID}
        groups = _group_transitions_with_vacuum_centers(data, lambda tr: tr.transition_id in allowed)
    else:
        groups = _group_transitions_with_vacuum_centers(
            data,
            lambda tr: (
                levels[tr.upper_level_id].species == "ArI"
                and tr.lower_level_id in LOWER_TRAPPING_LEVEL_IDS
            ),
        )
    escape_length_m = (
        float(request.boundary.escape_length_m)
        if request.boundary.escape_length_m is not None
        else 0.5 * float(request.los_m)
    )
    use_voigt = request.boundary.escape_factor_mode == "voigt_slab_self_consistent_v1"
    fwd = request.forward
    inc_nat = True if fwd is None or fwd.include_natural is None else fwd.include_natural
    inc_vdw = True if fwd is None or fwd.include_van_der_waals is None else fwd.include_van_der_waals
    inc_stark = False if fwd is None or fwd.include_stark is None else fwd.include_stark
    extra_nm = 0.0 if fwd is None or fwd.extra_lorentz_hwhm_nm is None else fwd.extra_lorentz_hwhm_nm
    tg_k = float(request.gas_temperature_K)

    prepared = [
        (
            selected,
            centers,
            np.asarray([tr.einstein_a_s for tr in selected], dtype=np.float64),
            np.asarray(
                [levels[tr.upper_level_id].degeneracy / levels[tr.lower_level_id].degeneracy for tr in selected],
                dtype=np.float64,
            ),
        )
        for selected, centers in groups
    ]

    def evaluator(pop_map: Mapping[str, float]) -> dict[str, tuple[float, float]]:
        neutral = sum(float(pop_map.get(sid, 0.0)) for sid in ar1_ids)
        result: dict[str, tuple[float, float]] = {}
        for selected, centers, a_vals, weight_ratio in prepared:
            widths = compute_cr_physical_broadening(
                data, selected, centers,
                gas_temperature_K=tg_k,
                neutral_ar_density_m3=neutral,
                electron_density_m3=ne_m3,
                electron_temperature_eV=request.te_eV,
                include_natural=inc_nat,
                include_van_der_waals=inc_vdw,
                include_stark=inc_stark,
                extra_lorentz_hwhm_nm=extra_nm,
            )
            tau0 = signed_line_center_optical_depth(
                centers, a_vals,
                np.asarray([pop_map.get(tr.lower_level_id, 0.0) for tr in selected], dtype=np.float64),
                np.asarray([pop_map.get(tr.upper_level_id, 0.0) for tr in selected], dtype=np.float64),
                weight_ratio, widths.sigma_m, widths.gamma_m, escape_length_m,
            )
            if use_voigt:
                betas = voigt_slab_escape_factor(tau0, widths.sigma_m, widths.gamma_m)
                for tr, beta_val, tau_val in zip(selected, betas, tau0, strict=True):
                    result[tr.transition_id] = (float(beta_val), float(tau_val))
            else:
                for tr, tau_val in zip(selected, tau0, strict=True):
                    result[tr.transition_id] = (mewe_escape_factor(float(tau_val)), float(tau_val))
        return result

    return evaluator


def _apply_uniform_slab_isolated_transfer(
    data: AtomicKineticDataset,
    request: CRResearchRequest,
    thin_radiance: Mapping[str, float],
    populations: Mapping[str, float],
    *,
    neutral_ar_density_m3: float,
    electron_density_m3: float,
) -> tuple[dict[str, float], dict[str, Any]]:
    assert request.forward is not None and request.gas_temperature_K is not None
    levels = {level.level_id: level for level in data.snapshot.levels}
    inc_nat = request.forward.include_natural is not False
    inc_vdw = request.forward.include_van_der_waals is not False
    inc_stark = request.forward.include_stark is True
    extra_nm = request.forward.extra_lorentz_hwhm_nm or 0.0
    emergent = dict(thin_radiance)
    theta_by_id: dict[str, float] = {}
    tau0_by_id: dict[str, float] = {}
    max_tau0 = 0.0
    thick_count = 0
    inverted_count = 0
    for selected, centers in _group_transitions_with_vacuum_centers(data):
        widths = compute_cr_physical_broadening(
            data, selected, centers,
            gas_temperature_K=request.gas_temperature_K,
            neutral_ar_density_m3=neutral_ar_density_m3,
            electron_density_m3=electron_density_m3,
            electron_temperature_eV=request.te_eV,
            include_natural=inc_nat,
            include_van_der_waals=inc_vdw,
            include_stark=inc_stark,
            extra_lorentz_hwhm_nm=extra_nm,
        )
        tau0 = signed_line_center_optical_depth(
            centers,
            np.asarray([tr.einstein_a_s for tr in selected], dtype=np.float64),
            np.asarray([populations[tr.lower_level_id] for tr in selected], dtype=np.float64),
            np.asarray([populations[tr.upper_level_id] for tr in selected], dtype=np.float64),
            np.asarray(
                [levels[tr.upper_level_id].degeneracy / levels[tr.lower_level_id].degeneracy for tr in selected],
                dtype=np.float64,
            ),
            widths.sigma_m, widths.gamma_m, request.los_m,
        )
        thetas = voigt_slab_escape_factor(tau0, widths.sigma_m, widths.gamma_m)
        for tr, tau_val, theta_val in zip(selected, tau0, thetas, strict=True):
            t_f = float(tau_val)
            th_f = float(theta_val)
            tau0_by_id[tr.transition_id] = t_f
            theta_by_id[tr.transition_id] = th_f
            emergent[tr.transition_id] = float(thin_radiance[tr.transition_id]) * th_f
            if t_f > max_tau0:
                max_tau0 = t_f
            if t_f > 0.1:
                thick_count += 1
            if t_f < 0.0:
                inverted_count += 1

    key_transmission = {
        label: {
            "transition_id": tid,
            "tau0": tau0_by_id[tid],
            "transmission": theta_by_id[tid],
            "thin_radiance_W_m2_sr": float(thin_radiance[tid]),
            "emergent_radiance_W_m2_sr": float(emergent[tid]),
        }
        for label, tid in _SLAB_SUMMARY_LINES
        if tid in emergent
    }
    return emergent, {
        "transfer_mode": "uniform_slab_isolated_v1",
        "discrete_line_fields_transfer": "emergent_isolated_line",
        "thin_full_line_radiance_W_m2_sr": float(sum(thin_radiance.values())),
        "emergent_full_line_radiance_W_m2_sr": float(sum(emergent.values())),
        "max_line_center_optical_depth": float(max_tau0),
        "optically_thick_line_count": thick_count,
        "inverted_line_count": inverted_count,
        "key_line_transmission": key_transmission,
        "simulation_assumption_only": True,
    }


def _apply_uniform_slab_grid_transfer(
    data: AtomicKineticDataset,
    request: CRResearchRequest,
    wavelength_m: NDArray[np.float64],
    thin_density: NDArray[np.float64],
    components: Mapping[str, NDArray[np.float64]],
    populations: Mapping[str, float],
    *,
    neutral_ar_density_m3: float,
    electron_density_m3: float,
) -> tuple[NDArray[np.float64], dict[str, NDArray[np.float64]], dict[str, Any]]:
    assert request.forward is not None and request.gas_temperature_K is not None
    lo_m, hi_m = request.min_nm * 1e-9, request.max_nm * 1e-9
    margin_m = 2.0e-9
    levels = {level.level_id: level for level in data.snapshot.levels}
    inc_nat = request.forward.include_natural is not False
    inc_vdw = request.forward.include_van_der_waals is not False
    inc_stark = request.forward.include_stark is True
    extra_nm = request.forward.extra_lorentz_hwhm_nm or 0.0
    tau_grid = np.zeros_like(wavelength_m, dtype=np.float64)
    prefactor = request.los_m / (8.0 * math.pi * float(speed_of_light))
    thick_count = 0
    inverted_count = 0
    max_tau0 = 0.0
    tau0_by_id: dict[str, float] = {}
    for selected, centers in _group_transitions_with_vacuum_centers(data):
        mask = (centers >= lo_m - margin_m) & (centers <= hi_m + margin_m)
        if not np.any(mask):
            continue
        sub_centers = centers[mask]
        sub_tr = [selected[i] for i in np.flatnonzero(mask)]
        widths = compute_cr_physical_broadening(
            data, sub_tr, sub_centers,
            gas_temperature_K=request.gas_temperature_K,
            neutral_ar_density_m3=neutral_ar_density_m3,
            electron_density_m3=electron_density_m3,
            electron_temperature_eV=request.te_eV,
            include_natural=inc_nat,
            include_van_der_waals=inc_vdw,
            include_stark=inc_stark,
            extra_lorentz_hwhm_nm=extra_nm,
        )
        lower_n = np.asarray([populations[tr.lower_level_id] for tr in sub_tr], dtype=np.float64)
        upper_n = np.asarray([populations[tr.upper_level_id] for tr in sub_tr], dtype=np.float64)
        weight_ratio = np.asarray(
            [levels[tr.upper_level_id].degeneracy / levels[tr.lower_level_id].degeneracy for tr in sub_tr],
            dtype=np.float64,
        )
        a_vals = np.asarray([tr.einstein_a_s for tr in sub_tr], dtype=np.float64)
        tau0 = signed_line_center_optical_depth(
            sub_centers, a_vals, lower_n, upper_n, weight_ratio,
            widths.sigma_m, widths.gamma_m, request.los_m,
        )
        pop_diff = weight_ratio * lower_n - upper_n
        for tr, c_m, a_s, diff, s_m, g_m, t0 in zip(
            sub_tr, sub_centers, a_vals, pop_diff, widths.sigma_m, widths.gamma_m, tau0, strict=True,
        ):
            t0_f = float(t0)
            tau0_by_id[tr.transition_id] = t0_f
            if t0_f > max_tau0:
                max_tau0 = t0_f
            if t0_f > 0.1:
                thick_count += 1
            if t0_f < 0.0:
                inverted_count += 1
                continue
            if diff <= 0.0:
                continue
            tau_grid += (prefactor * float(c_m) ** 4 * float(a_s) * float(diff)) * render_voigt_line(
                wavelength_m, float(c_m), float(s_m), float(g_m),
            )

    transfer = propagate_uniform_slab_on_grid(
        wavelength_m, thin_density, tau_grid, wavelength_medium=WavelengthMedium.VACUUM,
    )
    slab_factor = np.divide(-np.expm1(-tau_grid), tau_grid, out=np.ones_like(tau_grid), where=tau_grid > 0)
    emergent_components = {key: value * slab_factor for key, value in components.items()}
    thin_window = float(np.trapezoid(thin_density, wavelength_m))
    emergent_window = float(np.trapezoid(transfer.emergent_spectral_radiance, wavelength_m))
    return transfer.emergent_spectral_radiance, emergent_components, {
        "transfer_mode": "uniform_slab_grid_v1",
        "thin_window_radiance_W_m2_sr": thin_window,
        "emergent_window_radiance_W_m2_sr": emergent_window,
        "max_grid_optical_depth": float(np.max(tau_grid)) if tau_grid.size else 0.0,
        "max_line_center_optical_depth": float(max_tau0),
        "optically_thick_line_count": thick_count,
        "inverted_line_count": inverted_count,
        "window_tau0_by_transition": {
            label: tau0_by_id[tid] for label, tid in _SLAB_SUMMARY_LINES if tid in tau0_by_id
        },
        "discrete_line_fields_transfer": "optically_thin",
        "analytic_window_radiance_basis": "optically_thin",
        "simulation_assumption_only": True,
    }


def _build_charge_balance_diagnostics(
    data: AtomicKineticDataset,
    *,
    populations: Mapping[str, float],
    ne_m3: float,
    mode: str,
    model_scope: str,
    is_open_boundary: bool,
) -> CRChargeBalanceDiagnostics:
    levels = {level.level_id: level for level in data.snapshot.levels}
    species_density: dict[str, float] = {sp.species_id: 0.0 for sp in data.species}
    for level_id, pop in populations.items():
        sp_id = levels[level_id].species
        species_density[sp_id] = species_density.get(sp_id, 0.0) + float(pop)
    ion_charge = float(sum(float(sp.charge) * species_density.get(sp.species_id, 0.0) for sp in data.species))
    ne_val = float(ne_m3)
    residual = ion_charge - ne_val
    ratio = ion_charge / max(ne_val, 1.0e-300)
    rel_err = abs(residual) / max(ne_val, 1.0e-300)
    satisfied = rel_err <= QUASINEUTRAL_RTOL
    is_specified = mode == "specified_state"
    regime: Literal["specified_state", "coupled_cr_closed", "coupled_cr_open_boundary"] = (
        "specified_state"
        if is_specified
        else ("coupled_cr_open_boundary" if is_open_boundary else "coupled_cr_closed")
    )
    if model_scope != "full_coupled_cr":
        status: Literal[
            "quasineutral_solved",
            "quasineutral_satisfied",
            "non_quasineutral_coupled_cr",
            "non_quasineutral_specified_state",
            "not_applicable_single_species_model",
        ] = "not_applicable_single_species_model"
        note = "Single-species internal comparison model does not provide cross-charge neutrality."
    elif mode == "quasineutral":
        status = "quasineutral_solved"
        note = "Electron density solved self-consistently to satisfy quasineutrality."
    elif is_specified:
        status = "quasineutral_satisfied" if satisfied else "non_quasineutral_specified_state"
        note = (
            "Externally specified species densities satisfy quasineutrality within tolerance."
            if satisfied
            else "Externally specified species densities do not match ne_m3 within tolerance."
        )
    else:
        status = "quasineutral_satisfied" if satisfied else "non_quasineutral_coupled_cr"
        note = (
            "Coupled CR fixed_ne solution satisfies quasineutrality within tolerance."
            if satisfied
            else (
                "Coupled CR fixed_ne solution violates quasineutrality; "
                "do not treat it as a self-consistent discharge condition."
            )
        )
    return CRChargeBalanceDiagnostics(
        forward_regime=regime,
        electron_density_m3=ne_val,
        ion_charge_density_m3=ion_charge,
        charge_density_residual_m3=residual,
        charge_balance_ratio_ni_over_ne=ratio,
        charge_neutrality_relative_error=rel_err,
        quasineutral_rtol=QUASINEUTRAL_RTOL,
        quasineutral_satisfied=satisfied,
        status=status,
        note=note,
    )


def _build_state_constraint_summary(
    data: AtomicKineticDataset,
    *,
    populations: Mapping[str, float],
    total_ar_m3: float,
    mode: str,
    model_scope: str,
    is_open_boundary: bool,
    specified_diag: Mapping[str, Any] | None,
) -> CRStateConstraintSummary:
    levels = {level.level_id: level for level in data.snapshot.levels}
    densities: dict[str, float] = {sp.species_id: 0.0 for sp in data.species}
    for level_id, pop in populations.items():
        sp_id = levels[level_id].species
        densities[sp_id] = densities.get(sp_id, 0.0) + float(pop)
    is_specified = mode == "specified_state"
    regime: Literal["specified_state", "coupled_cr_closed", "coupled_cr_open_boundary"] = (
        "specified_state"
        if is_specified
        else ("coupled_cr_open_boundary" if is_open_boundary else "coupled_cr_closed")
    )
    if is_specified:
        assert specified_diag is not None
        excluded_count = int(specified_diag["excluded_cross_charge_process_count"])
        excluded_kinds = {str(k): int(v) for k, v in specified_diag["excluded_cross_charge_kinds"].items()}
        per_res = {str(k): float(v) for k, v in specified_diag["per_species_matrix_normalized_residual"].items()}
        per_err = {str(k): float(v) for k, v in specified_diag["per_species_density_relative_error"].items()}
        return CRStateConstraintSummary(
            forward_regime=regime,
            mode=mode,
            total_argon_density_m3=float(total_ar_m3),
            species_densities_m3={k: float(v) for k, v in sorted(densities.items())},
            species_totals_externally_fixed=True,
            cross_charge_processes_active=False,
            excluded_cross_charge_process_count=excluded_count,
            excluded_cross_charge_kinds=excluded_kinds,
            per_species_matrix_normalized_residual=per_res,
            per_species_density_relative_error=per_err,
            constraint_description=(
                "Each charge-state density is fixed externally; cross-charge ionization and "
                "recombination processes are decoupled and only intra-species level balance is solved."
            ),
        )
    if model_scope != "full_coupled_cr":
        return CRStateConstraintSummary(
            forward_regime=regime,
            mode=mode,
            total_argon_density_m3=float(total_ar_m3),
            species_densities_m3={k: float(v) for k, v in sorted(densities.items())},
            species_totals_externally_fixed=True,
            cross_charge_processes_active=False,
            excluded_cross_charge_process_count=0,
            excluded_cross_charge_kinds={},
            per_species_matrix_normalized_residual=None,
            per_species_density_relative_error=None,
            constraint_description=(
                "Single-species internal comparison model: the target species total density is "
                "fixed externally with no cross-charge ionization/recombination closure."
            ),
        )
    return CRStateConstraintSummary(
        forward_regime=regime,
        mode=mode,
        total_argon_density_m3=float(total_ar_m3),
        species_densities_m3={k: float(v) for k, v in sorted(densities.items())},
        species_totals_externally_fixed=False,
        cross_charge_processes_active=True,
        excluded_cross_charge_process_count=0,
        excluded_cross_charge_kinds={},
        per_species_matrix_normalized_residual=None,
        per_species_density_relative_error=None,
        constraint_description=(
            "Coupled cross-charge CR system solves species fractions and internal level populations "
            "jointly under total argon nucleus conservation."
            if not is_open_boundary
            else (
                "Coupled cross-charge CR system with open-boundary wall recycling and/or radiation "
                "trapping solves species fractions and internal populations under nucleus conservation."
            )
        ),
    )


def _build_species_spectral_summary(
    data: AtomicKineticDataset,
    *,
    wavelength: NDArray[np.float64],
    components: Mapping[str, NDArray[np.float64]],
    intrinsic_components: Mapping[str, NDArray[np.float64]],
    radiance_by_id: Mapping[str, float],
    centers_nm: Mapping[str, float],
    populations: Mapping[str, float],
    fractions: Mapping[str, float],
    total_ar_m3: float,
    los_m: float,
    species_expected_counts: Mapping[str, list[float]] | None,
) -> dict[str, CRSpeciesSpectralSummary]:
    levels = {level.level_id: level for level in data.snapshot.levels}
    species_order = sorted(components.keys())
    line_total_count: dict[str, int] = {sp: 0 for sp in species_order}
    line_window_count: dict[str, int] = {sp: 0 for sp in species_order}
    full_line_rad: dict[str, float] = {sp: 0.0 for sp in species_order}
    for tr in data.snapshot.transitions:
        sp = levels[tr.upper_level_id].species
        if sp not in line_total_count:
            continue
        line_total_count[sp] += 1
        full_line_rad[sp] += float(radiance_by_id.get(tr.transition_id, 0.0))
        if tr.transition_id in centers_nm:
            line_window_count[sp] += 1
    sampled_by_sp = {sp: float(np.trapezoid(components[sp], wavelength)) for sp in species_order}
    total_sampled = float(sum(sampled_by_sp.values()))
    densities_by_sp: dict[str, float] = {sp: 0.0 for sp in species_order}
    for lv_id, pop in populations.items():
        sp = levels[lv_id].species
        if sp in densities_by_sp:
            densities_by_sp[sp] += float(pop)
    summaries: dict[str, CRSpeciesSpectralSummary] = {}
    for sp in species_order:
        rad_arr = components[sp] * 1e-9
        em_arr = intrinsic_components[sp] / los_m * 1e-9
        peak_em = float(em_arr.max()) if em_arr.size else 0.0
        if rad_arr.size:
            peak_idx = int(np.argmax(rad_arr))
            peak_rad = float(rad_arr[peak_idx])
            peak_wl = float(wavelength[peak_idx] * 1e9) if peak_rad > 0.0 else None
        else:
            peak_rad = 0.0
            peak_wl = None
        inst_arr = species_expected_counts.get(sp) if species_expected_counts is not None else None
        summaries[sp] = CRSpeciesSpectralSummary(
            species=sp,
            number_density_m3=densities_by_sp[sp],
            density_fraction=float(fractions.get(sp, densities_by_sp[sp] / max(total_ar_m3, 1.0e-300))),
            line_count_total=line_total_count[sp],
            line_count_in_window=line_window_count[sp],
            peak_emissivity_W_m3_sr_nm=peak_em,
            peak_radiance_W_m2_sr_nm=peak_rad,
            peak_wavelength_nm=peak_wl,
            sampled_window_radiance_W_m2_sr=sampled_by_sp[sp],
            full_line_radiance_W_m2_sr=full_line_rad[sp],
            radiance_share_of_window=(sampled_by_sp[sp] / total_sampled if total_sampled > 0.0 else None),
            instrument_peak_counts=(float(max(inst_arr, default=0.0)) if inst_arr is not None else None),
            instrument_total_counts=(float(sum(inst_arr)) if inst_arr is not None else None),
        )
    return summaries


def run_cr_research_spectrum(
    request: CRResearchRequest, *, asset_root: Path | str | None = None,
    registry_path: Path | None = None, loaded: LoadedCRResearchModel | None = None,
    precomputed_state: PrecomputedCRState | None = None,
) -> CRResearchResult:
    """Return source radiance, virtual detector expectation and model-bound quality status."""
    model = loaded or load_cr_research_model(
        request.model_id, asset_root=asset_root, registry_path=registry_path,
    )
    entry, data = model.entry, model.dataset
    if request.model_id != entry["model_id"]:
        raise ValueError("loaded research model does not match the requested model id")
    model_scope = str(entry.get("model_scope", "full_coupled_cr"))
    supported_modes = [str(value) for value in entry.get("supported_modes", DEFAULT_SUPPORTED_MODES)]
    is_specified_state = request.mode == "specified_state"
    if request.optical_diagnostics is not None and model_scope != "full_coupled_cr":
        raise ValueError("optical diagnostics require a full coupled argon CR model")
    if request.boundary is not None and model_scope != "full_coupled_cr":
        raise ValueError("open-boundary DCMS mode requires a full coupled argon CR model")
    if is_specified_state:
        if model_scope != "full_coupled_cr" or "fixed_ne" not in supported_modes:
            raise ValueError(
                f"mode 'specified_state' is not supported for model {request.model_id}; "
                "requires a full coupled argon CR model supporting fixed_ne"
            )
    elif request.mode not in supported_modes:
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
        if (
            request.boundary is not None
            and request.boundary.hot_electron_temperature_eV is not None
            and not lo <= float(request.boundary.hot_electron_temperature_eV) <= hi
        ):
            raise ValueError(
                f"hot electron temperature {float(request.boundary.hot_electron_temperature_eV):g} eV "
                f"outside hard domain [{lo:g}, {hi:g}] eV for model {request.model_id}"
            )
    temp_policy = _effective_temperature_policy(request)
    is_continuous_te = temp_policy in CONTINUOUS_TEMPERATURE_POLICIES
    is_open_boundary = request.boundary is not None
    if is_specified_state:
        assert request.species_densities_m3 is not None
        resolved_total_ar_m3 = float(sum(float(v) for v in request.species_densities_m3.values()))
        state_conversion: dict[str, Any] | None = None
        match: dict[str, Any] = {
            "applicability_status": "SPECIFIED_STATE_INTERNAL_CR_FORWARD",
            "applicability_basis": "externally_specified_species_densities_decoupled_internal_cr",
            "truncation_passed": None,
            "adjacent_update_passed": None,
            "observed_truncation_differences": None,
            "observed_net_flux_abs_differences_m3_s": None,
            "matched_row": None,
            "in_primary_applicability_domain": False,
            "scanned_condition": False,
        }
    else:
        resolved_total_ar_m3, state_conversion = _resolve_total_ar_density(request, data, temp_policy)
        identity = _Condition(
            mode=request.mode, te_eV=request.te_eV, ne_m3=request.ne_m3,
            total_ar_m3=resolved_total_ar_m3,
        )
        match = match_condition(entry, **identity)
    start = time.perf_counter()
    boundary_diagnostics: dict[str, Any] | None = None
    specified_diag: dict[str, Any] | None = None
    expected_boundary_json = request.boundary.model_dump_json() if request.boundary is not None else None
    if precomputed_state is not None:
        if (
            precomputed_state.dataset_sha256 != str(entry["dataset_sha256"])
            or precomputed_state.mode != request.mode
            or not math.isclose(precomputed_state.te_eV, float(request.te_eV), rel_tol=0.0, abs_tol=0.0)
            or (
                request.ne_m3 is not None
                and not math.isclose(precomputed_state.ne_m3, float(request.ne_m3), rel_tol=0.0, abs_tol=0.0)
            )
            or precomputed_state.temperature_policy != temp_policy
            or precomputed_state.boundary_json != expected_boundary_json
            or not math.isclose(precomputed_state.total_ar_m3, resolved_total_ar_m3, rel_tol=1e-12, abs_tol=0.0)
        ):
            raise ValueError("precomputed_state does not match requested model, state, policy, or boundary")
        solved = precomputed_state.solved
        if (
            solved.get("mode") != request.mode
            or not math.isclose(float(solved["te_eV"]), precomputed_state.te_eV, rel_tol=0.0, abs_tol=0.0)
            or not math.isclose(float(solved["ne_m3"]), precomputed_state.ne_m3, rel_tol=0.0, abs_tol=0.0)
            or not math.isclose(float(solved["total_ar_m3"]), precomputed_state.total_ar_m3, rel_tol=1e-12, abs_tol=0.0)
        ):
            raise ValueError("precomputed_state payload does not match its declared metadata")
        if precomputed_state.state_conversion is not None:
            state_conversion = precomputed_state.state_conversion
        if request.boundary is not None:
            raw_bd = solved.get("boundary_diagnostics")
            if not isinstance(raw_bd, dict):
                raise ValueError("precomputed_state missing boundary_diagnostics for open-boundary request")
            boundary_diagnostics = dict(raw_bd)
        if is_specified_state:
            raw_sd = solved.get("specified_state_diagnostics")
            if not isinstance(raw_sd, dict):
                raise ValueError("precomputed_state missing specified_state_diagnostics")
            assert request.species_densities_m3 is not None
            resolved_sd = raw_sd.get("resolved_species_densities_m3", {})
            req_sp_map: dict[str, float] = {
                str(k): float(v) for k, v in request.species_densities_m3.items()
            }
            known_sp_ids = {sp.species_id for sp in data.species}
            for k_str, v_flt in req_sp_map.items():
                if k_str not in known_sp_ids and v_flt > 0.0:
                    raise ValueError(f"unknown species in species_densities_m3: {k_str}")
            for sp in data.species:
                expected_sp_d = req_sp_map.get(sp.species_id, 0.0)
                if not math.isclose(float(resolved_sd.get(sp.species_id, -1.0)), expected_sp_d, rel_tol=1e-12, abs_tol=0.0):
                    raise ValueError("precomputed_state species_densities_m3 does not match request")
            specified_diag = dict(raw_sd)
        metrics = compute_cr_metrics(
            data,
            solved,
            model_state_roles(entry, data),
            los_m=request.los_m,
            temperature_policy=temp_policy,
            process_flux_source_id=entry.get("process_flux_source_id"),
        )
        metrics["temperature_evaluation_diagnostics"] = solved.get("temperature_evaluation_diagnostics")
    elif is_specified_state:
        assert request.ne_m3 is not None and request.species_densities_m3 is not None
        escape_eval = (
            _build_escape_evaluator(data, request, ne_m3=float(request.ne_m3))
            if (
                request.boundary is not None
                and request.boundary.escape_factor_mode
                in ("voigt_slab_self_consistent_v1", "mewe_self_consistent_v1")
                and float(request.species_densities_m3.get("ArI", 0.0)) > 0.0
            )
            else None
        )
        known_sp_ids = {sp.species_id for sp in data.species}
        solver_sp_map = {
            str(k): float(v)
            for k, v in request.species_densities_m3.items()
            if str(k) in known_sp_ids or float(v) > 0.0
        }
        solved = solve_atomic_kinetic_dataset_specified_species(
            data,
            te_eV=request.te_eV,
            ne_m3=float(request.ne_m3),
            species_densities_m3=solver_sp_map,
            temperature_policy=temp_policy,
            boundary=request.boundary,
            escape_evaluator=escape_eval,
        )
        specified_diag = solved.get("specified_state_diagnostics")
        boundary_diagnostics = solved.get("boundary_diagnostics")
        metrics = compute_cr_metrics(
            data,
            solved,
            model_state_roles(entry, data),
            los_m=request.los_m,
            temperature_policy=temp_policy,
            process_flux_source_id=entry.get("process_flux_source_id"),
        )
        metrics["temperature_evaluation_diagnostics"] = solved.get("temperature_evaluation_diagnostics")
    elif request.boundary is not None:
        assert request.ne_m3 is not None
        escape_eval = (
            _build_escape_evaluator(data, request, ne_m3=float(request.ne_m3))
            if request.boundary.escape_factor_mode
            in ("voigt_slab_self_consistent_v1", "mewe_self_consistent_v1")
            else None
        )
        solved = solve_atomic_kinetic_dataset_open_boundary(
            data,
            te_eV=request.te_eV,
            ne_m3=float(request.ne_m3),
            total_ar_m3=resolved_total_ar_m3,
            boundary=request.boundary,
            temperature_policy=temp_policy,
            escape_evaluator=escape_eval,
        )
        boundary_diagnostics = solved.get("boundary_diagnostics")
        metrics = compute_cr_metrics(
            data,
            solved,
            model_state_roles(entry, data),
            los_m=request.los_m,
            temperature_policy=temp_policy,
            process_flux_source_id=entry.get("process_flux_source_id"),
        )
        metrics["temperature_evaluation_diagnostics"] = solved.get("temperature_evaluation_diagnostics")
    else:
        metrics = solve_and_measure(
            data, roles=model_state_roles(entry, data), los_m=request.los_m,
            temperature_policy=temp_policy, process_flux_source_id=entry.get("process_flux_source_id"),
            **identity,
        )
    solve_s = time.perf_counter() - start
    eval_diag = metrics.get("temperature_evaluation_diagnostics") or {}
    on_all_nodes = eval_diag.get("on_all_nodes")
    acceptance = metrics.get("solution_acceptance")
    if not isinstance(acceptance, dict):
        raise ValueError("CR numerical solution failed validation: missing solver acceptance")
    require_solution_acceptance(acceptance, mode=request.mode)
    start = time.perf_counter()
    thin_radiance = thin_line_radiances(data, metrics["populations_m3"], line_of_sight_m=request.los_m)
    radiance = thin_radiance
    transfer_mode = request.forward.transfer if request.forward is not None else None
    transfer_summary: dict[str, Any] | None = None
    n_ar1_solved = float(
        sum(
            float(metrics["populations_m3"].get(lv.level_id, 0.0))
            for lv in data.snapshot.levels
            if lv.species == "ArI"
        )
    )
    if transfer_mode == "uniform_slab_isolated_v1":
        radiance, transfer_summary = _apply_uniform_slab_isolated_transfer(
            data, request, radiance, metrics["populations_m3"],
            neutral_ar_density_m3=n_ar1_solved,
            electron_density_m3=float(metrics["ne_m3"]),
        )
    observation_id, source_id, instrument_id = cr_spectrum_identities(request, entry["dataset_sha256"])
    diagnostics = None
    forward = None
    centers_nm: dict[str, float] = {}
    emission: dict[str, float] = {}
    species: dict[str, str] = {}
    if source_id is None:
        theory_x, theory_y, pixel_x, expected, saturated = _make_spectrum(data, radiance, request)
    else:
        broadening_summary: dict[str, Any] | None = None
        pixel_x, expected, saturated = [], [], 0
        species_expected: dict[str, list[float]] = {}
        thin_window_sum = 0.0
        if request.forward is not None and request.forward.policy == "physical_voigt_v1":
            (
                wavelength, density, components, window, centers_nm, broadening_summary, observation,
                intrinsic_density, intrinsic_components,
            ) = _render_source_voigt(
                data, radiance, request,
                neutral_ar_density_m3=n_ar1_solved,
                electron_density_m3=float(metrics["ne_m3"]),
                intrinsic_radiance_by_id=thin_radiance if transfer_mode == "uniform_slab_isolated_v1" else None,
            )
            thin_window_sum = window
            pixel_x, expected, saturated, species_expected = observation
            if transfer_mode == "uniform_slab_grid_v1":
                density, components, transfer_summary = _apply_uniform_slab_grid_transfer(
                    data, request, wavelength, density, components, metrics["populations_m3"],
                    neutral_ar_density_m3=n_ar1_solved,
                    electron_density_m3=float(metrics["ne_m3"]),
                )
                if instrument_id is not None:
                    pixel_x, expected, saturated, species_expected = _observe_source_with_species(
                        wavelength, density, components, request,
                    )
        else:
            wavelength, density, components, window, centers_nm = _render_source(
                data, radiance, request, request.grid_intervals, decompose=True,
            )
            thin_window_sum = window
            intrinsic_density, intrinsic_components = density, components
            if transfer_mode == "uniform_slab_isolated_v1":
                _, intrinsic_density, intrinsic_components, _, _ = _render_source(
                    data, thin_radiance, request, request.grid_intervals, decompose=True,
                )
            if instrument_id is not None:
                if (
                    request.forward is not None
                    and request.forward.policy == "thin_gaussian_v1"
                    and request.instrument_grid_intervals != request.grid_intervals
                ):
                    obs_wl, obs_density, obs_components, _, _ = _render_source(
                        data, radiance, request, request.instrument_grid_intervals, decompose=True,
                    )
                    pixel_x, expected, saturated, species_expected = _observe_source_with_species(
                        obs_wl, obs_density, obs_components, request,
                    )
                else:
                    pixel_x, expected, saturated, species_expected = _observe_source_with_species(
                        wavelength, density, components, request,
                    )
        if request.optical_diagnostics is not None:
            diagnostics = _calculate_optical_diagnostics(
                data, request, source_id, wavelength, metrics["populations_m3"], float(metrics["ne_m3"]),
            )
        theory_x, theory_y = (wavelength * 1e9).tolist(), (density * 1e-9).tolist()
        peak = float(density.max())
        effective_transfer: Literal[
            "optically_thin", "uniform_slab_isolated_v1", "uniform_slab_grid_v1"
        ] = (
            transfer_mode
            if transfer_mode in ("uniform_slab_isolated_v1", "uniform_slab_grid_v1")
            else "optically_thin"
        )
        discrete_basis: Literal["optically_thin", "emergent_isolated_line"] = (
            "emergent_isolated_line" if transfer_mode == "uniform_slab_isolated_v1" else "optically_thin"
        )
        species_summary = _build_species_spectral_summary(
            data,
            wavelength=wavelength,
            components=components,
            intrinsic_components=intrinsic_components,
            radiance_by_id=radiance,
            centers_nm=centers_nm,
            populations=metrics["populations_m3"],
            fractions=metrics["fractions"],
            total_ar_m3=resolved_total_ar_m3,
            los_m=request.los_m,
            species_expected_counts=species_expected if instrument_id is not None else None,
        )
        quantity_semantics = CRQuantitySemantics(
            emergent_radiance_transfer=effective_transfer,
            instrument_observed_computed=instrument_id is not None,
            discrete_line_radiance_basis=discrete_basis,
            available_species=sorted(components.keys()),
        )
        forward = CRForwardSpectrum(
            source_identity=source_id,
            instrument_identity=instrument_id,
            species_radiance_W_m2_sr_nm={key: (value * 1e-9).tolist() for key, value in components.items()},
            emissivity_W_m3_sr_nm=(intrinsic_density / request.los_m * 1e-9).tolist(),
            species_emissivity_W_m3_sr_nm={
                key: (value / request.los_m * 1e-9).tolist() for key, value in intrinsic_components.items()
            },
            emissivity_basis="intrinsic" if transfer_summary is not None else None,
            species_instrument_expected_counts=species_expected if instrument_id is not None else None,
            species_summary=species_summary,
            quantity_semantics=quantity_semantics,
            peak_normalization_W_m2_sr_nm=peak * 1e-9,
            relative_to_total_peak=(density / peak).tolist() if peak > 0 else None,
            analytic_window_radiance_W_m2_sr=window,
            sampled_window_radiance_W_m2_sr=float(np.trapezoid(density, wavelength)),
            out_of_window_line_radiance_W_m2_sr=max(0.0, float(sum(radiance.values())) - thin_window_sum),
            charge_neutrality_relative_error=metrics.get("charge_neutrality_relative_error"),
            broadening_summary=broadening_summary,
            transfer_summary=transfer_summary,
        )
        if request.include_lines:
            emission = thin_line_radiances(data, metrics["populations_m3"], line_of_sight_m=1.0)
            species = {level.level_id: level.species for level in data.snapshot.levels}
    lines = None if not request.include_lines else [
        CRResearchLine(
            transition_id=t.transition_id, upper_level_id=t.upper_level_id,
            lower_level_id=t.lower_level_id, wavelength_nm=t.wavelength_nm,
            wavelength_medium=t.wavelength_medium, einstein_a_s=t.einstein_a_s,
            radiance_W_m2_sr=radiance[t.transition_id],
            emission_W_m3_sr=emission.get(t.transition_id), vacuum_center_nm=centers_nm.get(t.transition_id),
            species=species.get(t.upper_level_id),
        ) for t in data.snapshot.transitions
    ]
    if transfer_mode == "uniform_slab_isolated_v1":
        transfer_label = "Optically thick uniform-slab isolated-line self-absorption applied (simulation_assumption_only; gain clamped to zero)."
    elif transfer_mode == "uniform_slab_grid_v1":
        transfer_label = (
            "Optically thick uniform-slab pointwise Voigt self-absorption applied to gridded spectra "
            "and detector counts (simulation_assumption_only; gain clamped to zero; discrete line "
            "summary fields remain optically thin)."
        )
    else:
        transfer_label = "Optically thin source"
    warnings = [
        (f"Theory only. {transfer_label} with physical intrinsic Voigt broadening."
         if request.forward and request.forward.policy == "physical_voigt_v1"
         else f"Theory only. {transfer_label} with user-specified intrinsic Gaussian width."),
    ]
    if is_open_boundary:
        warnings.append(
            "Open-boundary DCMS research candidate: nucleus-conserving wall recycling and/or "
            "radiation trapping applied (simulation_assumption_only; does not inherit closed-0D domain)."
        )
        if request.boundary is not None and request.boundary.hot_electron_fraction > 0.0:
            warnings.append(
                "Bi-Maxwellian EEDF linear rate superposition applied "
                "(simulation_assumption_only; three-body recombination uses approximate linear blend "
                "and Bohm speed uses harmonic-mean effective electron temperature)."
            )
    pixel_spacing_nm = (request.max_nm - request.min_nm) / request.pixel_count
    if source_id is None or instrument_id is not None:
        warnings.append("Virtual flat-response detector; expected counts are uncalibrated and pre-saturation.")
    if (source_id is None or instrument_id is not None) and request.instrument_fwhm_nm < 2 * pixel_spacing_nm:
        warnings.append(
            f"Instrument FWHM covers fewer than two pixels "
            f"({request.instrument_fwhm_nm / pixel_spacing_nm:.2f} pixels). "
            "Use a narrower wavelength window or more pixels to resolve line shape.",
        )
    if diagnostics is not None:
        if diagnostics.continuum is not None:
            warnings.append("Continuum diagnostic uses approximate free–free and free–bound coefficients. Theoretical line and detector outputs exclude this component.")
        if diagnostics.line_depth is not None:
            depth = diagnostics.line_depth
            warnings.append(
                f"Isolated line center optical depth advisory: {depth.above_advisory_count} lines above 0.1, "
                f"{depth.negative_depth_count} negative absorption lines. No absorption or gain was applied."
            )
    warnings.extend(str(item) for item in entry.get("scientific_warnings", []))
    if is_continuous_te:
        warnings.append(
            f"Continuous electron-temperature research candidate ({temp_policy}): "
            "rates preserve paired detailed balance; off-grid truncation convergence is unverified."
        )
    elif request.model_id in MCELROY_MODEL_IDS:
        warnings.append(MCELROY_NODES_WARNING)
    charge_balance = _build_charge_balance_diagnostics(
        data,
        populations=metrics["populations_m3"],
        ne_m3=float(metrics["ne_m3"]),
        mode=request.mode,
        model_scope=model_scope,
        is_open_boundary=is_open_boundary,
    )
    state_constraint = _build_state_constraint_summary(
        data,
        populations=metrics["populations_m3"],
        total_ar_m3=resolved_total_ar_m3,
        mode=request.mode,
        model_scope=model_scope,
        is_open_boundary=is_open_boundary,
        specified_diag=specified_diag,
    )
    if is_specified_state:
        assert specified_diag is not None
        warnings.append(
            "Specified-state internal CR forward: species densities are externally fixed and "
            f"{specified_diag['excluded_cross_charge_process_count']} cross-charge processes were decoupled; "
            f"n_i/n_e={charge_balance.charge_balance_ratio_ni_over_ne:.4g}, "
            f"relative error={charge_balance.charge_neutrality_relative_error:.3e}."
        )
    elif charge_balance.status == "non_quasineutral_coupled_cr":
        warnings.append(
            f"{NON_QUASINEUTRAL_COUPLED_CR_WARNING_PREFIX} "
            f"n_i/n_e={charge_balance.charge_balance_ratio_ni_over_ne:.4g}, "
            f"relative error={charge_balance.charge_neutrality_relative_error:.3e} "
            f"(exceeds rtol={charge_balance.quasineutral_rtol:g}); "
            "do not treat this fixed_ne run as a quasineutral discharge condition."
        )
    if is_specified_state:
        applicability_status = "SPECIFIED_STATE_INTERNAL_CR_FORWARD"
        applicability_basis = "externally_specified_species_densities_decoupled_internal_cr"
        temperature_evaluation_label = (
            temp_policy if is_continuous_te else (
                MCELROY_TEMPERATURE_POLICY if request.model_id in MCELROY_MODEL_IDS else "legacy_rate_tables"
            )
        )
    elif is_open_boundary:
        assert request.boundary is not None
        applicability_status = "OPEN_BOUNDARY_DCMS_RESEARCH_CANDIDATE"
        applicability_basis = f"open_boundary:{request.boundary.policy}"
        temperature_evaluation_label = (
            temp_policy if is_continuous_te else (
                MCELROY_TEMPERATURE_POLICY if request.model_id in MCELROY_MODEL_IDS else "legacy_rate_tables"
            )
        )
    elif is_continuous_te:
        applicability_status = (
            "CONTINUOUS_TE_RESEARCH_CANDIDATE_ONNODE"
            if on_all_nodes
            else "CONTINUOUS_TE_RESEARCH_CANDIDATE_OFFGRID"
        )
        applicability_basis = f"continuous_temperature_candidate:{temp_policy}"
        temperature_evaluation_label = temp_policy
    else:
        applicability_status = match["applicability_status"]
        applicability_basis = match["applicability_basis"]
        temperature_evaluation_label = (
            MCELROY_TEMPERATURE_POLICY if request.model_id in MCELROY_MODEL_IDS else "legacy_rate_tables"
        )
    has_state_ext = (
        request.gas_temperature_K is not None
        or request.pressure_Pa is not None
        or request.pressure_eos is not None
        or is_open_boundary
        or is_specified_state
    )
    resolved_condition_identity = (
        _cr_condition_identity(request, entry["dataset_sha256"], legacy_rounded=True)
        if is_continuous_te or has_state_ext
        else condition_identity(
            model_id=request.model_id, dataset_sha256=entry["dataset_sha256"], **identity,
        )
    )
    if not is_specified_state and not is_continuous_te and not is_open_boundary and not match["in_primary_applicability_domain"]:
        warnings.append(
            "Restricted, exploratory, or unverified condition; no high-confidence diagnosis.",
        )
    if not is_specified_state and not is_continuous_te and not is_open_boundary and match["observed_truncation_differences"] is not None:
        warnings.append(
            "Truncation differences are empirical comparisons, not mathematical error bounds.",
        )
    elif not is_specified_state and not is_continuous_te and not is_open_boundary and not match["scanned_condition"]:
        warnings.append("No model-bound truncation comparison at this condition.")
    if model_scope == "internal_ar2_fixed_density_comparison":
        warnings.append(
            "Internal Ar II fixed-density comparison only: total_ar_m3 is the fixed Ar II density; "
            "no Ar I/Ar III cross-charge closure is provided or claimed.",
        )
    row = match["matched_row"] or {}
    if transfer_mode == "uniform_slab_isolated_v1":
        visible_line_sum = band_radiance_sum(data, radiance, min_nm=300.0, max_nm=900.0)
        full_line_sum = float(sum(radiance.values()))
        key_metric, _missing_keys, key_reasons = key_line_radiances_checked(data, radiance)
        key_status = {
            name: ("defined" if name in key_metric else key_reasons.get(name, "missing"))
            for name in KEY_LINES
        }
        visible_map = {
            tr.transition_id: radiance[tr.transition_id]
            for tr in data.snapshot.transitions
            if 300.0 <= float(tr.wavelength_nm) <= 900.0
        }
        max_vis = max(visible_map.values()) if visible_map else 0.0
        main_pairs = (
            sorted(
                ((tid, float(val)) for tid, val in visible_map.items() if val >= max_vis * 0.01),
                key=lambda pair: -pair[1],
            )[:10]
            if max_vis > 0.0
            else []
        )
        main_line_rows: list[dict[str, Any]] = [
            {"transition_id": tid, "radiance_W_m2_sr": val} for tid, val in main_pairs
        ]
    else:
        visible_line_sum = metrics["visible_NIR_300_900_line_sum_W_m2_sr"]
        full_line_sum = metrics["full_band_line_sum_W_m2_sr"]
        key_metric = metrics.get("key_lines_W_m2_sr", {})
        metric_status = metrics.get("metric_status", {})
        key_status = metric_status.get("key_line_status", {}) if isinstance(metric_status, dict) else {}
        main_line_rows = metrics.get("main_lines", [])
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
    for item in main_line_rows:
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
    no_closed_domain = is_continuous_te or is_open_boundary or is_specified_state
    return CRResearchResult(
        model_id=request.model_id, model_version=entry["version_label"],
        dataset_sha256=entry["dataset_sha256"], dataset_schema_version=data.schema_version,
        snapshot_id=data.snapshot.snapshot_id,
        source_versions={s.source_id: s.source_version for s in data.snapshot.sources},
        asset_resolution_mode=model.resolution_mode,
        condition_identity=resolved_condition_identity,
        observation_identity=observation_id,
        input=request, applicability_status=applicability_status,
        applicability_basis=applicability_basis,
        temperature_evaluation=temperature_evaluation_label,
        truncation_passed=None if no_closed_domain else match["truncation_passed"],
        adjacent_update_passed=None if no_closed_domain else match["adjacent_update_passed"],
        observed_truncation_differences=None if no_closed_domain else match["observed_truncation_differences"],
        observed_net_flux_abs_differences_m3_s=None if no_closed_domain else match["observed_net_flux_abs_differences_m3_s"],
        failed_criteria=[] if no_closed_domain else row.get("failed_criteria", []), warnings=warnings,
        ne_m3=metrics["ne_m3"], solver_acceptance=acceptance,
        full_matrix_normalized_residual=metrics["full_matrix_normalized_residual"],
        total_density_relative_error=metrics["total_density_relative_error"],
        fractions=metrics["fractions"], populations_m3=metrics["populations_m3"],
        line_count=len(radiance), lines=lines, theory_wavelength_nm=theory_x,
        theory_radiance_W_m2_sr_nm=theory_y, instrument_pixel_nm=pixel_x,
        instrument_expected_counts=expected, instrument_saturated_pixels=saturated,
        visible_line_radiance_W_m2_sr=visible_line_sum,
        full_line_radiance_W_m2_sr=full_line_sum,
        key_lines=key_lines, main_lines=main_lines, model_scope=model_scope,
        license_access=_license_for_entry(entry),
        timings_s={"asset_load": model.load_s, "solve_and_metrics": solve_s,
                   "spectrum_and_instrument": time.perf_counter() - start},
        forward=forward,
        state_conversion=state_conversion,
        optical_diagnostics=diagnostics,
        process_fluxes_m3_s=metrics.get("selected_process_fluxes_m3_s"),
        boundary_diagnostics=boundary_diagnostics,
        charge_balance=charge_balance,
        state_constraint=state_constraint,
    )
