"""Thin REST service adapter over V0.6-A scientific diagnostics modules (V06-10).

All physics, peak detection, line identification, bounded inversion, local Fisher/SVD
identifiability, separable uncertainty accounting, and virtual experiment design are
delegated strictly to ``src/arspectwin/{simulate,infer,identifiability}``.
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from pathlib import Path
from threading import RLock
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic_io import replace_with_retry
from arspectwin.common.filesystem import reject_linked_path
from arspectwin.identifiability.experiment_design import (
    SYNTHETIC_DESIGN_CAVEAT,
    VirtualExperimentCandidate,
    compare_virtual_experiment_designs,
)
from arspectwin.identifiability.scene_identifiability import analyze_local_identifiability
from arspectwin.infer.line_identification import (
    CatalogLineEntry,
    catalog_entries_from_nist_coverage,
    detect_spectral_peaks,
    summarize_catalog_inventory,
)
from arspectwin.infer.molecular_recovery import (
    N2TrotRecoveryRequest,
    N2TrotRecoveryResult,
    run_n2_rotational_temperature_recovery,
)
from arspectwin.infer.scene_recovery import (
    generate_synthetic_observation,
    make_vacuum_ar_i_predictor,
)
from arspectwin.infer.uncertainty import build_uncertainty_budget
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    InferenceProblem,
    ParameterSpec,
)
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.authoritative_entries import (
    identify_spectral_peaks,
    run_synthetic_recovery_closed_loop,
)
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    VacuumPlasmaSourceInput,
)
from arspectwin.simulate.line_catalog import NistLineSource, load_nist_line_source
from arspectwin.simulate.scene_observation import ArraySceneAcquisition
from arspectwin.simulate.scientific_spec import ScientificModelSpec
from arspectwin.simulate.species_contract import (
    BoltzmannSpeciesPopulationComponent,
    SpeciesIndependentPopulationSpec,
)
from arspectwin.simulate.species_forward import synthesize_species_independent_spectrum
from arspectwin.simulate.species_recovery import recover_species_boltzmann_component
from backend.code_identity import CODE_IDENTITY, UNIFIED_RUN_MANIFEST_SCHEMA
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.runs import (
    PROJECT_ROOT,
    RUN_ID_PATTERN,
    RUNS_ROOT,
    display_path,
    sanitize_paths,
)

DEFAULT_DIAGNOSTICS_RUNS_ROOT = RUNS_ROOT / "diagnostics"
_DEFAULT_MANIFEST_RELPATHS: dict[str, tuple[str, ...]] = {
    "Ar I": ("data", "manifests", "ar_i_nist_asd_5.12_full_vacuum_20261211.yaml"),
    "Ar II": ("data", "manifests", "ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml"),
}
_DOWNLOADS = ("result.json", "manifest.json")


class _SourceUnavailableError(SimulatorUnavailableError):
    """Internal unavailable error carrying exact repo-relative missing/failed paths."""

    def __init__(self, message: str, missing: list[str]) -> None:
        super().__init__(message)
        self.missing = missing


class DiagnosticsStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    available: bool
    message: str | None
    missing: list[str]
    registered_source_rows: int | None
    computable_transitions: int | None
    identification_only_rows: int | None
    capabilities: list[str]
    evidence_level: Literal["E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


class SpeciesRecoveryRequest(BaseModel):
    """Synthetic closed-loop recovery of one generic species Boltzmann component."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    scientific_spec: ScientificModelSpec
    species_id: str = Field(min_length=1, max_length=32)
    true_excitation_temperature_eV: float = Field(gt=0.1, le=20.0)
    true_total_upper_column_density_m2: float = Field(gt=0.0, le=1.0e26)
    initial_excitation_temperature_eV: float = Field(gt=0.1, le=20.0)
    initial_total_upper_column_density_m2: float = Field(gt=0.0, le=1.0e26)
    temperature_bounds_eV: tuple[float, float] = (0.15, 10.0)
    column_bounds_m2: tuple[float, float] = (1.0e8, 1.0e24)
    max_evaluations: int = Field(default=120, ge=5, le=600)


class SpeciesRecoveryResponse(BaseModel):
    """Strict response for generic species synthetic recovery (E3/E2, never E4-E6)."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    status: Literal["fitted", "blocked"]
    reason_code: str | None
    blocking_reasons: list[str]
    species_id: str
    catalog_id: str | None
    transfer_mode: Literal["optically_thin", "uniform_slab"]
    true_excitation_temperature_eV: float
    true_total_upper_column_density_m2: float
    initial_excitation_temperature_eV: float
    initial_total_upper_column_density_m2: float
    temperature_bounds_eV: tuple[float, float]
    column_bounds_m2: tuple[float, float]
    fitted_excitation_temperature_eV: float | None
    fitted_total_upper_column_density_m2: float | None
    objective: float | None
    evaluations: int
    evidence_level: Literal["E2", "E3"]
    synthetic_test_only: bool
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    scientific_validation: Literal["not_validated"] = "not_validated"
    explicit_limitations: list[str]


class LineIdentificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    wavelength_nm: list[float] = Field(min_length=5, max_length=20000)
    intensity: list[float] = Field(min_length=5, max_length=20000)
    wavelength_medium: Literal["vacuum", "air"] = "vacuum"
    min_prominence: float = Field(default=10.0, gt=0.0)
    relative_prominence_fraction: float | None = Field(default=None, gt=0.0, le=1.0)
    baseline: float | None = Field(default=None)
    match_tolerance_nm: float = Field(default=0.05, gt=0.0, le=5.0)
    instrument_fwhm_nm: float | None = Field(default=0.10, gt=0.0, le=10.0)
    match_tolerance_policy: Literal["fixed", "resolution_scaled"] = "fixed"

    def effective_min_prominence(self) -> float:
        if self.relative_prominence_fraction is None:
            return self.min_prominence
        peak = max(self.intensity)
        return peak * self.relative_prominence_fraction if peak > 0.0 else 1.0e-6

    def effective_match_tolerance_nm(self) -> float:
        """Return the explicit tolerance or the existing workbench resolution policy."""
        if self.match_tolerance_policy == "fixed":
            return self.match_tolerance_nm
        if self.instrument_fwhm_nm is None:
            raise ValueError("resolution_scaled matching requires instrument_fwhm_nm")
        return max(0.05, self.instrument_fwhm_nm * 0.6)

    @model_validator(mode="after")
    def _validate_arrays(self) -> LineIdentificationRequest:
        if len(self.wavelength_nm) != len(self.intensity):
            raise ValueError("wavelength_nm and intensity must have equal length")
        if any(not math.isfinite(v) for v in self.wavelength_nm) or any(
            not math.isfinite(v) for v in self.intensity
        ):
            raise ValueError("wavelength_nm and intensity must contain only finite numbers")
        if self.match_tolerance_policy == "resolution_scaled" and (
            "match_tolerance_nm" in self.model_fields_set
        ):
            raise ValueError("provide match_tolerance_nm only with fixed matching")
        if (
            self.relative_prominence_fraction is not None
            and "min_prominence" in self.model_fields_set
        ):
            raise ValueError("provide either min_prominence or relative_prominence_fraction")
        if self.effective_match_tolerance_nm() > 5.0:
            raise ValueError("effective match tolerance must be <= 5 nm")
        return self


class IdentifiedCandidateRow(BaseModel):
    species: str
    source_row: int | None
    transition_id: str | None
    catalog_wavelength_nm: float
    catalog_medium: str
    wavelength_kind: str
    matched_wavelength_nm: float
    delta_wavelength_nm: float
    einstein_a_s: float | None
    computable_line_strength: bool
    missing_fields: list[str]


class IdentifiedPeakRow(BaseModel):
    peak_index: int
    wavelength_nm: float
    peak_height: float
    prominence: float
    integrated_area: float
    fwhm_nm: float | None
    assignment_status: Literal["unique", "ambiguous", "unmatched"]
    blended: bool
    resolution_adequacy: Literal["resolved", "blended_at_instrument_fwhm", "unknown_resolution"]
    nearest_candidate_separation_nm: float | None
    uncertainty_note: str
    candidates: list[IdentifiedCandidateRow]
    nearby_blend_candidates: list[IdentifiedCandidateRow]


class LineIdentificationResponse(BaseModel):
    wavelength_medium: str
    registered_source_rows: int
    computable_transitions: int
    identification_only_rows: int
    peak_count: int
    peaks: list[IdentifiedPeakRow]
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


class SyntheticDiagnosticStudyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    wavelength_min_nm: float = Field(default=745.0, ge=200.0, le=1090.0)
    wavelength_max_nm: float = Field(default=820.0, ge=210.0, le=1100.0)
    pixel_count: int = Field(default=200, ge=40, le=1024)
    ilsf_fwhm_nm: float = Field(default=0.10, ge=0.02, le=2.0)
    exposure_s: float = Field(default=0.1, gt=0.0, le=100.0)
    true_excitation_temperature_eV: float = Field(default=0.85, gt=0.2, le=4.0)
    true_upper_column_density_m2: float = Field(default=5.0e12, gt=1.0e8, le=1.0e18)
    true_intrinsic_gaussian_sigma_pm: float = Field(default=25.0, gt=2.0, le=120.0)
    initial_excitation_temperature_eV: float = Field(default=0.65, gt=0.2, le=4.0)
    initial_upper_column_density_m2: float = Field(default=2.0e12, gt=1.0e8, le=1.0e18)
    initial_intrinsic_gaussian_sigma_pm: float = Field(default=18.0, gt=2.0, le=120.0)
    include_noise: bool = True
    random_seed: int = Field(default=20261213, ge=0, le=2**31 - 1)
    include_experiment_design: bool = True
    max_evaluations: int = Field(default=180, ge=30, le=600)

    @model_validator(mode="after")
    def _validate_window(self) -> SyntheticDiagnosticStudyRequest:
        if self.wavelength_max_nm - self.wavelength_min_nm < 2.0:
            raise ValueError("wavelength_max_nm must exceed wavelength_min_nm by at least 2 nm")
        return self


class ParameterRecoveryRow(BaseModel):
    name: str
    unit: str
    truth: float
    estimate: float
    absolute_error: float
    relative_error: float
    local_fisher_std: float | None


class UncertaintyCategoryRow(BaseModel):
    category: str
    status: Literal["quantified", "unknown", "not_applicable"]
    method: str | None
    parameter_std_physical: dict[str, float] | None
    summary_note: str


class VirtualDesignRow(BaseModel):
    candidate_id: str
    description: str
    observation_kind: str
    nominal_resolution_nm: float
    valid_channels: int
    saturated_channels: int
    peak_snr: float
    effective_rank: int
    is_locally_full_rank: bool
    condition_number: float | None
    fisher_logdet: float | None
    worst_parameter_relative_std: float | None
    status_note: str


class SyntheticDiagnosticStudyResponse(BaseModel):
    run_id: str
    status: Literal["converged", "blocked"]
    reason_code: str | None
    replay_digest: str
    evaluation_point_source: Literal["estimated_physical", "truth_fallback"]
    wavelength_nm: list[float]
    observed_counts: list[float]
    predicted_counts: list[float | None]
    residuals_counts: list[float | None]
    whitened_residuals: list[float | None]
    valid_mask: list[bool]
    parameter_recovery: list[ParameterRecoveryRow]
    unrecoverable_diagnosis: list[str]
    data_effective_rank: int
    free_parameter_count: int
    is_data_locally_full_rank: bool
    condition_number: float | None
    singular_values: list[float]
    weakest_direction: dict[str, float]
    correlation_matrix: list[list[float]] | None
    locality_caveat: str
    uncertainty_budget: list[UncertaintyCategoryRow]
    complete_scientific_uncertainty_quantified: bool
    experiment_design: list[VirtualDesignRow]
    experiment_design_ranking: list[str]
    experiment_design_caveat: str
    artifacts: dict[str, str]
    evidence_level: Literal["E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


def _finite_or_none(value: float | None) -> float | None:
    if value is None:
        return None
    val = float(value)
    return val if math.isfinite(val) else None


def _finite_matrix_or_none(arr: np.ndarray | None) -> list[list[float]] | None:
    if arr is None:
        return None
    if not np.all(np.isfinite(arr)):
        return None
    return [[float(x) for x in row] for row in arr.tolist()]


def _finite_dict_or_none(values: dict[str, float] | None) -> dict[str, float] | None:
    if values is None:
        return None
    cleaned: dict[str, float] = {}
    for key, val in values.items():
        if not math.isfinite(val):
            return None
        cleaned[key] = float(val)
    return cleaned


def _write_json_atomic(path: Path, payload: object) -> str:
    data = json.dumps(payload, indent=2, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    replace_with_retry(tmp, path)
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


class DiagnosticsEngineService:
    """Thin FastAPI service exposing V0.6-A diagnostics with verified local artifact downloads."""

    def __init__(
        self,
        *,
        source_root: Path = PROJECT_ROOT,
        runs_root: Path = DEFAULT_DIAGNOSTICS_RUNS_ROOT,
        manifests: dict[str, Path] | None = None,
    ) -> None:
        self._source_root = Path(source_root)
        self._runs_root = Path(runs_root)
        if manifests is None:
            self._manifests = {
                species: self._source_root.joinpath(*parts)
                for species, parts in _DEFAULT_MANIFEST_RELPATHS.items()
            }
        else:
            self._manifests = dict(manifests)
        self._lock = RLock()
        self._cache_key: tuple[tuple[str, str], ...] | None = None
        self._cached_sources: dict[str, NistLineSource] | None = None
        self._cached_catalog: tuple[CatalogLineEntry, ...] | None = None

    @property
    def runs_root(self) -> Path:
        return self._runs_root

    def _display_source_path(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self._source_root.resolve()).as_posix()
        except ValueError:
            return display_path(path)

    def _load_sources(self) -> tuple[dict[str, NistLineSource], tuple[CatalogLineEntry, ...]]:
        missing: list[str] = []
        manifest_hashes: list[tuple[str, str]] = []
        for species, path in sorted(self._manifests.items()):
            try:
                if not path.is_file():
                    missing.append(self._display_source_path(path))
                else:
                    manifest_hashes.append((species, file_sha256(path)))
            except OSError:
                missing.append(self._display_source_path(path))
        if missing:
            raise _SourceUnavailableError(
                "missing or unreadable NIST vacuum manifests: " + ", ".join(missing),
                missing=missing,
            )
        key = tuple(manifest_hashes)
        with self._lock:
            if (
                self._cache_key == key
                and self._cached_sources is not None
                and self._cached_catalog is not None
            ):
                return self._cached_sources, self._cached_catalog

            loaded: dict[str, NistLineSource] = {}
            entries: list[CatalogLineEntry] = []
            failed_paths: list[str] = []
            reasons: list[str] = []
            for species, path in sorted(self._manifests.items()):
                rel = self._display_source_path(path)
                try:
                    src = load_nist_line_source(path, self._source_root, species)
                except FileNotFoundError:
                    failed_paths.append(rel)
                    reasons.append(f"missing local raw NIST table referenced by {rel}")
                    continue
                except (OSError, ValueError):
                    failed_paths.append(rel)
                    reasons.append(f"NIST source verification failed for {rel}")
                    continue
                loaded[species] = src
                entries.extend(
                    catalog_entries_from_nist_coverage(species, src.coverage, src.snapshot)
                )
            if failed_paths:
                raise _SourceUnavailableError("; ".join(reasons), missing=failed_paths)

            catalog = tuple(entries)
            self._cache_key = key
            self._cached_sources = loaded
            self._cached_catalog = catalog
            return loaded, catalog

    def status(self) -> DiagnosticsStatusResponse:
        capabilities = [
            "line_identification_3319_rows_735_transitions",
            "synthetic_ar_i_recovery_closed_loop",
            "local_fisher_svd_identifiability",
            "six_category_separable_uncertainty_budget",
            "virtual_experiment_design_comparison",
        ]
        try:
            loaded, _ = self._load_sources()
        except _SourceUnavailableError as error:
            return DiagnosticsStatusResponse(
                available=False,
                message=sanitize_paths(str(error)),
                missing=list(error.missing),
                registered_source_rows=None,
                computable_transitions=None,
                identification_only_rows=None,
                capabilities=capabilities,
            )
        except SimulatorUnavailableError as error:
            return DiagnosticsStatusResponse(
                available=False,
                message=sanitize_paths(str(error)),
                missing=[],
                registered_source_rows=None,
                computable_transitions=None,
                identification_only_rows=None,
                capabilities=capabilities,
            )
        inv = summarize_catalog_inventory({sp: s.coverage for sp, s in loaded.items()})
        return DiagnosticsStatusResponse(
            available=True,
            message=None,
            missing=[],
            registered_source_rows=inv.total_registered_rows,
            computable_transitions=inv.computable_transitions,
            identification_only_rows=inv.identification_only_rows,
            capabilities=capabilities,
        )

    def identify_lines(self, request: LineIdentificationRequest) -> LineIdentificationResponse:
        loaded, catalog = self._load_sources()
        inv = summarize_catalog_inventory({sp: s.coverage for sp, s in loaded.items()})
        medium = WavelengthMedium(request.wavelength_medium)
        try:
            peaks = detect_spectral_peaks(
                request.wavelength_nm,
                request.intensity,
                wavelength_medium=medium,
                min_prominence=request.effective_min_prominence(),
                baseline=request.baseline,
            )
            identifications = identify_spectral_peaks(
                peaks,
                catalog,
                match_tolerance_nm=request.effective_match_tolerance_nm(),
                instrument_fwhm_nm=request.instrument_fwhm_nm,
            )
        except ValueError as error:
            raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error

        def _cand_row(cand: Any) -> IdentifiedCandidateRow:
            e = cand.entry
            return IdentifiedCandidateRow(
                species=e.species,
                source_row=e.source_row,
                transition_id=e.transition_id,
                catalog_wavelength_nm=e.wavelength_nm,
                catalog_medium=e.wavelength_medium.value,
                wavelength_kind=e.wavelength_kind.value,
                matched_wavelength_nm=cand.matched_wavelength_nm,
                delta_wavelength_nm=cand.delta_wavelength_nm,
                einstein_a_s=e.einstein_a_s,
                computable_line_strength=e.computable_line_strength,
                missing_fields=list(e.missing_fields),
            )

        peak_rows = [
            IdentifiedPeakRow(
                peak_index=item.peak.peak_index,
                wavelength_nm=item.peak.wavelength_nm,
                peak_height=item.peak.peak_height,
                prominence=item.peak.prominence,
                integrated_area=item.peak.integrated_area,
                fwhm_nm=item.peak.fwhm_nm,
                assignment_status=item.assignment_status,
                blended=item.blended,
                resolution_adequacy=item.resolution_adequacy,
                nearest_candidate_separation_nm=item.nearest_candidate_separation_nm,
                uncertainty_note=item.uncertainty_note,
                candidates=[_cand_row(c) for c in item.candidates],
                nearby_blend_candidates=[_cand_row(c) for c in item.nearby_blend_candidates],
            )
            for item in identifications
        ]
        return LineIdentificationResponse(
            wavelength_medium=medium.value,
            registered_source_rows=inv.total_registered_rows,
            computable_transitions=inv.computable_transitions,
            identification_only_rows=inv.identification_only_rows,
            peak_count=len(peak_rows),
            peaks=peak_rows,
        )

    def run_synthetic_study(
        self, request: SyntheticDiagnosticStudyRequest
    ) -> SyntheticDiagnosticStudyResponse:
        loaded, _ = self._load_sources()
        ar_i_src = loaded["Ar I"]
        if ar_i_src.snapshot is None:
            raise SimulatorUnavailableError("Ar I vacuum snapshot unavailable")

        pad_nm = max(1.0, 6.0 * request.ilsf_fwhm_nm)
        sel_min = max(190.0, request.wavelength_min_nm - pad_nm)
        sel_max = min(1150.0, request.wavelength_max_nm + pad_nm)
        source_bounds_m = (sel_min * 1e-9, sel_max * 1e-9)
        params_model = BroadbandForwardParameters(
            population_mode="boltzmann_upper_column",
            excitation_temperature_eV=request.true_excitation_temperature_eV,
            total_upper_column_density_m2=request.true_upper_column_density_m2,
            broadening_mode="manual",
            intrinsic_gaussian_sigma_pm=request.true_intrinsic_gaussian_sigma_pm,
            intrinsic_lorentz_hwhm_pm=0.0,
            self_absorption_mode="none",
            wavelength_min_nm=sel_min,
            wavelength_max_nm=sel_max,
            photon_energy_convention="level_energy_difference",
        )
        source_in = VacuumPlasmaSourceInput(
            parameters=params_model,
            neutral_snapshot=ar_i_src.snapshot,
            source_bounds_m=source_bounds_m,
            sampling_fwhm_m=request.ilsf_fwhm_nm * 0.45 * 1e-9,
        )
        resp_lo = sel_min - 1.0
        resp_hi = sel_max + 1.0
        acq = ArraySceneAcquisition(
            instrument=GeneralSpectrometerConfig(
                schema_version="1.0.0",
                model_id="v06-workbench-array",
                simulation_assumption_only=True,
                wavelength_medium=WavelengthMedium.VACUUM,
                wavelength_min_nm=request.wavelength_min_nm,
                wavelength_max_nm=request.wavelength_max_nm,
                pixel_count=request.pixel_count,
                ilsf_wavelength_nm=(resp_lo, resp_hi),
                ilsf_fwhm_nm=(request.ilsf_fwhm_nm, request.ilsf_fwhm_nm),
                ilsf_lorentz_fraction=(0.0, 0.0),
                response_wavelength_nm=(resp_lo, resp_hi),
                relative_response=(1.0, 1.0),
                exposure_s=request.exposure_s,
                conversion_counts_m2_sr_per_joule=2.5e3,
                dark_rate_counts_s=5.0,
                read_noise_std_counts=1.5,
                full_well_counts=1.0e7,
                adc_bits=24,
                nonlinearity_curvature=0.0,
            ),
            random_seed=request.random_seed if request.include_noise else None,
        )
        run_id = uuid.uuid4().hex[:12]
        try:
            obs = generate_synthetic_observation(
                source_in,
                acq,
                observation_id=f"diag-{run_id}",
                use_sampled=request.include_noise,
                run_id=run_id,
            )
            identity, predictor = make_vacuum_ar_i_predictor(source_in, acq, run_id=run_id)
            fit_params = (
                ParameterSpec(
                    name="excitation_temperature_eV",
                    unit="eV",
                    role="free",
                    value=request.initial_excitation_temperature_eV,
                    lower=0.2,
                    upper=4.5,
                    transform="log",
                    scale=0.3,
                ),
                ParameterSpec(
                    name="total_upper_column_density_m2",
                    unit="m^-2",
                    role="free",
                    value=request.initial_upper_column_density_m2,
                    lower=1.0e8,
                    upper=1.0e19,
                    transform="log",
                    scale=0.5,
                ),
                ParameterSpec(
                    name="intrinsic_gaussian_sigma_pm",
                    unit="pm",
                    role="free",
                    value=request.initial_intrinsic_gaussian_sigma_pm,
                    lower=1.0,
                    upper=150.0,
                    transform="log",
                    scale=0.3,
                ),
            )
            truth = {
                "excitation_temperature_eV": request.true_excitation_temperature_eV,
                "total_upper_column_density_m2": request.true_upper_column_density_m2,
                "intrinsic_gaussian_sigma_pm": request.true_intrinsic_gaussian_sigma_pm,
            }
            recovery = run_synthetic_recovery_closed_loop(
                case_id=f"diag-{run_id}",
                forward_model=identity,
                predictor=predictor,
                observation=obs,
                parameters=fit_params,
                truth_physical=truth,
                max_evaluations=request.max_evaluations,
                random_seed=request.random_seed if request.include_noise else None,
            )
            prob = InferenceProblem(
                problem_id=f"diag-{run_id}",
                forward_model=identity,
                parameters=fit_params,
                likelihood="gaussian_wls",
                optimizer="trf_wls_multistart",
                max_evaluations=request.max_evaluations,
            )
            bound = BoundInferenceProblem(prob, obs, predictor)
            if recovery.result.estimated_physical is not None:
                eval_point = recovery.result.estimated_physical
                eval_point_source: Literal["estimated_physical", "truth_fallback"] = (
                    "estimated_physical"
                )
            else:
                eval_point = truth
                eval_point_source = "truth_fallback"
            ident = analyze_local_identifiability(bound, evaluation_physical=eval_point)
            budget = build_uncertainty_budget(bound, identifiability=ident)

            design_rows: list[VirtualDesignRow] = []
            design_ranking: list[str] = []
            if request.include_experiment_design:
                coarse_fwhm = min(2.0, request.ilsf_fwhm_nm * 2.5)
                mid_wl = 0.5 * (request.wavelength_min_nm + request.wavelength_max_nm)
                narrow_hi = min(
                    request.wavelength_max_nm,
                    request.wavelength_min_nm
                    + 0.35 * (request.wavelength_max_nm - request.wavelength_min_nm),
                )
                narrow_hi = max(narrow_hi, min(mid_wl, request.wavelength_min_nm + 4.0))
                design_params = tuple(
                    p.model_copy(update={"value": truth[p.name]}) for p in fit_params
                )
                candidates = (
                    VirtualExperimentCandidate(
                        candidate_id="nominal_wide",
                        description="Current band and nominal ILSF FWHM",
                        acquisition=ArraySceneAcquisition(instrument=acq.instrument),
                    ),
                    VirtualExperimentCandidate(
                        candidate_id="coarse_resolution",
                        description=f"Same band with coarser {coarse_fwhm:.3g} nm ILSF FWHM",
                        acquisition=ArraySceneAcquisition(
                            instrument=acq.instrument.model_copy(
                                update={
                                    "model_id": "v06-design-coarse",
                                    "ilsf_fwhm_nm": (coarse_fwhm, coarse_fwhm),
                                }
                            )
                        ),
                    ),
                    VirtualExperimentCandidate(
                        candidate_id="narrow_band",
                        description=(
                            f"Narrow sub-band ({request.wavelength_min_nm:.1f}-"
                            f"{narrow_hi:.1f} nm)"
                        ),
                        acquisition=ArraySceneAcquisition(
                            instrument=acq.instrument.model_copy(
                                update={
                                    "model_id": "v06-design-narrow",
                                    "wavelength_max_nm": narrow_hi,
                                    "pixel_count": max(40, request.pixel_count // 2),
                                }
                            )
                        ),
                    ),
                )
                d_rep = compare_virtual_experiment_designs(
                    study_id=f"design-{run_id}",
                    source_input=source_in,
                    parameters=design_params,
                    candidates=candidates,
                )
                design_ranking = list(d_rep.ranked_candidate_ids)
                for ev in d_rep.evaluations:
                    design_rows.append(
                        VirtualDesignRow(
                            candidate_id=ev.candidate_id,
                            description=ev.description,
                            observation_kind=ev.observation_kind,
                            nominal_resolution_nm=ev.nominal_resolution_nm,
                            valid_channels=ev.valid_channels,
                            saturated_channels=ev.saturated_channels,
                            peak_snr=ev.peak_snr,
                            effective_rank=ev.effective_rank,
                            is_locally_full_rank=ev.is_locally_full_rank,
                            condition_number=_finite_or_none(ev.condition_number),
                            fisher_logdet=_finite_or_none(ev.fisher_logdet),
                            worst_parameter_relative_std=_finite_or_none(
                                ev.worst_parameter_relative_std
                            ),
                            status_note=ev.status_note,
                        )
                    )
        except ValueError as error:
            raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error

        # Expand valid-only prediction/residuals back onto full pixel axis with None for masked.
        n_pix = int(obs.coordinate_m.size)
        valid_indices = np.flatnonzero(obs.valid_mask)
        pred_full: list[float | None] = [None] * n_pix
        res_full: list[float | None] = [None] * n_pix
        white_full: list[float | None] = [None] * n_pix
        if (
            recovery.result.predicted_valid is not None
            and recovery.result.residuals_valid is not None
            and recovery.result.whitened_residuals is not None
        ):
            for idx_valid, pix_idx in enumerate(valid_indices.tolist()):
                pred_full[pix_idx] = _finite_or_none(
                    float(recovery.result.predicted_valid[idx_valid])
                )
                res_full[pix_idx] = _finite_or_none(
                    float(recovery.result.residuals_valid[idx_valid])
                )
                white_full[pix_idx] = _finite_or_none(
                    float(recovery.result.whitened_residuals[idx_valid])
                )

        fisher_stds = ident.data_local_std_physical_delta or {}
        rec_rows = [
            ParameterRecoveryRow(
                name=e.name,
                unit=e.unit,
                truth=e.truth,
                estimate=e.estimate,
                absolute_error=e.absolute_error,
                relative_error=e.relative_error,
                local_fisher_std=_finite_or_none(fisher_stds.get(e.name)),
            )
            for e in recovery.parameter_errors
        ]
        uq_rows = [
            UncertaintyCategoryRow(
                category=cat,
                status=rec.status,
                method=rec.method,
                parameter_std_physical=_finite_dict_or_none(rec.parameter_std_physical),
                summary_note=rec.summary_note,
            )
            for cat, rec in budget.sources.items()
        ]
        artifacts = {
            name: f"/api/diagnostics/runs/{run_id}/artifacts/{name}" for name in _DOWNLOADS
        }
        response = SyntheticDiagnosticStudyResponse(
            run_id=run_id,
            status=recovery.result.status,
            reason_code=recovery.result.reason_code,
            replay_digest=recovery.result.replay_digest,
            evaluation_point_source=eval_point_source,
            wavelength_nm=(obs.coordinate_m * 1e9).tolist(),
            observed_counts=obs.values.tolist(),
            predicted_counts=pred_full,
            residuals_counts=res_full,
            whitened_residuals=white_full,
            valid_mask=obs.valid_mask.tolist(),
            parameter_recovery=rec_rows,
            unrecoverable_diagnosis=list(recovery.unrecoverable_diagnosis),
            data_effective_rank=ident.data_effective_rank,
            free_parameter_count=len(ident.parameter_names),
            is_data_locally_full_rank=ident.is_data_locally_full_rank,
            condition_number=_finite_or_none(ident.condition_number),
            singular_values=[
                float(sv) for sv in ident.data_svd.singular_values.tolist() if math.isfinite(sv)
            ],
            weakest_direction={
                k: float(v) for k, v in ident.weakest_direction.items() if math.isfinite(v)
            },
            correlation_matrix=_finite_matrix_or_none(ident.data_fisher.correlation_matrix),
            locality_caveat=ident.locality_caveat,
            uncertainty_budget=uq_rows,
            complete_scientific_uncertainty_quantified=(
                budget.complete_scientific_uncertainty_quantified
            ),
            experiment_design=design_rows,
            experiment_design_ranking=design_ranking,
            experiment_design_caveat=SYNTHETIC_DESIGN_CAVEAT,
            artifacts=artifacts,
        )

        run_dir = self._runs_root / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        result_sha = _write_json_atomic(
            run_dir / "result.json", response.model_dump(mode="json")
        )
        manifest_sha = _write_json_atomic(
            run_dir / "manifest.json",
            {
                "schema_version": "diagnostics-study/1",
                "unified_manifest_schema": UNIFIED_RUN_MANIFEST_SCHEMA,
                "task_id": "DIAGNOSTIC_STUDY",
                "run_kind": "analysis",
                "parent_run_id": None,
                "execution_status": "completed",
                "run_id": run_id,
                "request": request.model_dump(mode="json"),
                "replay_digest": response.replay_digest,
                "artifacts": {"result.json": result_sha},
                "code": CODE_IDENTITY,
                "source_manifest": self._display_source_path(self._manifests["Ar I"]),
                "source_raw_sha256": ar_i_src.raw_sha256,
                "evidence_level": "E3",
                "simulation_assumption_only": True,
                "experimental_validation": False,
            },
        )
        _write_json_atomic(
            run_dir / "receipt.json",
            {
                "schema_version": "diagnostics-receipt/1",
                "run_id": run_id,
                "status": "completed",
                "manifest_sha256": manifest_sha,
            },
        )
        return response

    def artifact(self, run_id: str, name: str) -> Path:
        if not RUN_ID_PATTERN.fullmatch(run_id):
            raise SimulatorInvalidRequestError("invalid run_id format")
        if name not in _DOWNLOADS:
            raise SimulatorNotFoundError(f"unknown diagnostics artifact: {name}")

        raw_run_dir = self._runs_root / run_id
        try:
            reject_linked_path(raw_run_dir)
            runs_root_resolved = self._runs_root.resolve()
            run_dir = raw_run_dir.resolve()
            if not run_dir.is_relative_to(runs_root_resolved):
                raise SimulatorInvalidRequestError("run_id path escapes diagnostics runs root")

            target = run_dir / name
            manifest_path = run_dir / "manifest.json"
            receipt_path = run_dir / "receipt.json"
            for candidate in (target, manifest_path, receipt_path):
                reject_linked_path(candidate)
                if not candidate.resolve().is_relative_to(run_dir):
                    raise SimulatorUnavailableError("diagnostics artifact path escapes run dir")

            if not target.is_file() or not manifest_path.is_file() or not receipt_path.is_file():
                raise SimulatorNotFoundError(f"diagnostics artifact not found: {run_id}/{name}")

            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            if (
                not isinstance(receipt, dict)
                or receipt.get("run_id") != run_id
                or receipt.get("status") != "completed"
                or not isinstance(receipt.get("manifest_sha256"), str)
            ):
                raise SimulatorUnavailableError("diagnostics receipt invalid")
            if file_sha256(manifest_path) != receipt["manifest_sha256"]:
                raise SimulatorUnavailableError("manifest.json SHA-256 mismatch against receipt")

            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if (
                not isinstance(manifest, dict)
                or manifest.get("run_id") != run_id
                or not isinstance(manifest.get("artifacts"), dict)
            ):
                raise SimulatorUnavailableError("diagnostics manifest invalid")

            if name == "result.json":
                expected = manifest["artifacts"].get("result.json")
                if not isinstance(expected, str) or file_sha256(target) != expected:
                    raise SimulatorUnavailableError("result.json SHA-256 mismatch against manifest")
        except (SimulatorInvalidRequestError, SimulatorNotFoundError, SimulatorUnavailableError):
            raise
        except FileNotFoundError as error:
            raise SimulatorNotFoundError(
                f"diagnostics artifact not found: {run_id}/{name}"
            ) from error
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            raise SimulatorUnavailableError(
                "diagnostics artifact integrity check failed"
            ) from error
        return target

    def run_species_recovery(
        self, request: SpeciesRecoveryRequest
    ) -> SpeciesRecoveryResponse:
        """Synthetic closed-loop recovery using the generic species forward operator."""
        spec = request.scientific_spec
        pop = spec.population_model
        if not isinstance(pop, SpeciesIndependentPopulationSpec):
            raise SimulatorInvalidRequestError(
                "species recovery requires species_independent_population"
            )
        component = pop.component_or_none(request.species_id)
        if component is None:
            raise SimulatorInvalidRequestError(
                f"species recovery has no population component for {request.species_id!r}"
            )
        if not isinstance(component, BoltzmannSpeciesPopulationComponent):
            raise SimulatorInvalidRequestError(
                "species recovery currently supports boltzmann_upper_column components only"
            )
        payload = spec.model_dump(mode="json")
        for entry in payload["population_model"]["components"]:
            if entry["species_id"] == request.species_id:
                entry["excitation_temperature_eV"] = request.true_excitation_temperature_eV
                entry["total_upper_column_density_m2"] = (
                    request.true_total_upper_column_density_m2
                )
                break
        try:
            truth_spec = ScientificModelSpec.model_validate(payload)
            truth_result = synthesize_species_independent_spectrum(truth_spec)
            observed_wavelength_m = np.asarray(
                truth_result.emergent_spectrum.wavelength_m, dtype=np.float64
            )
            observed_density = np.asarray(
                truth_result.emergent_spectrum.spectral_density, dtype=np.float64
            )
            recovery = recover_species_boltzmann_component(
                spec,
                request.species_id,
                observed_wavelength_m,
                observed_density,
                initial_excitation_temperature_eV=request.initial_excitation_temperature_eV,
                initial_total_upper_column_density_m2=(
                    request.initial_total_upper_column_density_m2
                ),
                temperature_bounds_eV=request.temperature_bounds_eV,
                column_bounds_m2=request.column_bounds_m2,
                max_evaluations=request.max_evaluations,
            )
        except (ValueError, TypeError, KeyError) as error:
            raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error
        blocking_reasons = (
            [recovery.reason_code] if recovery.status == "blocked" and recovery.reason_code else []
        )
        return SpeciesRecoveryResponse(
            status=recovery.status,
            reason_code=recovery.reason_code,
            blocking_reasons=blocking_reasons,
            species_id=recovery.species_id,
            catalog_id=None if spec.species_catalog is None else spec.species_catalog.catalog_id,
            transfer_mode=spec.transfer_model.mode,
            true_excitation_temperature_eV=request.true_excitation_temperature_eV,
            true_total_upper_column_density_m2=request.true_total_upper_column_density_m2,
            initial_excitation_temperature_eV=request.initial_excitation_temperature_eV,
            initial_total_upper_column_density_m2=(
                request.initial_total_upper_column_density_m2
            ),
            temperature_bounds_eV=request.temperature_bounds_eV,
            column_bounds_m2=request.column_bounds_m2,
            fitted_excitation_temperature_eV=recovery.fitted_excitation_temperature_eV,
            fitted_total_upper_column_density_m2=(
                recovery.fitted_total_upper_column_density_m2
            ),
            objective=recovery.objective,
            evaluations=recovery.evaluations,
            evidence_level=recovery.evidence_level,
            synthetic_test_only=recovery.synthetic_test_only,
            explicit_limitations=list(recovery.explicit_limitations),
        )

    def run_molecular_study(self, request: N2TrotRecoveryRequest) -> N2TrotRecoveryResult:
        """Execute synthetic N2 SPS Hund (b) vs. exact 3x3 3Pi triplet T_rot recovery."""
        n2_path = self._source_root / "configs" / "models" / "n2_sps_v0_minimal_v0.1.0.yaml"
        if not n2_path.is_file():
            raise SimulatorUnavailableError(
                "缺少 N2 SPS 分子常数表 configs/models/n2_sps_v0_minimal_v0.1.0.yaml"
            )
        try:
            return run_n2_rotational_temperature_recovery(n2_path, request)
        except ValueError as error:
            raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error


service = DiagnosticsEngineService()
