"""Thin REST service for V07-D06 Transient CR, N2 SPS Molecular, and Ar/N2 Workbench.

Delegates 100% of scientific calculations to core ``arspectwin`` modules without duplicating
physics, kinetics, or optimization logic. Explicitly tags all outputs with synthetic status,
scientific applicability domain, and missing physics.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from threading import RLock
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator

from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    ParameterSpec,
    solve_inference_problem,
)
from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError, ScanAxis, TimeBinSpec
from arspectwin.instrument.sr430 import SR430Configuration, SR430SyntheticCalibration
from arspectwin.kinetics.transient_cr import (
    TRANSIENT_MISSING_PHYSICS,
    StiffMethod,
    TabulatedMaxwellianRateProvider,
    TransientCRSolution,
    TransientPlasmaDrive,
    build_maxwellian_transient_provider,
    compare_transient_against_qss,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.authoritative_entries import solve_transient_cr
from arspectwin.simulate.multispecies_scene import (
    MULTI_SPECIES_MISSING_PHYSICS,
    ArN2MixedSceneInput,
    ArN2MixedSceneResult,
    synthesize_ar_n2_mixed_scene,
)
from arspectwin.simulate.transient_sr430 import (
    TransientSR430Acquisition,
    observe_transient_sr430,
)
from arspectwin.spectra.molecular_n2_reference import (
    DEFAULT_A0_B3PIG_CM1,
    DEFAULT_A0_C3PIU_CM1,
    synthesize_n2_sps_triplet_reference,
)
from arspectwin.spectra.molecular_n2_sps import (
    load_n2_sps_catalog,
    synthesize_n2_sps_spectrum,
)
from backend.m1_simulator import (
    SimulatorInvalidRequestError,
    SimulatorUnavailableError,
    _sanitize_error,
)
from backend.m2_simulator import M2SimulatorService, M2SourceBindingSummary
from backend.m2_simulator import service as m2_service
from backend.runs import PROJECT_ROOT, display_path

DEFAULT_N2_CATALOG_PATH = PROJECT_ROOT / "configs" / "models" / "n2_sps_v0_minimal_v0.1.0.yaml"
_FWHM_TO_SIGMA = 1.0 / (2.0 * math.sqrt(2.0 * math.log(2.0)))


class WorkbenchV07StatusResponse(BaseModel):
    available: bool
    n2_catalog_available: bool
    n2_catalog_path: str
    n2_catalog_sha256: str | None
    transient_m2_available: bool
    transient_m2_reason: str | None
    eedf_available: bool
    capabilities: list[str]
    n2_missing_physics: list[str]
    multispecies_missing_physics: list[str]
    transient_missing_physics: list[str]
    evidence_level: Literal["E2", "E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


class N2SPSRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    rotational_temperature_K: float = Field(default=650.0, ge=150.0, le=3000.0)
    upper_v0_column_density_m2: float = Field(default=2.0e14, ge=1.0e11, le=1.0e21)
    ilsf_fwhm_nm: float = Field(default=0.25, ge=0.08, le=1.5)
    wavelength_medium: Literal["air", "vacuum"] = "air"
    band_ids: list[str] = Field(default_factory=lambda: ["n2-sps-0-0", "n2-sps-0-1", "n2-sps-0-2"])
    compare_triplet_reference: bool = True
    run_trot_diagnostic: bool = True
    noise_relative_std: float = Field(default=0.015, ge=0.0, le=0.2)
    random_seed: int = Field(default=20261213, ge=0, le=2**31 - 1)


class N2TrotDiagnosticSummary(BaseModel):
    source_model: Literal["exact_3pi_triplet_reference", "hund_case_b_spin_summed"]
    fitted_model: Literal["hund_case_b_spin_summed"] = "hund_case_b_spin_summed"
    true_t_rot_K: float
    estimated_t_rot_K: float | None
    bias_K: float | None
    relative_bias: float | None
    reduced_statistic: float | None
    status: Literal["converged", "blocked"]
    applicability_warning: str


class N2SPSResponse(BaseModel):
    catalog_id: str
    catalog_sha256: str
    wavelength_medium: Literal["air", "vacuum"]
    band_ids: list[str]
    band_head_wavelengths_nm: dict[str, float]
    rotational_partition_function: float
    tail_population_fraction: float
    wavelength_nm: list[float]
    case_b_radiance_W_m2_sr_m: list[float]
    triplet_radiance_W_m2_sr_m: list[float] | None
    triplet_relative_l2_diff: float | None
    trot_diagnostic: N2TrotDiagnosticSummary | None
    applicability_notes: list[str]
    evidence_level: Literal["E2", "E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


class ArN2SourceConditions(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True, frozen=True)

    n2_rotational_temperature_K: float = Field(default=650.0, ge=150.0, le=3000.0)
    n2_upper_v0_column_density_m2: float = Field(default=1.5e14, ge=1.0e11, le=1.0e21)
    ar_blend_population_m3: float = Field(default=1.0e14, gt=0.0, le=1.0e22)
    ar_isolated_population_m3: float = Field(default=1.2e14, gt=0.0, le=1.0e22)
    n2_use_triplet_reference: bool = False


class ArN2MixedRequest(ArN2SourceConditions):
    model_config = ConfigDict(strict=False, frozen=False)

    line_of_sight_m: float = Field(default=0.05, gt=0.0, le=5.0)
    ilsf_fwhm_nm: float = Field(default=0.15, ge=0.04, le=1.0)
    wavelength_medium: Literal["air", "vacuum"] = "air"


class BlendFeatureRow(BaseModel):
    ar_transition_id: str
    ar_wavelength_nm: float
    n2_band_id: str
    nearest_n2_line_wavelength_nm: float
    separation_nm: float
    n2_to_ar_center_ratio: float | None


class ArN2MixedResponse(BaseModel):
    coupling_regime: Literal["independent_prescribed_populations_superposition"]
    n2_coupling_model: str
    wavelength_medium: Literal["air", "vacuum"]
    combined_sha256: str
    wavelength_nm: list[float]
    ar_i_radiance_W_m2_sr_m: list[float]
    n2_sps_radiance_W_m2_sr_m: list[float]
    combined_radiance_W_m2_sr_m: list[float]
    ar_i_integrated_radiance_W_m2_sr: float
    n2_sps_integrated_radiance_W_m2_sr: float
    combined_integrated_radiance_W_m2_sr: float
    blended_features: list[BlendFeatureRow]
    missing_physics: list[str]
    evidence_level: Literal["E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


class TransientHiPIMSRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    kinetics_model: Literal["maxwellian_m2_cr", "eedf_steady_state_notice"] = "maxwellian_m2_cr"
    method: StiffMethod = "Radau"
    pulse_width_us: float = Field(default=20.0, ge=2.0, le=100.0)
    peak_te_eV: float = Field(default=3.8, ge=1.2, le=5.0)
    base_te_eV: float = Field(default=1.0, ge=1.0, le=3.0)
    peak_ne_m3: float = Field(default=5.0e17, ge=1.0e14, le=1.0e19)
    neutral_argon_density_m3: float = Field(default=1.0e21, ge=1.0e18, le=1.0e23)
    gate_width_us: float = Field(default=4.0, ge=0.5, le=20.0)
    bin_count: int = Field(default=16, ge=4, le=40)
    trigger_delay_us: float = Field(default=2.0, ge=0.0, le=20.0)
    trigger_jitter_std_us: float = Field(default=0.8, ge=0.0, le=5.0)
    acquired_windows: int = Field(default=200, ge=1, le=100_000)

    @model_validator(mode="after")
    def _validate_temperatures(self) -> TransientHiPIMSRequest:
        if self.peak_te_eV < self.base_te_eV:
            raise ValueError("peak_te_eV must be >= base_te_eV")
        return self


class TransientHiPIMSResponse(BaseModel):
    kinetics_model: str
    method: StiffMethod
    scope_notice: str
    time_us: list[float]
    drive_te_eV: list[float]
    drive_ne_m3: list[float]
    excited_4s_total_m3: list[float]
    excited_4p_total_m3: list[float]
    qss_excited_4p_total_m3: list[float]
    max_excited_relative_lag: float
    peak_lag_time_us: float
    max_conservation_error: float
    setpoints_nm: list[float]
    time_bin_centers_us: list[float]
    expected_counts_2d: list[list[float]]
    per_trigger_jitter_extra_var_2d: list[list[float]]
    peak_instantaneous_rate_counts_s: float
    jitter_tail_probability: float
    max_quadrature_subintervals_used: int
    missing_physics: list[str]
    evidence_level: Literal["E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


@dataclass(frozen=True)
class TransientArSource:
    atomic: AtomicSnapshot
    provider: TabulatedMaxwellianRateProvider
    solution: TransientCRSolution
    source_bindings: tuple[M2SourceBindingSummary, ...]


def _canonical_sha256(payload: object) -> str:
    raw = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return f"sha256:{hashlib.sha256(raw).hexdigest()}"


def _max_rotational_quantum_for(t_rot_K: float) -> int:
    """Scale rotational cutoff N_max with T_rot so tail_frac stays < 1e-3 up to 3000 K."""
    return int(min(130, max(55, math.ceil(2.6 * math.sqrt(max(t_rot_K, 150.0) / 2.6)) + 16)))


def _uv_ar_i_reference_snapshot() -> tuple[AtomicSnapshot, str]:
    """Portable synthetic UV Ar I illustration near N2 SPS (0,1) 357.69 nm band head."""
    src_hash = _canonical_sha256(
        {"fixture": "v07d-uv-ar-i-superposition-illustration", "lines_nm": [357.66, 360.65]}
    )
    snap = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="v07d-uv-ar-i-superposition-illustration",
        sources=(
            SourceRecord(
                source_id="src-ar-uv-synthetic-illustration",
                source_version="synthetic-illustration-only",
                access_date=date(2026, 12, 13),
                source_hash=src_hash,
                license_status=LicenseStatus.UNKNOWN,
            ),
        ),
        levels=(
            AtomicLevel(
                level_id="ar-i-4s-lo",
                species="Ar I",
                display_name="4s[3/2]2",
                energy_eV=11.548,
                degeneracy=5,
                source_id="src-ar-uv-synthetic-illustration",
            ),
            AtomicLevel(
                level_id="ar-i-5p-blend",
                species="Ar I",
                display_name="5p-blend (357.66 nm)",
                energy_eV=15.014,
                degeneracy=5,
                source_id="src-ar-uv-synthetic-illustration",
            ),
            AtomicLevel(
                level_id="ar-i-5p-isolated",
                species="Ar I",
                display_name="5p-isolated (360.65 nm)",
                energy_eV=14.986,
                degeneracy=3,
                source_id="src-ar-uv-synthetic-illustration",
            ),
        ),
        transitions=(
            Transition(
                transition_id="ar-i-357.66nm",
                upper_level_id="ar-i-5p-blend",
                lower_level_id="ar-i-4s-lo",
                wavelength_nm=357.66,
                wavelength_medium=WavelengthMedium.AIR,
                einstein_a_s=2.5e6,
                source_id="src-ar-uv-synthetic-illustration",
            ),
            Transition(
                transition_id="ar-i-360.65nm",
                upper_level_id="ar-i-5p-isolated",
                lower_level_id="ar-i-4s-lo",
                wavelength_nm=360.65,
                wavelength_medium=WavelengthMedium.AIR,
                einstein_a_s=1.8e6,
                source_id="src-ar-uv-synthetic-illustration",
            ),
        ),
    )
    return snap, _canonical_sha256(snap.model_dump(mode="json"))


class TransientMolecularWorkbenchService:
    """Thread-safe thin orchestrator for V07-D06 workbench endpoints."""

    def __init__(
        self, n2_catalog_path: Path = DEFAULT_N2_CATALOG_PATH, *,
        plasma_database: M2SimulatorService | None = None,
    ) -> None:
        self._n2_path = n2_catalog_path
        self._plasma_database = plasma_database or m2_service
        self._lock = RLock()
        self._provider_cache: (
            tuple[tuple[tuple[str, str], ...], TabulatedMaxwellianRateProvider] | None
        ) = None

    def _get_transient_provider(self) -> tuple[
        AtomicSnapshot, TabulatedMaxwellianRateProvider, tuple[M2SourceBindingSummary, ...],
    ]:
        inputs = self._plasma_database._load_public_inputs()
        with self._lock:
            if self._provider_cache is not None and self._provider_cache[0] == inputs.fingerprint:
                return (
                    inputs.atomic_loaded.snapshot, self._provider_cache[1], inputs.source_bindings,
                )
            provider = build_maxwellian_transient_provider(
                atomic=inputs.atomic_loaded.snapshot,
                resonance=inputs.resonance,
                resonance_1s4_id=inputs.resonance_1s4_id,
                resonance_1s2_id=inputs.resonance_1s2_id,
                ground_mapped=inputs.ground_mapped,
                stepwise_mapped=inputs.stepwise_mapped,
                mixing_mapped=inputs.mixing_mapped,
                temperature_grid_eV=(1.0, 2.0, 3.0, 4.0, 5.0),
                beta_1s4=0.01,
                beta_1s2=0.1,
                onset_policy="zero_onset",
            )
            self._provider_cache = (inputs.fingerprint, provider)
            return inputs.atomic_loaded.snapshot, provider, inputs.source_bindings

    def solve_transient_source(
        self, drive: TransientPlasmaDrive, *, method: StiffMethod,
    ) -> TransientArSource:
        """Solve the shared ground-initialized 15-state model without an instrument."""
        try:
            atomic, provider, bindings = self._get_transient_provider()
        except SimulatorUnavailableError:
            raise
        except Exception as error:
            raise SimulatorUnavailableError(_sanitize_error(error)) from error
        y0 = np.zeros(len(provider.state_ids), dtype=np.float64)
        ground_idx = (
            provider.state_ids.index("ar-i-ground") if "ar-i-ground" in provider.state_ids else 0
        )
        y0[ground_idx] = drive.neutral_argon_density_m3
        return TransientArSource(
            atomic, provider,
            solve_transient_cr(
                provider, drive, initial_populations_m3=y0,
                eval_times_s=np.linspace(drive.t_start_s, drive.t_end_s, 121, dtype=np.float64),
                method=method, rtol=1e-7, atol_rel=1e-15,
            ),
            bindings,
        )

    def status(self) -> WorkbenchV07StatusResponse:
        n2_ok = False
        n2_sha: str | None = None
        if self._n2_path.is_file():
            try:
                _, n2_sha = load_n2_sps_catalog(self._n2_path)
                n2_ok = True
            except Exception:
                n2_ok = False

        m2_status = self._plasma_database.status()
        m2_ok = bool(m2_status.available)
        m2_reason = None if m2_ok else (m2_status.message or "M2 public data unavailable")
        return WorkbenchV07StatusResponse(
            available=n2_ok,
            n2_catalog_available=n2_ok,
            n2_catalog_path=display_path(self._n2_path),
            n2_catalog_sha256=n2_sha,
            transient_m2_available=m2_ok,
            transient_m2_reason=m2_reason,
            eedf_available=m2_ok,
            capabilities=[
                "n2_sps_v0_hund_case_b",
                "n2_sps_exact_3pi_triplet_reference",
                "n2_rotational_temperature_diagnostic",
                "ar_i_n2_sps_prescribed_superposition",
                "hipims_stiff_transient_cr_radau_bdf",
                "finite_gate_sr430_2d_and_jitter_covariance",
            ],
            n2_missing_physics=[
                "v_upper_ge_1_vibrational_bands_unverified",
                "lambda_doubling_and_spin_spin_perturbations",
            ],
            multispecies_missing_physics=list(MULTI_SPECIES_MISSING_PHYSICS),
            transient_missing_physics=list(TRANSIENT_MISSING_PHYSICS),
        )

    def run_n2_sps(self, request: N2SPSRequest) -> N2SPSResponse:
        if not self._n2_path.is_file():
            raise SimulatorUnavailableError("N2 SPS catalog file is missing")
        try:
            catalog, cat_sha = load_n2_sps_catalog(self._n2_path)
            medium = WavelengthMedium(request.wavelength_medium)
            band_ids = tuple(request.band_ids)
            if not band_ids:
                raise ValueError("at least one N2 SPS v'=0 band must be selected")
            sigma_m = request.ilsf_fwhm_nm * 1e-9 * _FWHM_TO_SIGMA
            # Choose wavelength window spanning selected bands with adequate resolution.
            heads = [
                b.reference_air_head_nm for b in catalog.bands if b.band_id in set(band_ids)
            ]
            if len(heads) != len(set(band_ids)):
                raise ValueError(f"unknown N2 SPS band_id in {request.band_ids}")
            wl_lo_nm = min(heads) - 4.5
            wl_hi_nm = max(heads) + 1.5
            step_nm = min(request.ilsf_fwhm_nm / 3.2, 0.05)
            n_pts = int(min(max(math.ceil((wl_hi_nm - wl_lo_nm) / step_nm) + 1, 120), 4000))
            wl_m = np.linspace(wl_lo_nm * 1e-9, wl_hi_nm * 1e-9, n_pts, dtype=np.float64)
            n_rot_max = _max_rotational_quantum_for(request.rotational_temperature_K)

            cb = synthesize_n2_sps_spectrum(
                catalog,
                rotational_temperature_K=request.rotational_temperature_K,
                upper_v0_column_density_m2=request.upper_v0_column_density_m2,
                wavelength_m=wl_m,
                wavelength_medium=medium,
                gaussian_sigma_m=sigma_m,
                band_ids=band_ids,
                max_n_upper=n_rot_max,
                catalog_sha256=cat_sha,
            )
            y_cb = cb.spectrum_v2.spectral_density

            y_trip: np.ndarray | None = None
            trip_l2: float | None = None
            if request.compare_triplet_reference:
                trip = synthesize_n2_sps_triplet_reference(
                    catalog,
                    rotational_temperature_K=request.rotational_temperature_K,
                    upper_v0_column_density_m2=request.upper_v0_column_density_m2,
                    wavelength_m=wl_m,
                    wavelength_medium=medium,
                    gaussian_sigma_m=sigma_m,
                    spin_orbit_upper_cm1=DEFAULT_A0_C3PIU_CM1,
                    spin_orbit_lower_cm1=DEFAULT_A0_B3PIG_CM1,
                    band_ids=band_ids,
                    max_j_upper=n_rot_max,
                )
                y_trip = trip.spectrum_v2.spectral_density
                denom = float(np.linalg.norm(y_trip))
                trip_l2 = float(np.linalg.norm(y_trip - y_cb) / denom) if denom > 0.0 else 0.0

            diag: N2TrotDiagnosticSummary | None = None
            if request.run_trot_diagnostic:
                # Diagnose (0,0) or first selected band using Hund case (b) against triplet/case-b.
                fit_band = (band_ids[0],)
                fit_head = next(
                    b.reference_air_head_nm for b in catalog.bands if b.band_id == fit_band[0]
                )
                fit_step_nm = min(request.ilsf_fwhm_nm / 3.5, 0.025)
                fit_lo = fit_head - 3.6
                fit_hi = fit_head + 0.9
                n_fit = int(min(max(math.ceil((fit_hi - fit_lo) / fit_step_nm) + 1, 90), 400))
                wl_fit = np.linspace(fit_lo * 1e-9, fit_hi * 1e-9, n_fit, dtype=np.float64)
                fit_t_upper = 4000.0
                n_fit_rot = _max_rotational_quantum_for(fit_t_upper)
                if request.compare_triplet_reference:
                    truth_y = synthesize_n2_sps_triplet_reference(
                        catalog,
                        rotational_temperature_K=request.rotational_temperature_K,
                        upper_v0_column_density_m2=request.upper_v0_column_density_m2,
                        wavelength_m=wl_fit,
                        wavelength_medium=medium,
                        gaussian_sigma_m=sigma_m,
                        band_ids=fit_band,
                        max_j_upper=n_rot_max,
                    ).spectrum_v2.spectral_density
                    src_label: Literal[
                        "exact_3pi_triplet_reference", "hund_case_b_spin_summed"
                    ] = "exact_3pi_triplet_reference"
                else:
                    truth_y = synthesize_n2_sps_spectrum(
                        catalog,
                        rotational_temperature_K=request.rotational_temperature_K,
                        upper_v0_column_density_m2=request.upper_v0_column_density_m2,
                        wavelength_m=wl_fit,
                        wavelength_medium=medium,
                        gaussian_sigma_m=sigma_m,
                        band_ids=fit_band,
                        max_n_upper=n_rot_max,
                        catalog_sha256=cat_sha,
                    ).spectrum_v2.spectral_density
                    src_label = "hund_case_b_spin_summed"

                peak = max(float(np.max(truth_y)), 1e-30)
                sigma_n = np.maximum(
                    max(request.noise_relative_std, 0.005) * peak,
                    max(request.noise_relative_std, 0.005) * truth_y,
                )
                rng = np.random.default_rng(request.random_seed)
                obs_y = (
                    truth_y + rng.normal(0.0, sigma_n)
                    if request.noise_relative_std > 0.0
                    else truth_y
                )
                step_m = float(wl_fit[1] - wl_fit[0])
                edges_m = np.concatenate([wl_fit - 0.5 * step_m, [wl_fit[-1] + 0.5 * step_m]])
                cfg_digest = _canonical_sha256(
                    {
                        "ilsf_fwhm_nm": request.ilsf_fwhm_nm,
                        "medium": medium.value,
                        "fit_band": fit_band,
                        "n_fit": n_fit,
                    }
                )
                obs = DiagnosticObservation(
                    observation_id="workbench-n2-trot-diag",
                    observation_kind="array_pixels",
                    wavelength_medium=medium,
                    coordinate_m=wl_fit,
                    coordinate_edges_m=edges_m,
                    values=obs_y,
                    valid_mask=np.ones(wl_fit.size, dtype=np.bool_),
                    variance=sigma_n**2,
                    data_semantics="calibrated_radiance",
                    data_origin="synthetic_simulation",
                    evidence_level="E3",
                    instrument_config_sha256=cfg_digest,
                    source_provenance={"n2_catalog": cat_sha},
                )
                t_init = max(180.0, min(3200.0, request.rotational_temperature_K * 0.78))
                prob = InferenceProblem(
                    problem_id="workbench-n2-trot",
                    forward_model=ForwardModelIdentity(
                        model_id="n2_sps_hund_case_b_v0",
                        model_family="custom",
                        population_model="rotational_boltzmann_case_b",
                        transfer_mode="optically_thin",
                        source_hashes={"n2_catalog": cat_sha},
                        review_status="simulation_assumption_only",
                    ),
                    parameters=(
                        ParameterSpec(
                            name="t_rot_K",
                            unit="K",
                            role="free",
                            value=t_init,
                            lower=150.0,
                            upper=fit_t_upper,
                            scale=100.0,
                        ),
                        ParameterSpec(
                            name="col_m2",
                            unit="m^-2",
                            role="free",
                            value=request.upper_v0_column_density_m2 * 0.8,
                            lower=1.0e9,
                            upper=1.0e23,
                            transform="log10",
                            scale=0.5,
                        ),
                    ),
                    likelihood="gaussian_wls",
                    optimizer="trf_wls_multistart",
                    max_evaluations=120,
                )
                fit_res = solve_inference_problem(
                    BoundInferenceProblem(
                        prob,
                        obs,
                        lambda p: synthesize_n2_sps_spectrum(
                            catalog,
                            rotational_temperature_K=p["t_rot_K"],
                            upper_v0_column_density_m2=p["col_m2"],
                            wavelength_m=wl_fit,
                            wavelength_medium=medium,
                            gaussian_sigma_m=sigma_m,
                            band_ids=fit_band,
                            max_n_upper=n_fit_rot,
                            catalog_sha256=cat_sha,
                        ).spectrum_v2.spectral_density,
                    )
                )
                t_est = (
                    fit_res.estimated_physical["t_rot_K"]
                    if fit_res.estimated_physical is not None
                    else None
                )
                warn = (
                    "ILSF FWHM < 0.25 nm: Hund case (b) omits F1/F2/F3 spin-orbit splitting and "
                    "incurs positive systematic T_rot bias (~14%-26%); prefer exact 3Pi triplet."
                    if request.ilsf_fwhm_nm < 0.25
                    else "ILSF FWHM >= 0.25 nm: Hund case (b) cross-model T_rot bias is < 5% "
                    "(synthetic E3 only; not experimentally validated)."
                )
                diag = N2TrotDiagnosticSummary(
                    source_model=src_label,
                    true_t_rot_K=request.rotational_temperature_K,
                    estimated_t_rot_K=t_est,
                    bias_K=(
                        None if t_est is None else float(t_est - request.rotational_temperature_K)
                    ),
                    relative_bias=(
                        None
                        if t_est is None
                        else float(
                            (t_est - request.rotational_temperature_K)
                            / request.rotational_temperature_K
                        )
                    ),
                    reduced_statistic=fit_res.reduced_statistic,
                    status=fit_res.status,
                    applicability_warning=warn,
                )

            return N2SPSResponse(
                catalog_id=catalog.catalog_id,
                catalog_sha256=cat_sha,
                wavelength_medium=request.wavelength_medium,
                band_ids=list(cb.band_ids),
                band_head_wavelengths_nm=dict(cb.band_head_wavelengths_nm),
                rotational_partition_function=cb.rotational_partition_function,
                tail_population_fraction=cb.tail_population_fraction,
                wavelength_nm=(wl_m * 1e9).tolist(),
                case_b_radiance_W_m2_sr_m=y_cb.tolist(),
                triplet_radiance_W_m2_sr_m=None if y_trip is None else y_trip.tolist(),
                triplet_relative_l2_diff=trip_l2,
                trot_diagnostic=diag,
                applicability_notes=list(catalog.applicability_and_limitations),
            )
        except ValueError as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error

    def synthesize_ar_n2_source(
        self, conditions: ArN2SourceConditions, *,
        grid_m: NDArray[np.float64],
        medium: Literal[WavelengthMedium.AIR, WavelengthMedium.VACUUM],
        line_of_sight_m: float,
        ar_sigma_m: float,
        n2_sigma_m: float,
        band_ids: tuple[str, ...] | None = None,
    ) -> ArN2MixedSceneResult:
        """Synthesize the existing two synthetic Ar lines with the selected N₂ SPS bands."""
        if not self._n2_path.is_file():
            raise SimulatorUnavailableError("N2 SPS catalog file is missing")
        try:
            n2_cat, n2_sha = load_n2_sps_catalog(self._n2_path)
            ar_snap, ar_sha = _uv_ar_i_reference_snapshot()
            return synthesize_ar_n2_mixed_scene(
                ArN2MixedSceneInput(
                    ar_snapshot=ar_snap,
                    ar_snapshot_sha256=ar_sha,
                    ar_populations_m3={
                        "ar-i-5p-blend": conditions.ar_blend_population_m3,
                        "ar-i-5p-isolated": conditions.ar_isolated_population_m3,
                    },
                    line_of_sight_m=line_of_sight_m,
                    n2_catalog=n2_cat,
                    n2_catalog_sha256=n2_sha,
                    n2_rotational_temperature_K=conditions.n2_rotational_temperature_K,
                    n2_upper_v0_column_density_m2=conditions.n2_upper_v0_column_density_m2,
                    wavelength_m=grid_m,
                    wavelength_medium=medium,
                    ar_gaussian_sigma_m=ar_sigma_m,
                    n2_gaussian_sigma_m=n2_sigma_m,
                    n2_band_ids=band_ids,
                    n2_max_rotational_quantum=_max_rotational_quantum_for(
                        conditions.n2_rotational_temperature_K
                    ),
                    n2_use_triplet_reference=conditions.n2_use_triplet_reference,
                    blend_window_nm=0.25,
                )
            )
        except ValueError as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error

    def run_ar_n2_mixed(self, request: ArN2MixedRequest) -> ArN2MixedResponse:
        medium = (
            WavelengthMedium.VACUUM if request.wavelength_medium == "vacuum"
            else WavelengthMedium.AIR
        )
        sigma_m = request.ilsf_fwhm_nm * 1e-9 * _FWHM_TO_SIGMA
        wl_m = np.linspace(353.5e-9, 362.0e-9, 851, dtype=np.float64)
        res = self.synthesize_ar_n2_source(
            request, grid_m=wl_m, medium=medium, line_of_sight_m=request.line_of_sight_m,
            ar_sigma_m=sigma_m, n2_sigma_m=sigma_m, band_ids=("n2-sps-0-1",),
        )
        try:
            return ArN2MixedResponse(
                coupling_regime=res.coupling_regime,
                n2_coupling_model=res.n2_coupling_model,
                wavelength_medium=request.wavelength_medium,
                combined_sha256=res.combined_sha256,
                wavelength_nm=(wl_m * 1e9).tolist(),
                ar_i_radiance_W_m2_sr_m=res.ar_i_spectrum_v2.spectral_density.tolist(),
                n2_sps_radiance_W_m2_sr_m=res.n2_sps_spectrum_v2.spectral_density.tolist(),
                combined_radiance_W_m2_sr_m=res.combined_spectrum_v2.spectral_density.tolist(),
                ar_i_integrated_radiance_W_m2_sr=res.ar_i_integrated_radiance_W_m2_sr,
                n2_sps_integrated_radiance_W_m2_sr=res.n2_sps_integrated_radiance_W_m2_sr,
                combined_integrated_radiance_W_m2_sr=res.combined_integrated_radiance_W_m2_sr,
                blended_features=[
                    BlendFeatureRow(
                        ar_transition_id=f.ar_transition_id,
                        ar_wavelength_nm=f.ar_wavelength_nm,
                        n2_band_id=f.n2_band_id,
                        nearest_n2_line_wavelength_nm=f.nearest_n2_line_wavelength_nm,
                        separation_nm=f.separation_nm,
                        n2_to_ar_center_ratio=f.n2_to_ar_center_ratio,
                    )
                    for f in res.blended_features
                ],
                missing_physics=list(res.missing_physics),
            )
        except ValueError as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error

    def run_transient_hipims(self, request: TransientHiPIMSRequest) -> TransientHiPIMSResponse:
        if request.kinetics_model == "eedf_steady_state_notice":
            raise SimulatorInvalidRequestError(
                "time-dependent non-Maxwellian EEDF transient CR is not scientifically approved "
                "(see EEDF-PHYS gate); select 'maxwellian_m2_cr' for closed 15-state transient CR "
                "or use the M2 EEDF tab for steady-state non-Maxwellian evaluation"
            )
        try:
            pw_s = request.pulse_width_us * 1e-6
            gate_w_s = request.gate_width_us * 1e-6
            delay_s = request.trigger_delay_us * 1e-6
            jit_s = request.trigger_jitter_std_us * 1e-6
            gh_pad = 3.5 * jit_s
            t_start = 0.0
            t_gate_start = max(gh_pad + 1e-6, delay_s + gh_pad)
            t_pulse_start = t_gate_start + 4.0e-6
            t_pulse_peak = t_pulse_start + 0.35 * pw_s
            t_pulse_end = t_pulse_start + pw_s
            t_gate_end = t_gate_start + request.bin_count * gate_w_s
            t_end = max(t_pulse_end + 30.0e-6, t_gate_end + gh_pad + 2.0e-6)

            drive = TransientPlasmaDrive(
                time_s=(t_start, t_pulse_start, t_pulse_peak, t_pulse_end, t_end),
                electron_temperature_eV=(
                    request.base_te_eV,
                    request.base_te_eV,
                    request.peak_te_eV,
                    request.base_te_eV,
                    request.base_te_eV,
                ),
                electron_density_m3=(
                    1.0e14,
                    1.0e14,
                    request.peak_ne_m3,
                    5.0e14,
                    1.0e14,
                ),
                neutral_argon_density_m3=request.neutral_argon_density_m3,
                line_of_sight_m=0.05,
            )
            source = self.solve_transient_source(drive, method=request.method)
            atomic, provider, sol = source.atomic, source.provider, source.solution
            t_eval = sol.time_s
            qss = compare_transient_against_qss(sol, provider, drive)

            # Select 5 diagnostic Ar I 4p->4s lines for the 2-D wavelength-time SR430 map.
            cand_nm = sorted(
                {round(float(tr.wavelength_nm), 4) for tr in atomic.transitions}
            )
            preferred = [750.3869, 751.4652, 763.5106, 794.8176, 811.5311]
            chosen_nm: list[float] = []
            for p_wl in preferred:
                nearest = min(cand_nm, key=lambda c: abs(c - p_wl))
                if abs(nearest - p_wl) < 0.2 and nearest not in chosen_nm:
                    chosen_nm.append(nearest)
            if not chosen_nm:
                chosen_nm = cand_nm[: min(5, len(cand_nm))]

            medium = atomic.transitions[0].wavelength_medium
            assert medium in (WavelengthMedium.AIR, WavelengthMedium.VACUUM)
            wl_lo_m = (min(chosen_nm) - 2.0) * 1e-9
            wl_hi_m = (max(chosen_nm) + 2.0) * 1e-9

            sr_cfg = SR430Configuration(
                instrument_id="v07d-workbench-sr430",
                grating=2,
                entrance_slit_m=50e-6,
                exit_slit_m=100e-6,
                counting_settings_id="v07d-workbench-pmt",
            )
            sr_cal = SR430SyntheticCalibration(
                configuration=sr_cfg,
                response_axis=ScanAxis(np.array([wl_lo_m, wl_hi_m]), medium),
                quantum_efficiency=(0.25, 0.25),
                collection_etendue_m2_sr=1.0e-12,
                monochromator_passband_m=0.15e-9,
                monochromator_transmission=0.30,
                wavelength_offset_m=0.0,
                dark_rate_counts_s=10.0,
                maximum_linear_rate_counts_s=1.0e14,
            )
            obs = observe_transient_sr430(
                sol,
                atomic,
                TransientSR430Acquisition(
                    setpoints=ScanAxis(np.asarray(chosen_nm, dtype=np.float64) * 1e-9, medium),
                    time_bins=TimeBinSpec(
                        bin_width_s=gate_w_s,
                        bin_count=request.bin_count,
                        time_zero_s=t_gate_start - delay_s,
                    ),
                    acquired_windows=(request.acquired_windows,) * len(chosen_nm),
                    configuration=sr_cfg,
                    calibration=sr_cal,
                    synthetic_test_only=True,
                    trigger_delay_s=delay_s,
                    trigger_jitter_std_s=jit_s,
                    quadrature_order=4,
                    jitter_quadrature_order=5,
                ),
                wavelength_medium=medium,
                source_bounds_m=(wl_lo_m, wl_hi_m),
                sampling_fwhm_m=0.15e-9,
                intrinsic_gaussian_sigma_pm=20.0,
                source_grid_points=501,
            )

            te_vals = [drive.evaluate(float(t))[0] for t in t_eval]
            ne_vals = [drive.evaluate(float(t))[1] for t in t_eval]
            idx_4s = [
                i for i, sid in enumerate(sol.state_ids) if "1s" in sid or "4s" in sid
            ]
            idx_4p = [
                i for i, sid in enumerate(sol.state_ids) if "2p" in sid or "4p" in sid
            ]
            if not idx_4s:
                idx_4s = list(range(1, min(5, len(sol.state_ids))))
            if not idx_4p:
                idx_4p = list(range(min(5, len(sol.state_ids)), len(sol.state_ids)))

            pop_4s = np.sum(sol.populations_m3[:, idx_4s], axis=1)
            pop_4p = np.sum(sol.populations_m3[:, idx_4p], axis=1)
            qss_4p = np.sum(qss.qss_populations_m3[:, idx_4p], axis=1)
            bin_centers_us = (
                0.5 * (obs.time_bin_edges_s[:-1] + obs.time_bin_edges_s[1:]) * 1e6
            )
            extra_var = (
                obs.per_trigger_jitter_extra_variance_per_bin.tolist()
                if obs.per_trigger_jitter_extra_variance_per_bin is not None
                else np.zeros_like(obs.expected_counts_per_bin).tolist()
            )
            return TransientHiPIMSResponse(
                kinetics_model=request.kinetics_model,
                method=request.method,
                scope_notice=(
                    "Closed 15-state Ar I reduced-CR transient solver (simulation_assumption_only; "
                    "not a self-consistent HiPIMS plasma discharge model)."
                ),
                time_us=(t_eval * 1e6).tolist(),
                drive_te_eV=te_vals,
                drive_ne_m3=ne_vals,
                excited_4s_total_m3=pop_4s.tolist(),
                excited_4p_total_m3=pop_4p.tolist(),
                qss_excited_4p_total_m3=qss_4p.tolist(),
                max_excited_relative_lag=qss.max_excited_relative_lag,
                peak_lag_time_us=qss.peak_lag_time_s * 1e6,
                max_conservation_error=sol.max_conservation_error,
                setpoints_nm=chosen_nm,
                time_bin_centers_us=bin_centers_us.tolist(),
                expected_counts_2d=obs.expected_counts_per_bin.tolist(),
                per_trigger_jitter_extra_var_2d=extra_var,
                peak_instantaneous_rate_counts_s=float(
                    np.max(obs.peak_instantaneous_rate_counts_s)
                ),
                jitter_tail_probability=obs.jitter_tail_probability_outside_nodes,
                max_quadrature_subintervals_used=obs.max_quadrature_subintervals_used,
                missing_physics=list(TRANSIENT_MISSING_PHYSICS),
            )
        except (ValueError, ScanAcquisitionBlockedError) as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error


service = TransientMolecularWorkbenchService()
