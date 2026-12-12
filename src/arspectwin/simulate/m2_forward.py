"""Forward calculation for the fixed Maxwellian Ar I 15-state model."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from arspectwin.atomic.lxcat import MappedGroundExcitation
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.general import (
    GeneralSpectrometerObservation,
    simulate_general_spectrometer,
)
from arspectwin.kinetics.electron_average import average_excitation_rate, maxwellian_reference
from arspectwin.kinetics.maxwellian_network import (
    GroundExcitationCoefficient,
    MaxwellianReferenceNetwork,
    maxwellian_deexcitation_coefficient,
)
from arspectwin.kinetics.mixing_4s import Mapped4sMixing, MixingCoefficient
from arspectwin.kinetics.ngfsrdw_stepwise import MappedStepwiseCrossSection, OnsetPolicy
from arspectwin.kinetics.stepwise_4s4p import (
    StepwiseExcitationCoefficient,
    validate_stepwise_coefficients,
)
from arspectwin.kinetics.system import PopulationConstraint, PopulationSolution, solve_population
from arspectwin.kinetics.temperature_node import assemble_temperature_node
from arspectwin.kinetics.temperature_rate_bundle import (
    PairedRate,
    TemperatureRateSelection,
    average_excited_rate,
)
from arspectwin.schemas import AtomicSnapshot
from arspectwin.simulate.broadband_forward import build_broadband_source_grid
from arspectwin.simulate.population import PopulationState
from arspectwin.spectra.cr import AtomicCRSpectrum, atomic_cr_spectrum


@dataclass(frozen=True, kw_only=True)
class M2ForwardInput:
    """Mapped sources, plasma conditions and array spectrometer for Maxwellian M2."""

    atomic: AtomicSnapshot
    resonance: AtomicSnapshot
    resonance_1s4_id: str
    resonance_1s2_id: str
    ground_mapped: tuple[MappedGroundExcitation, ...]
    stepwise_mapped: tuple[MappedStepwiseCrossSection, ...]
    mixing_mapped: tuple[Mapped4sMixing, ...]
    instrument: GeneralSpectrometerConfig
    electron_temperature_eV: float
    electron_density_m3: float
    neutral_argon_density_m3: float
    line_of_sight_m: float
    beta_1s4: float
    beta_1s2: float
    onset_policy: OnsetPolicy
    intrinsic_gaussian_sigma_pm: float
    intrinsic_lorentz_hwhm_pm: float
    source_grid_points: int


@dataclass(frozen=True)
class M2ForwardResult:
    network: MaxwellianReferenceNetwork
    selection: TemperatureRateSelection
    solution: PopulationSolution
    intrinsic: AtomicCRSpectrum
    detector: GeneralSpectrometerObservation
    max_column_conservation_error: float
    population: PopulationState | None = None


def calculate_m2_population_spectrum(
    atomic: AtomicSnapshot,
    population_by_level_m3: Mapping[str, float],
    instrument: GeneralSpectrometerConfig,
    *,
    line_of_sight_m: float,
    gaussian_sigma_m: float,
    lorentz_hwhm_m: float,
    source_grid_points: int,
    resolve_line_cores: bool = True,
) -> tuple[AtomicCRSpectrum, GeneralSpectrometerObservation]:
    """Propagate supplied M2 volume populations on the instrument wavelength axis."""
    lower_m = instrument.wavelength_min_nm * 1e-9
    upper_m = instrument.wavelength_max_nm * 1e-9
    model = instrument.to_model()
    wavelength_m = np.linspace(lower_m, upper_m, source_grid_points, dtype=np.float64)
    if resolve_line_cores:
        line_padding_m = max(8.0 * gaussian_sigma_m, 130.0 * lorentz_hwhm_m)
        selected = tuple(
            line for line in atomic.transitions
            if lower_m - line_padding_m <= line.wavelength_nm * 1e-9 <= upper_m + line_padding_m
        )
        centers = np.asarray([line.wavelength_nm * 1e-9 for line in selected], dtype=np.float64)
        adaptive = build_broadband_source_grid(
            lower_m, upper_m, centers,
            np.full(centers.shape, gaussian_sigma_m, dtype=np.float64),
            np.full(centers.shape, lorentz_hwhm_m, dtype=np.float64),
            min_ilsf_fwhm_m=float(np.min(model.ilsf_fwhm_m)),
            gaussian_core_samples=129,
            minimum_spacing_m=0.0,
            background_ilsf_divisions=24,
        )
        wavelength_m = np.unique(np.concatenate((wavelength_m, adaptive)))
    spectrum = atomic_cr_spectrum(
        atomic, atomic.transitions, wavelength_m,
        population_by_level_m3=population_by_level_m3,
        line_of_sight_m=line_of_sight_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        wavelength_medium=instrument.wavelength_medium,
    )
    detector = simulate_general_spectrometer(
        spectrum.wavelength_m,
        spectrum.spectral_density_W_m2_sr_m,
        model,
        rng=None,
        cosmic_ray_probability=0.0,
        max_ilsf_truncated_mass_fraction=1.0e-3,
        wavelength_medium=spectrum.wavelength_medium,
    )
    return spectrum, detector


def _ground_rates_at_temperature(
    mapped: tuple[MappedGroundExcitation, ...],
    atomic: AtomicSnapshot,
    temperature_eV: float,
) -> tuple[PairedRate, ...]:
    """Compute exact Maxwellian ground excitation/deexcitation pairs from LXCat Puech tables."""

    max_energy_eV = min(process.energy_eV[-1] for process in mapped)
    distribution = maxwellian_reference(temperature_eV, max_energy_eV=max_energy_eV, points=4001)
    levels = {level.level_id: level for level in atomic.levels}
    rates: list[PairedRate] = []
    for process in mapped:
        level = levels[process.atomic_level_id]
        averaged = average_excitation_rate(process, distribution, max_uncovered_probability=1e-6)
        forward = averaged.rate_coefficient_m3_s
        reverse = maxwellian_deexcitation_coefficient(
            forward,
            gap_eV=level.energy_eV,
            temperature_eV=temperature_eV,
            lower_degeneracy=1,
            upper_degeneracy=level.degeneracy,
        )
        rates.append(
            PairedRate(
                family="ground",
                process_id=process.process_id,
                lower_level_id="ar-i-ground",
                upper_level_id=level.level_id,
                electron_temperature_eV=temperature_eV,
                onset_policy="shared_ground",
                atomic_gap_eV=level.energy_eV,
                nominal_threshold_eV=process.threshold_eV,
                lower_degeneracy=1,
                upper_degeneracy=level.degeneracy,
                excitation_m3_s=forward,
                deexcitation_m3_s=reverse,
                origin="direct_average",
            )
        )
    return tuple(rates)


def calculate_m2_forward(inputs: M2ForwardInput) -> M2ForwardResult:
    """Average the mapped channels, solve populations, then form thin radiance and counts."""
    atomic = inputs.atomic
    instrument_cfg = inputs.instrument
    te = inputs.electron_temperature_eV
    ground_rows = _ground_rates_at_temperature(inputs.ground_mapped, atomic, te)
    stepwise_rows: list[PairedRate] = []
    for stepwise_item in inputs.stepwise_mapped:
        rate_row, _ = average_excited_rate(
            stepwise_item, atomic, te, onset_policy=inputs.onset_policy
        )
        stepwise_rows.append(rate_row)
    mixing_rows: list[PairedRate] = []
    for mixing_item in inputs.mixing_mapped:
        rate_row, _ = average_excited_rate(
            mixing_item, atomic, te, onset_policy=inputs.onset_policy
        )
        mixing_rows.append(rate_row)

    ground_coeffs = tuple(
        GroundExcitationCoefficient(
            r.process_id, r.upper_level_id, r.nominal_threshold_eV, r.excitation_m3_s
        )
        for r in ground_rows
    )
    stepwise_coeffs = tuple(
        StepwiseExcitationCoefficient(
            r.process_id,
            r.lower_level_id,
            r.upper_level_id,
            r.atomic_gap_eV,
            r.excitation_m3_s,
        )
        for r in stepwise_rows
    )
    validate_stepwise_coefficients(atomic, stepwise_coeffs, coverage_mode="declared_subset")
    mixing_coeffs = tuple(
        MixingCoefficient(
            r.process_id,
            r.lower_level_id,
            r.upper_level_id,
            r.atomic_gap_eV,
            r.excitation_m3_s,
        )
        for r in mixing_rows
    )
    selected = TemperatureRateSelection(
        electron_temperature_eV=te,
        onset_policy=inputs.onset_policy,
        ground=ground_coeffs,
        stepwise=stepwise_coeffs,
        mixing=mixing_coeffs,
        coverage_mode="strict",
        missing_pairs=(),
        coverage_basis="frozen_14_34_6",
        expected_stepwise_pairs=tuple(
            (c.lower_level_id, c.upper_level_id) for c in stepwise_coeffs
        ),
    )
    network = assemble_temperature_node(
        atomic,
        inputs.resonance,
        selected,
        electron_density_m3=inputs.electron_density_m3,
        escape_factors={
            inputs.resonance_1s4_id: inputs.beta_1s4,
            inputs.resonance_1s2_id: inputs.beta_1s2,
        },
    )
    matrix = network.system.matrix_s
    col_conservation_error = float(np.max(np.abs(matrix.sum(axis=0))))
    solution = solve_population(
        network.system,
        PopulationConstraint(total_density_m3=inputs.neutral_argon_density_m3),
    )
    pop_by_state = {
        state_id: float(density)
        for state_id, density in zip(network.system.state_ids, solution.population_m3, strict=True)
    }

    intrinsic, detector = calculate_m2_population_spectrum(
        atomic, pop_by_state, instrument_cfg,
        line_of_sight_m=inputs.line_of_sight_m,
        gaussian_sigma_m=inputs.intrinsic_gaussian_sigma_pm * 1e-12,
        lorentz_hwhm_m=inputs.intrinsic_lorentz_hwhm_pm * 1e-12,
        source_grid_points=inputs.source_grid_points,
        # The published Maxwellian preview and its artifacts use the uniform grid.
        resolve_line_cores=False,
    )
    population = PopulationState(
        species="Ar I",
        role="kinetics",
        scope="reduced_network",
        quantity="number_density_m3",
        level_ids=network.system.state_ids,
        values=tuple(map(float, solution.population_m3)),
        model="maxwellian_cr_15_state",
        state_space_id=atomic.snapshot_id,
        total_number_density_m3=inputs.neutral_argon_density_m3,
        line_of_sight_m=inputs.line_of_sight_m,
    )
    return M2ForwardResult(
        network, selected, solution, intrinsic, detector, col_conservation_error, population
    )
