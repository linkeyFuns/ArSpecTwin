"""Forward calculation for the fixed Maxwellian and EEDF Ar I 15-state models."""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic.lxcat import MappedGroundExcitation
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.general import (
    GeneralSpectrometerObservation,
    simulate_general_spectrometer,
)
from arspectwin.kinetics.eedf_network import (
    EEDFCRSolution,
    assemble_eedf_cr_network,
    build_eedf_collision_pairs,
    solve_eedf_cr_network,
)
from arspectwin.kinetics.eedf_reverse import EnergyGapConvention, ProcessFamily
from arspectwin.kinetics.electron_average import (
    EnergyProbabilityDensity,
    average_excitation_rate,
    maxwellian_reference,
)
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
from arspectwin.schemas import AtomicSnapshot, WavelengthMedium
from arspectwin.simulate.broadband_forward import build_broadband_source_grid
from arspectwin.simulate.population import PopulationState
from arspectwin.spectra.cr import AtomicCRSpectrum, atomic_cr_spectrum
from arspectwin.spectra.lines import line_centers_for_medium
from arspectwin.spectra.photon_energy import (
    LEGACY_PHOTON_ENERGY_CONVENTION,
    PhotonEnergyConvention,
)

FloatArray = NDArray[np.float64]

EEDF_SCIENTIFIC_SCOPE_NOTE = (
    "Unreviewed 15-state Ar I CR simulation using Klein-Rosseland reverse rates with explicit "
    "energy_gap_convention ('atomic_gap' or 'nominal_threshold') and zero-onset excited "
    "cross-section interpolation. Simulation assumption only; not approved experimental validation."
)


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


@dataclass(frozen=True, kw_only=True)
class M2SourceInput:
    """Instrument-independent Maxwellian 15-state Ar I CR source specification."""

    atomic: AtomicSnapshot
    resonance: AtomicSnapshot
    resonance_1s4_id: str
    resonance_1s2_id: str
    ground_mapped: tuple[MappedGroundExcitation, ...]
    stepwise_mapped: tuple[MappedStepwiseCrossSection, ...]
    mixing_mapped: tuple[Mapped4sMixing, ...]
    electron_temperature_eV: float
    electron_density_m3: float
    neutral_argon_density_m3: float
    line_of_sight_m: float
    beta_1s4: float
    beta_1s2: float
    onset_policy: OnsetPolicy
    wavelength_medium: Literal[WavelengthMedium.AIR, WavelengthMedium.VACUUM]
    source_bounds_m: tuple[float, float]
    sampling_fwhm_m: float
    intrinsic_gaussian_sigma_pm: float
    intrinsic_lorentz_hwhm_pm: float = 0.0
    source_grid_points: int = 2001
    photon_energy_convention: PhotonEnergyConvention = LEGACY_PHOTON_ENERGY_CONVENTION


@dataclass(frozen=True)
class M2SourceResult:
    """Instrument-independent Maxwellian M2 CR populations and optically thin source spectrum."""

    network: MaxwellianReferenceNetwork
    selection: TemperatureRateSelection
    solution: PopulationSolution
    population: PopulationState
    intrinsic: AtomicCRSpectrum
    max_column_conservation_error: float
    source_wavelength_m: FloatArray


@dataclass(frozen=True, kw_only=True)
class M2EEDFSourceInput:
    """Instrument-independent non-Maxwellian EEDF 15-state Ar I CR source specification."""

    atomic: AtomicSnapshot
    resonance: AtomicSnapshot
    resonance_1s4_id: str
    resonance_1s2_id: str
    ground_mapped: tuple[MappedGroundExcitation, ...]
    stepwise_mapped: tuple[MappedStepwiseCrossSection, ...]
    mixing_mapped: tuple[Mapped4sMixing, ...]
    distribution: EnergyProbabilityDensity
    energy_gap_convention: EnergyGapConvention
    electron_density_m3: float
    neutral_argon_density_m3: float
    line_of_sight_m: float
    beta_1s4: float
    beta_1s2: float
    wavelength_medium: Literal[WavelengthMedium.AIR, WavelengthMedium.VACUUM]
    source_bounds_m: tuple[float, float]
    sampling_fwhm_m: float
    intrinsic_gaussian_sigma_pm: float
    intrinsic_lorentz_hwhm_pm: float = 0.0
    source_grid_points: int = 2001
    photon_energy_convention: PhotonEnergyConvention = LEGACY_PHOTON_ENERGY_CONVENTION
    max_uncovered_probability: float = 1e-6
    excited_onset_policy: Literal["zero_onset"] = "zero_onset"
    source_sha256_by_family: dict[ProcessFamily, str] | None = None


@dataclass(frozen=True)
class M2EEDFSourceResult:
    """Instrument-independent EEDF CR populations and optically thin source spectrum."""

    solution: EEDFCRSolution
    population: PopulationState
    intrinsic: AtomicCRSpectrum
    distribution: EnergyProbabilityDensity
    energy_gap_convention: EnergyGapConvention
    excited_onset_policy: Literal["zero_onset"]
    source_wavelength_m: FloatArray
    review_status: Literal["unreviewed"] = "unreviewed"
    simulation_assumption_only: Literal[True] = True
    scientific_scope_note: str = EEDF_SCIENTIFIC_SCOPE_NOTE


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


def _is_finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _validate_m2_species_and_domain(
    atomic: AtomicSnapshot,
    *,
    source_bounds_m: tuple[float, float],
    sampling_fwhm_m: float,
    gaussian_sigma_m: float,
    lorentz_hwhm_m: float,
    line_of_sight_m: float,
    source_grid_points: int,
    beta_1s4: float,
    beta_1s2: float,
) -> tuple[float, float]:
    species = {level.species for level in atomic.levels}
    if species != {"Ar I"}:
        raise ValueError(f"M2 CR source supports only single-species Ar I, got {sorted(species)}")
    lower_m, upper_m = source_bounds_m
    if (
        not _is_finite_number(lower_m)
        or not _is_finite_number(upper_m)
        or lower_m <= 0.0
        or upper_m <= lower_m
    ):
        raise ValueError("source_bounds_m must be finite, positive, and strictly increasing")
    if not _is_finite_number(sampling_fwhm_m) or sampling_fwhm_m <= 0.0:
        raise ValueError("sampling_fwhm_m must be finite and positive")
    if (
        not _is_finite_number(gaussian_sigma_m)
        or gaussian_sigma_m < 0.0
        or not _is_finite_number(lorentz_hwhm_m)
        or lorentz_hwhm_m < 0.0
        or (gaussian_sigma_m == 0.0 and lorentz_hwhm_m == 0.0)
    ):
        raise ValueError("intrinsic line broadening widths must be finite, nonnegative, and > 0")
    if not _is_finite_number(line_of_sight_m) or line_of_sight_m <= 0.0:
        raise ValueError("line_of_sight_m must be finite and positive")
    if type(source_grid_points) is not int or source_grid_points < 2:
        raise ValueError("source_grid_points must be an integer >= 2")
    for label, beta in (("beta_1s4", beta_1s4), ("beta_1s2", beta_1s2)):
        if not _is_finite_number(beta) or not 0.0 <= beta <= 1.0:
            raise ValueError(f"{label} must be finite and lie in [0, 1]")
    return float(lower_m), float(upper_m)


def _build_m2_adaptive_source_grid(
    atomic: AtomicSnapshot,
    *,
    wavelength_medium: Literal[WavelengthMedium.AIR, WavelengthMedium.VACUUM],
    lower_m: float,
    upper_m: float,
    sampling_fwhm_m: float,
    gaussian_sigma_m: float,
    lorentz_hwhm_m: float,
    source_grid_points: int,
) -> FloatArray:
    base_grid = np.linspace(lower_m, upper_m, source_grid_points, dtype=np.float64)
    line_padding_m = max(8.0 * gaussian_sigma_m, 130.0 * lorentz_hwhm_m)
    all_centers_m, _ = line_centers_for_medium(atomic.transitions, wavelength_medium)
    in_pad = (all_centers_m >= lower_m - line_padding_m) & (
        all_centers_m <= upper_m + line_padding_m
    )
    selected_centers = all_centers_m[in_pad]
    adaptive = build_broadband_source_grid(
        lower_m,
        upper_m,
        selected_centers,
        np.full(selected_centers.shape, gaussian_sigma_m, dtype=np.float64),
        np.full(selected_centers.shape, lorentz_hwhm_m, dtype=np.float64),
        min_ilsf_fwhm_m=sampling_fwhm_m,
        gaussian_core_samples=129,
        minimum_spacing_m=0.0,
        background_ilsf_divisions=24,
    )
    grid = np.asarray(np.unique(np.concatenate((base_grid, adaptive))), dtype=np.float64)
    grid.setflags(write=False)
    return grid


def _zero_onset_excited_channel(
    channel: MappedStepwiseCrossSection | Mapped4sMixing,
) -> MappedStepwiseCrossSection | Mapped4sMixing:
    """Apply the declared zero-onset interpolant to excited NGFSRDW channels."""
    table = channel.process
    threshold = table.threshold_eV
    if (
        threshold is None
        or not _is_finite_number(threshold)
        or threshold <= 0.0
        or not channel.threshold_interval_supported
    ):
        raise ValueError("NGFSRDW source lacks its declared positive threshold interval")
    energy = np.asarray(table.energy_eV, dtype=np.float64)
    sigma = np.asarray(table.cross_section_m2, dtype=np.float64)
    if (
        energy.ndim != 1
        or energy.size < 2
        or sigma.shape != energy.shape
        or not np.all(np.isfinite(energy))
        or not np.all(np.isfinite(sigma))
        or np.any(np.diff(energy) <= 0.0)
        or np.any(sigma < 0.0)
    ):
        raise ValueError("NGFSRDW cross section must have finite strictly increasing energy_eV")
    first_above = bisect_right(table.energy_eV, threshold)
    return replace(
        channel,
        process=replace(
            table,
            energy_eV=(threshold, *table.energy_eV[first_above:]),
            cross_section_m2=(0.0, *table.cross_section_m2[first_above:]),
        ),
    )


def _solve_maxwellian_cr(
    *,
    atomic: AtomicSnapshot,
    resonance: AtomicSnapshot,
    resonance_1s4_id: str,
    resonance_1s2_id: str,
    ground_mapped: tuple[MappedGroundExcitation, ...],
    stepwise_mapped: tuple[MappedStepwiseCrossSection, ...],
    mixing_mapped: tuple[Mapped4sMixing, ...],
    electron_temperature_eV: float,
    electron_density_m3: float,
    neutral_argon_density_m3: float,
    line_of_sight_m: float,
    beta_1s4: float,
    beta_1s2: float,
    onset_policy: OnsetPolicy,
) -> tuple[
    MaxwellianReferenceNetwork,
    TemperatureRateSelection,
    PopulationSolution,
    dict[str, float],
    float,
    PopulationState,
]:
    te = electron_temperature_eV
    ground_rows = _ground_rates_at_temperature(ground_mapped, atomic, te)
    stepwise_rows: list[PairedRate] = []
    for stepwise_item in stepwise_mapped:
        rate_row, _ = average_excited_rate(
            stepwise_item, atomic, te, onset_policy=onset_policy
        )
        stepwise_rows.append(rate_row)
    mixing_rows: list[PairedRate] = []
    for mixing_item in mixing_mapped:
        rate_row, _ = average_excited_rate(
            mixing_item, atomic, te, onset_policy=onset_policy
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
        onset_policy=onset_policy,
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
        resonance,
        selected,
        electron_density_m3=electron_density_m3,
        escape_factors={
            resonance_1s4_id: beta_1s4,
            resonance_1s2_id: beta_1s2,
        },
    )
    matrix = network.system.matrix_s
    col_conservation_error = float(np.max(np.abs(matrix.sum(axis=0))))
    solution = solve_population(
        network.system,
        PopulationConstraint(total_density_m3=neutral_argon_density_m3),
    )
    pop_by_state = {
        state_id: float(density)
        for state_id, density in zip(network.system.state_ids, solution.population_m3, strict=True)
    }
    population = PopulationState(
        species="Ar I",
        role="kinetics",
        scope="reduced_network",
        quantity="number_density_m3",
        level_ids=network.system.state_ids,
        values=tuple(map(float, solution.population_m3)),
        model="maxwellian_cr_15_state",
        state_space_id=atomic.snapshot_id,
        total_number_density_m3=neutral_argon_density_m3,
        line_of_sight_m=line_of_sight_m,
    )
    return network, selected, solution, pop_by_state, col_conservation_error, population


def calculate_m2_forward(inputs: M2ForwardInput) -> M2ForwardResult:
    """Average the mapped channels, solve populations, then form thin radiance and counts."""
    network, selected, solution, pop_by_state, col_conservation_error, population = (
        _solve_maxwellian_cr(
            atomic=inputs.atomic,
            resonance=inputs.resonance,
            resonance_1s4_id=inputs.resonance_1s4_id,
            resonance_1s2_id=inputs.resonance_1s2_id,
            ground_mapped=inputs.ground_mapped,
            stepwise_mapped=inputs.stepwise_mapped,
            mixing_mapped=inputs.mixing_mapped,
            electron_temperature_eV=inputs.electron_temperature_eV,
            electron_density_m3=inputs.electron_density_m3,
            neutral_argon_density_m3=inputs.neutral_argon_density_m3,
            line_of_sight_m=inputs.line_of_sight_m,
            beta_1s4=inputs.beta_1s4,
            beta_1s2=inputs.beta_1s2,
            onset_policy=inputs.onset_policy,
        )
    )
    intrinsic, detector = calculate_m2_population_spectrum(
        inputs.atomic,
        pop_by_state,
        inputs.instrument,
        line_of_sight_m=inputs.line_of_sight_m,
        gaussian_sigma_m=inputs.intrinsic_gaussian_sigma_pm * 1e-12,
        lorentz_hwhm_m=inputs.intrinsic_lorentz_hwhm_pm * 1e-12,
        source_grid_points=inputs.source_grid_points,
        # The published Maxwellian preview and its artifacts use the uniform grid.
        resolve_line_cores=False,
    )
    return M2ForwardResult(
        network, selected, solution, intrinsic, detector, col_conservation_error, population
    )


def calculate_m2_source(inputs: M2SourceInput) -> M2SourceResult:
    """Compute Maxwellian 15-state CR populations and intrinsic spectrum without instrument."""
    gaussian_sigma_m = inputs.intrinsic_gaussian_sigma_pm * 1e-12
    lorentz_hwhm_m = inputs.intrinsic_lorentz_hwhm_pm * 1e-12
    lower_m, upper_m = _validate_m2_species_and_domain(
        inputs.atomic,
        source_bounds_m=inputs.source_bounds_m,
        sampling_fwhm_m=inputs.sampling_fwhm_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        line_of_sight_m=inputs.line_of_sight_m,
        source_grid_points=inputs.source_grid_points,
        beta_1s4=inputs.beta_1s4,
        beta_1s2=inputs.beta_1s2,
    )
    network, selected, solution, pop_by_state, col_conservation_error, population = (
        _solve_maxwellian_cr(
            atomic=inputs.atomic,
            resonance=inputs.resonance,
            resonance_1s4_id=inputs.resonance_1s4_id,
            resonance_1s2_id=inputs.resonance_1s2_id,
            ground_mapped=inputs.ground_mapped,
            stepwise_mapped=inputs.stepwise_mapped,
            mixing_mapped=inputs.mixing_mapped,
            electron_temperature_eV=inputs.electron_temperature_eV,
            electron_density_m3=inputs.electron_density_m3,
            neutral_argon_density_m3=inputs.neutral_argon_density_m3,
            line_of_sight_m=inputs.line_of_sight_m,
            beta_1s4=inputs.beta_1s4,
            beta_1s2=inputs.beta_1s2,
            onset_policy=inputs.onset_policy,
        )
    )
    wavelength_m = _build_m2_adaptive_source_grid(
        inputs.atomic,
        wavelength_medium=inputs.wavelength_medium,
        lower_m=lower_m,
        upper_m=upper_m,
        sampling_fwhm_m=inputs.sampling_fwhm_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        source_grid_points=inputs.source_grid_points,
    )
    intrinsic = atomic_cr_spectrum(
        inputs.atomic,
        inputs.atomic.transitions,
        wavelength_m,
        population_by_level_m3=pop_by_state,
        line_of_sight_m=inputs.line_of_sight_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        photon_energy_convention=inputs.photon_energy_convention,
        wavelength_medium=inputs.wavelength_medium,
    )
    return M2SourceResult(
        network=network,
        selection=selected,
        solution=solution,
        population=population,
        intrinsic=intrinsic,
        max_column_conservation_error=col_conservation_error,
        source_wavelength_m=wavelength_m,
    )


def calculate_m2_eedf_source(inputs: M2EEDFSourceInput) -> M2EEDFSourceResult:
    """Compute non-Maxwellian EEDF 15-state CR populations and intrinsic spectrum."""
    if inputs.excited_onset_policy != "zero_onset":
        raise ValueError("EEDF CR source currently supports only excited_onset_policy='zero_onset'")
    gaussian_sigma_m = inputs.intrinsic_gaussian_sigma_pm * 1e-12
    lorentz_hwhm_m = inputs.intrinsic_lorentz_hwhm_pm * 1e-12
    lower_m, upper_m = _validate_m2_species_and_domain(
        inputs.atomic,
        source_bounds_m=inputs.source_bounds_m,
        sampling_fwhm_m=inputs.sampling_fwhm_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        line_of_sight_m=inputs.line_of_sight_m,
        source_grid_points=inputs.source_grid_points,
        beta_1s4=inputs.beta_1s4,
        beta_1s2=inputs.beta_1s2,
    )
    step_zero = tuple(
        ch
        for ch in (_zero_onset_excited_channel(c) for c in inputs.stepwise_mapped)
        if isinstance(ch, MappedStepwiseCrossSection)
    )
    mix_zero = tuple(
        ch
        for ch in (_zero_onset_excited_channel(c) for c in inputs.mixing_mapped)
        if isinstance(ch, Mapped4sMixing)
    )
    pairs = build_eedf_collision_pairs(
        inputs.distribution,
        inputs.atomic,
        inputs.ground_mapped,
        step_zero,
        mix_zero,
        energy_gap_convention=inputs.energy_gap_convention,
        max_uncovered_probability=inputs.max_uncovered_probability,
        source_sha256_by_family=inputs.source_sha256_by_family,
    )
    network = assemble_eedf_cr_network(
        inputs.atomic,
        inputs.resonance,
        pairs,
        electron_density_m3=inputs.electron_density_m3,
        escape_factors={
            inputs.resonance_1s4_id: inputs.beta_1s4,
            inputs.resonance_1s2_id: inputs.beta_1s2,
        },
        energy_gap_convention=inputs.energy_gap_convention,
    )
    eedf_solution = solve_eedf_cr_network(
        network,
        neutral_argon_density_m3=inputs.neutral_argon_density_m3,
    )
    pop_by_state = {
        state_id: float(density)
        for state_id, density in zip(
            network.system.state_ids, eedf_solution.population.population_m3, strict=True
        )
    }
    population = PopulationState(
        species="Ar I",
        role="kinetics",
        scope="reduced_network",
        quantity="number_density_m3",
        level_ids=network.system.state_ids,
        values=tuple(map(float, eedf_solution.population.population_m3)),
        model=f"eedf_cr_15_state:{inputs.energy_gap_convention}",
        state_space_id=inputs.atomic.snapshot_id,
        total_number_density_m3=inputs.neutral_argon_density_m3,
        line_of_sight_m=inputs.line_of_sight_m,
    )
    wavelength_m = _build_m2_adaptive_source_grid(
        inputs.atomic,
        wavelength_medium=inputs.wavelength_medium,
        lower_m=lower_m,
        upper_m=upper_m,
        sampling_fwhm_m=inputs.sampling_fwhm_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        source_grid_points=inputs.source_grid_points,
    )
    intrinsic = atomic_cr_spectrum(
        inputs.atomic,
        inputs.atomic.transitions,
        wavelength_m,
        population_by_level_m3=pop_by_state,
        line_of_sight_m=inputs.line_of_sight_m,
        gaussian_sigma_m=gaussian_sigma_m,
        lorentz_hwhm_m=lorentz_hwhm_m,
        photon_energy_convention=inputs.photon_energy_convention,
        wavelength_medium=inputs.wavelength_medium,
    )
    return M2EEDFSourceResult(
        solution=eedf_solution,
        population=population,
        intrinsic=intrinsic,
        distribution=inputs.distribution,
        energy_gap_convention=inputs.energy_gap_convention,
        excited_onset_policy=inputs.excited_onset_policy,
        source_wavelength_m=wavelength_m,
    )
