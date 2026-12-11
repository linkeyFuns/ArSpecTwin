"""Explicit reference scaling from saved population fractions to spectra/pixels.

Profile coordinates retain the atomic air/vacuum convention. Photon energies use
atomic upper-minus-lower level energies, not hc divided by an air wavelength.
No populations, collision rates or additional closure assumptions are solved here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from pydantic import Field, model_validator
from scipy.constants import elementary_charge

from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.general import (
    GeneralSpectrometerObservation,
    simulate_general_spectrometer,
)
from arspectwin.schemas import AtomicSnapshot, StrictModel
from arspectwin.spectra.lines import intrinsic_spectrum

FloatArray = NDArray[np.float64]


class PopulationSpectrumRequest(StrictModel):
    schema_version: Literal["1.0.0"]
    simulation_assumption_only: Literal[True]
    ground_state_id: str = Field(min_length=1)
    total_argon_density_m3: float = Field(gt=0, allow_inf_nan=False)
    line_of_sight_m: float = Field(gt=0, allow_inf_nan=False)
    gaussian_sigma_nm: float = Field(ge=0, allow_inf_nan=False)
    lorentz_hwhm_nm: float = Field(ge=0, allow_inf_nan=False)
    source_min_nm: float = Field(gt=0, allow_inf_nan=False)
    source_max_nm: float = Field(gt=0, allow_inf_nan=False)
    source_step_nm: float = Field(gt=0, allow_inf_nan=False)
    max_relative_line_integral_error: float = Field(gt=0, le=0.1, allow_inf_nan=False)
    instrument: GeneralSpectrometerConfig

    @model_validator(mode="after")
    def finite_grid_and_model(self) -> PopulationSpectrumRequest:
        if self.source_max_nm <= self.source_min_nm:
            raise ValueError("source wavelength bounds must increase")
        if self.gaussian_sigma_nm == 0 and self.lorentz_hwhm_nm == 0:
            raise ValueError("at least one finite line width must be positive")
        intervals = (self.source_max_nm - self.source_min_nm) / self.source_step_nm
        if not np.isfinite(intervals) or intervals > 1_000_000 or intervals < 2:
            raise ValueError("reference source grid requires2..1000000 intervals")
        if not self.instrument.simulation_assumption_only or self.instrument.pixel_count > 65536:
            raise ValueError("explicit assumption-only instrument, at most65536 pixels required")
        model = self.instrument.to_model()
        if (
            self.source_min_nm * 1e-9 > model.pixel_edges_m[0]
            or self.source_max_nm * 1e-9 < model.pixel_edges_m[-1]
        ):
            raise ValueError("source bounds must cover detector pixel edges")
        return self


@dataclass(frozen=True)
class PopulationSpectrumResult:
    source_wavelength_m: FloatArray
    source_spectral_density_W_m2_sr_m: FloatArray
    integrated_line_radiance_W_m2_sr: FloatArray
    photon_energy_J: FloatArray
    observation: GeneralSpectrometerObservation
    diagnostics: dict[str, Any]


def simulate_population_spectrum(
    *,
    snapshot: AtomicSnapshot,
    state_ids: tuple[str, ...],
    population_fraction: ArrayLike,
    request: PopulationSpectrumRequest,
) -> PopulationSpectrumResult:
    """Use every atomic branch, including those outside the detector window.

    Fractions are never renormalized. Finite-grid profile loss or underresolution
    exceeding the explicit area tolerance is rejected before detector propagation.
    rng=None keeps expected counts deterministic; ADC/saturation remain distinct.
    """
    request = PopulationSpectrumRequest.model_validate(request.model_dump())
    atomic = AtomicSnapshot.model_validate(snapshot.model_dump())
    levels = {level.level_id: level for level in atomic.levels}
    if (
        request.ground_state_id in levels
        or len(state_ids) != len(set(state_ids))
        or set(state_ids) != {request.ground_state_id, *levels}
    ):
        raise ValueError("state identities must cover exactly the ground and bound excited levels")
    fractions = np.asarray(population_fraction, dtype=np.float64)
    if (
        fractions.shape != (len(state_ids),)
        or not np.all(np.isfinite(fractions))
        or np.any(fractions < 0)
        or not np.isclose(fractions.sum(), 1.0, atol=1e-10, rtol=0)
    ):
        raise ValueError("finite nonnegative normalized population fractions required; no repair")
    if not atomic.transitions:
        raise ValueError("at least one bound radiative transition required")
    media = {t.wavelength_medium for t in atomic.transitions}
    if media != {request.instrument.wavelength_medium}:
        raise ValueError("atomic/instrument wavelength medium mismatch")
    lookup = dict(zip(state_ids, fractions, strict=True))
    centers = np.array([t.wavelength_nm * 1e-9 for t in atomic.transitions])
    energy = np.array(
        [
            (levels[t.upper_level_id].energy_eV - levels[t.lower_level_id].energy_eV)
            * elementary_charge
            for t in atomic.transitions
        ]
    )
    a_values = np.array([t.einstein_a_s for t in atomic.transitions])
    if (
        not np.all(np.isfinite(centers))
        or not np.all(np.isfinite(energy))
        or not np.all(np.isfinite(a_values))
        or np.any(energy <= 0)
    ):
        raise ValueError("finite radiative positions, energy gaps and A values required")
    column = np.array([lookup[t.upper_level_id] for t in atomic.transitions])
    column *= request.total_argon_density_m3 * request.line_of_sight_m
    radiance = column * a_values * energy / (4 * np.pi)
    if not np.all(np.isfinite(radiance)):
        raise ValueError("line radiance overflow")
    intervals = int(
        np.ceil((request.source_max_nm - request.source_min_nm) / request.source_step_nm)
    )
    wavelength = np.linspace(request.source_min_nm, request.source_max_nm, intervals + 1) * 1e-9
    if np.any(centers < wavelength[0]) or np.any(centers > wavelength[-1]):
        raise ValueError("source grid must include all bound line centers, not just detector lines")
    spectrum = intrinsic_spectrum(
        wavelength,
        centers,
        radiance,
        np.full(centers.shape, request.gaussian_sigma_nm * 1e-9),
        np.full(centers.shape, request.lorentz_hwhm_nm * 1e-9),
    )
    expected = float(radiance.sum())
    sampled = float(np.trapezoid(spectrum, wavelength))
    error = abs(sampled / expected - 1) if expected > 0 else (0.0 if sampled == 0 else float("inf"))
    if not np.isfinite(error) or error > request.max_relative_line_integral_error:
        raise ValueError("line integral mismatch: finite source grid loss or underresolution")
    instrument_model = request.instrument.to_model()
    observation = simulate_general_spectrometer(
        wavelength,
        spectrum,
        instrument_model,
        wavelength_medium=request.instrument.wavelength_medium,
    )
    diagnostics = dict(
        photon_energy_convention="atomic_upper_minus_lower_energy_eV_times_elementary_charge",
        profile_coordinate_medium=request.instrument.wavelength_medium.value,
        analytic_line_sum_W_m2_sr=expected,
        sampled_source_integral_W_m2_sr=sampled,
        relative_line_integral_error=error,
        random_noise_draws=0,
        saturated_pixels=int(np.count_nonzero(observation.saturated_mask)),
        **observation.spectral_throughput_audit.manifest_record(),
    )
    return PopulationSpectrumResult(
        wavelength, spectrum, radiance, energy, observation, diagnostics
    )
