"""L5 molecular rotational temperature (T_rot) cross-model recovery diagnostic (V09.1-D).

Sunk from ``backend/transient_molecular_workbench.py`` into ``arspectwin.infer`` so
N2 SPS T_rot inversion belongs to the unified diagnostics layer instead of a legacy
V0.7 workbench service. Preserves exact Hund case (b) vs. 3x3 3Pi triplet reference
distinction and explicit applicability boundaries (< 0.25 nm warning).
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import ConfigDict, Field

from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    ParameterSpec,
    solve_inference_problem,
)
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.spectra.molecular_n2_reference import (
    DEFAULT_A0_B3PIG_CM1,
    DEFAULT_A0_C3PIU_CM1,
    synthesize_n2_sps_triplet_reference,
)
from arspectwin.spectra.molecular_n2_sps import (
    load_n2_sps_catalog,
    recommended_n2_rotational_cutoff,
    synthesize_n2_sps_spectrum,
)

_FWHM_TO_SIGMA = 1.0 / (2.0 * math.sqrt(2.0 * math.log(2.0)))


def _canonical_sha256(payload: object) -> str:
    raw = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return f"sha256:{hashlib.sha256(raw).hexdigest()}"


class N2TrotRecoveryRequest(StrictModel):
    """Input specification for synthetic N2 SPS T_rot cross-model recovery study."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    rotational_temperature_K: float = Field(default=650.0, ge=150.0, le=3000.0)
    upper_v0_column_density_m2: float = Field(default=2.0e14, ge=1.0e11, le=1.0e21)
    effective_resolution_fwhm_nm: float = Field(default=0.25, ge=0.08, le=1.5)
    wavelength_medium: Literal["air", "vacuum"] = "air"
    band_ids: tuple[str, ...] = ("n2-sps-0-0", "n2-sps-0-1", "n2-sps-0-2")
    compare_triplet_reference: bool = True
    noise_relative_std: float = Field(default=0.015, ge=0.0, le=0.2)
    random_seed: int = Field(default=20261213, ge=0, le=2**31 - 1)


class N2TrotRecoveryDiagnostic(StrictModel):
    """Fitted T_rot bias and reduced chi-square summary."""

    source_model: Literal["exact_3pi_triplet_reference", "hund_case_b_spin_summed"]
    fitted_model: Literal["hund_case_b_spin_summed"] = "hund_case_b_spin_summed"
    true_t_rot_K: float
    estimated_t_rot_K: float | None
    bias_K: float | None
    relative_bias: float | None
    reduced_statistic: float | None
    status: Literal["converged", "blocked"]
    applicability_warning: str


class N2TrotRecoveryResult(StrictModel):
    """Full synthetic N2 SPS Hund (b) vs. 3x3 3Pi triplet comparison & T_rot recovery result."""

    catalog_id: str
    catalog_sha256: str
    wavelength_medium: Literal["air", "vacuum"]
    band_ids: tuple[str, ...]
    band_head_wavelengths_nm: dict[str, float]
    rotational_partition_function: float
    tail_population_fraction: float
    wavelength_nm: list[float]
    case_b_radiance_W_m2_sr_m: list[float]
    triplet_radiance_W_m2_sr_m: list[float] | None
    triplet_relative_l2_diff: float | None
    trot_diagnostic: N2TrotRecoveryDiagnostic
    applicability_notes: tuple[str, ...]
    evidence_level: Literal["E2", "E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


def run_n2_rotational_temperature_recovery(
    catalog_path: Path,
    request: N2TrotRecoveryRequest,
) -> N2TrotRecoveryResult:
    """Execute synthetic N2 SPS Hund (b) vs. exact 3x3 3Pi triplet T_rot recovery."""
    catalog, cat_sha = load_n2_sps_catalog(catalog_path)
    medium = WavelengthMedium(request.wavelength_medium)
    band_ids = tuple(request.band_ids)
    if not band_ids:
        raise ValueError("at least one N2 SPS v'=0 band must be selected")
    sigma_m = request.effective_resolution_fwhm_nm * 1e-9 * _FWHM_TO_SIGMA
    heads = [b.reference_air_head_nm for b in catalog.bands if b.band_id in set(band_ids)]
    if len(heads) != len(set(band_ids)):
        raise ValueError(f"unknown N2 SPS band_id in {list(band_ids)}")
    wl_lo_nm = min(heads) - 4.5
    wl_hi_nm = max(heads) + 1.5
    step_nm = min(request.effective_resolution_fwhm_nm / 3.2, 0.05)
    n_pts = int(min(max(math.ceil((wl_hi_nm - wl_lo_nm) / step_nm) + 1, 120), 4000))
    wl_m = np.linspace(wl_lo_nm * 1e-9, wl_hi_nm * 1e-9, n_pts, dtype=np.float64)
    n_rot_max = recommended_n2_rotational_cutoff(request.rotational_temperature_K)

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

    fit_band = (band_ids[0],)
    fit_head = next(b.reference_air_head_nm for b in catalog.bands if b.band_id == fit_band[0])
    fit_step_nm = min(request.effective_resolution_fwhm_nm / 3.5, 0.025)
    fit_lo = fit_head - 3.6
    fit_hi = fit_head + 0.9
    n_fit = int(min(max(math.ceil((fit_hi - fit_lo) / fit_step_nm) + 1, 90), 400))
    wl_fit = np.linspace(fit_lo * 1e-9, fit_hi * 1e-9, n_fit, dtype=np.float64)
    fit_t_upper = 4000.0
    n_fit_rot = recommended_n2_rotational_cutoff(fit_t_upper)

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
        src_label: Literal["exact_3pi_triplet_reference", "hund_case_b_spin_summed"] = (
            "exact_3pi_triplet_reference"
        )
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
    obs_y = truth_y + rng.normal(0.0, sigma_n) if request.noise_relative_std > 0.0 else truth_y
    step_m = float(wl_fit[1] - wl_fit[0])
    edges_m = np.concatenate([wl_fit - 0.5 * step_m, [wl_fit[-1] + 0.5 * step_m]])
    cfg_digest = _canonical_sha256(
        {
            "effective_resolution_fwhm_nm": request.effective_resolution_fwhm_nm,
            "medium": medium.value,
            "fit_band": fit_band,
            "n_fit": n_fit,
        }
    )
    obs = DiagnosticObservation(
        observation_id="diagnostics-n2-trot-recovery",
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
        problem_id="diagnostics-n2-trot",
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
        "分辨率 FWHM < 0.25 nm：Hund case (b) 省略 F1/F2/F3 自旋–轨道分裂，"
        "存在系统正偏（约 14%–26%）；高分辨场景请改用精确 3×3 ³Π 三重态参考谱。"
        if request.effective_resolution_fwhm_nm < 0.25
        else "分辨率 FWHM >= 0.25 nm：Hund case (b) 跨模型 T_rot 偏差 < 5%"
        "（仅限合成 E3，未经实验验证）。"
    )
    diag = N2TrotRecoveryDiagnostic(
        source_model=src_label,
        true_t_rot_K=request.rotational_temperature_K,
        estimated_t_rot_K=t_est,
        bias_K=(None if t_est is None else float(t_est - request.rotational_temperature_K)),
        relative_bias=(
            None
            if t_est is None
            else float(
                (t_est - request.rotational_temperature_K) / request.rotational_temperature_K
            )
        ),
        reduced_statistic=fit_res.reduced_statistic,
        status=fit_res.status,
        applicability_warning=warn,
    )
    return N2TrotRecoveryResult(
        catalog_id=catalog.catalog_id,
        catalog_sha256=cat_sha,
        wavelength_medium=request.wavelength_medium,
        band_ids=tuple(cb.band_ids),
        band_head_wavelengths_nm=dict(cb.band_head_wavelengths_nm),
        rotational_partition_function=cb.rotational_partition_function,
        tail_population_fraction=cb.tail_population_fraction,
        wavelength_nm=(wl_m * 1e9).tolist(),
        case_b_radiance_W_m2_sr_m=y_cb.tolist(),
        triplet_radiance_W_m2_sr_m=None if y_trip is None else y_trip.tolist(),
        triplet_relative_l2_diff=trip_l2,
        trot_diagnostic=diag,
        applicability_notes=tuple(catalog.applicability_and_limitations),
    )
