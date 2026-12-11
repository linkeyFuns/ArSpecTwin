"""End-to-end reduced-CR synthetic observation through the general spectrometer."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from arspectwin.instrument import (
    GeneralSpectrometerModel,
    GeneralSpectrometerObservation,
    simulate_general_spectrometer,
)
from arspectwin.kinetics import (
    EffectiveRelaxationSnapshot,
    RateCoefficientSnapshot,
    RateProcess,
    ReducedCRSimulation,
    ReducedCRTopology,
    simulate_reduced_cr,
)
from arspectwin.schemas import AtomicSnapshot, Transition
from arspectwin.spectra import AtomicCRSpectrum, atomic_cr_spectrum


@dataclass(frozen=True)
class M2SimulationResult:
    kinetics: ReducedCRSimulation
    intrinsic: AtomicCRSpectrum
    observation: GeneralSpectrometerObservation


def simulate_m2_observation(
    *,
    topology: ReducedCRTopology,
    atomic_snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    rate_snapshot: RateCoefficientSnapshot,
    instrument: GeneralSpectrometerModel,
    source_wavelength_m: ArrayLike,
    reduced_field_Td: float,
    electron_density_m3: float,
    total_argon_density_m3: float,
    line_of_sight_m: float,
    gaussian_sigma_m: ArrayLike | float,
    lorentz_hwhm_m: ArrayLike | float,
    process_overrides: dict[str, bool] | None = None,
    rate_scale_by_process_id: Mapping[str, float] | None = None,
    effective_relaxation_snapshot: EffectiveRelaxationSnapshot | None = None,
    additional_processes: tuple[RateProcess, ...] = (),
    rng: np.random.Generator | None = None,
    cosmic_ray_probability: float = 0.0,
    cosmic_ray_mean_counts: float = 0.0,
) -> M2SimulationResult:
    """Run reduced CR, optically thin emission, and instrument response at one condition."""

    media = {transition.wavelength_medium for transition in transitions}
    if len(media) != 1:
        raise ValueError("selected transitions must use one wavelength medium")
    if next(iter(media)) is not instrument.wavelength_medium:
        raise ValueError("atomic and instrument wavelength medium do not match")
    kinetics = simulate_reduced_cr(
        topology,
        atomic_snapshot,
        rate_snapshot,
        reduced_field_Td=reduced_field_Td,
        electron_density_m3=electron_density_m3,
        total_argon_density_m3=total_argon_density_m3,
        process_overrides=process_overrides,
        rate_scale_by_process_id=rate_scale_by_process_id,
        effective_relaxation_snapshot=effective_relaxation_snapshot,
        additional_processes=additional_processes,
    )
    intrinsic = atomic_cr_spectrum(
        atomic_snapshot,
        transitions,
        source_wavelength_m,
        population_by_level_m3=kinetics.population_by_state,
        line_of_sight_m=line_of_sight_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        wavelength_medium=instrument.wavelength_medium,
    )
    observation = simulate_general_spectrometer(
        intrinsic.wavelength_m,
        intrinsic.spectral_density_W_m2_sr_m,
        instrument,
        rng=rng,
        cosmic_ray_probability=cosmic_ray_probability,
        cosmic_ray_mean_counts=cosmic_ray_mean_counts,
        wavelength_medium=instrument.wavelength_medium,
    )
    return M2SimulationResult(
        kinetics=kinetics,
        intrinsic=intrinsic,
        observation=observation,
    )
