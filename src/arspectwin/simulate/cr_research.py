"""Explicit research-only CR spectrum orchestration shared by CLI and workbench."""

from __future__ import annotations

import time
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Any, Literal, TypedDict

import numpy as np
from pydantic import Field, FiniteFloat, model_validator

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.instrument.general import (
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
)
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.cr_metrics import DEFAULT_LOS_M, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    condition_identity,
    get_model_entry,
    load_registry,
    match_condition,
    model_state_roles,
    resolve_model_asset,
    verify_model_dataset,
)
from arspectwin.spectra.cr_observables import thin_line_radiances
from arspectwin.spectra.lines import line_centers_for_medium, voigt_profile

DEFAULT_CR_MODEL_ID = "crv12_306state"
M10_MODEL_ID = "crv13_m10_explicit_560"
Positive = Annotated[float, Field(gt=0, allow_inf_nan=False, strict=True)]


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
    acceptance = metrics["solution_acceptance"]
    if any(value is False for value in acceptance.values()):
        failed = [name for name, passed in acceptance.items() if passed is False]
        raise ValueError(f"CR numerical solution failed validation: {', '.join(failed)}")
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
    if not match["in_primary_applicability_domain"]:
        warnings.append(
            "Restricted, exploratory, or unverified condition; no high-confidence diagnosis.",
        )
    if match["observed_truncation_differences"] is not None:
        warnings.append(
            "Truncation differences are empirical comparisons, not mathematical error bounds.",
        )
    if request.model_id == M10_MODEL_ID:
        warnings.append(
            "Nine Ar II states lack dedicated ionization data. Fourteen absent FAC branches "
            "have frozen indexing placeholders, not physical zero measurements.",
        )
    row = match["matched_row"] or {}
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
        timings_s={"asset_load": model.load_s, "solve_and_metrics": solve_s,
                   "spectrum_and_instrument": time.perf_counter() - start},
    )
