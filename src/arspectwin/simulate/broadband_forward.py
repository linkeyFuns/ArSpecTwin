"""Scientific forward calculation for the Ar I / Ar II workbench model."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, Field, model_validator
from scipy.constants import k as boltzmann_k
from scipy.integrate import quad
from scipy.special import ndtr
from scipy.special import voigt_profile as scipy_voigt_profile

from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    GeneralSpectrometerObservation,
    simulate_general_spectrometer,
)
from arspectwin.instrument.ilsf_accuracy import support_for_pseudo_voigt_mass_limit
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, Transition, WavelengthMedium
from arspectwin.simulate.population import PopulationState
from arspectwin.simulate.scientific_spec import (
    ion_density_ratio_from_ionization_fraction,
    vacuum_broadband_option_rejections,
)
from arspectwin.spectra.atomic import atomic_m1_spectrum
from arspectwin.spectra.broadening import compute_physical_broadening, thermal_doppler_sigma_m
from arspectwin.spectra.continuum import electron_ion_continuum_spectrum
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from arspectwin.spectra.self_absorption import (
    apply_ar_i_4s_density_override,
    boltzmann_level_densities,
    compute_uniform_slab_self_absorption,
)

FloatArray = NDArray[np.float64]

PopulationMode = Literal["boltzmann_neutral_gas", "boltzmann_upper_column"]
BroadeningMode = Literal["doppler_gas_temperature", "physical_plasma", "manual"]
SelfAbsorptionMode = Literal["none", "boltzmann_lower_levels", "explicit_4s_metastable_override"]
PhotonEnergyMode = Literal["hc_over_tabulated_wavelength", "level_energy_difference"]

# NIST ASD ground-state doublet of Ar II (3p^5 2P*_{3/2} and 2P*_{1/2}).
AR_II_GROUND_LEVELS: tuple[tuple[int, float], ...] = (
    (4, 0.0),
    (2, 0.177493),
)


class BroadbandForwardParameters(BaseModel):
    """Validated scientific assumptions for a broadband argon forward calculation."""

    population_mode: PopulationMode = "boltzmann_neutral_gas"
    excitation_temperature_eV: float = Field(default=0.70, gt=0.1, le=10.0)
    neutral_argon_density_m3: float = Field(default=1.0e20, gt=0.0, le=1.0e26)
    line_of_sight_m: float = Field(default=0.05, gt=0.0, le=100.0)
    total_upper_column_density_m2: float = Field(default=1.0e12, gt=0.0, le=1.0e26)
    broadening_mode: BroadeningMode = "doppler_gas_temperature"
    gas_temperature_K: float = Field(default=400.0, ge=100.0, le=20000.0)
    electron_density_m3: float = Field(default=5.0e16, ge=0.0, le=1.0e24)
    electron_temperature_eV: float = Field(default=2.5, gt=0.1, le=25.0)
    include_natural_broadening: bool = True
    include_vdw_broadening: bool = True
    include_stark_broadening: bool = True
    intrinsic_gaussian_sigma_pm: float = Field(default=20.0, ge=0.0, le=500.0)
    intrinsic_lorentz_hwhm_pm: float = Field(default=0.0, ge=0.0, le=500.0)
    self_absorption_mode: SelfAbsorptionMode = "none"
    metastable_4s_density_m3: float = Field(default=5.0e16, ge=0.0, le=1.0e22)
    include_ar_ii: bool = False
    ar_ii_ion_fraction: float = Field(default=0.01, ge=0.0, le=10.0)
    ar_ii_to_ar_i_density_ratio: float | None = Field(default=None, ge=0.0, le=10.0)
    single_ionization_fraction: float | None = Field(default=None, ge=0.0, lt=1.0)
    ar_ii_to_ar_i_upper_column_ratio: float | None = Field(default=None, ge=0.0, le=10.0)
    ar_ii_excitation_temperature_eV: float = Field(default=1.8, gt=0.2, le=15.0)
    include_continuum: bool = False
    include_free_free: bool = True
    include_free_bound: bool = True
    continuum_gaunt_ff: float = Field(default=1.2, ge=0.0, le=10.0)
    continuum_biberman_xi_fb: float = Field(default=1.5, ge=0.0, le=10.0)
    wavelength_min_nm: float = Field(default=200.0, ge=190.0, lt=1100.0)
    wavelength_max_nm: float = Field(default=1100.0, gt=200.0, le=1150.0)
    require_observed_wavelength: bool = False
    photon_energy_convention: PhotonEnergyMode = "hc_over_tabulated_wavelength"
    include_detector_noise: bool = False
    random_seed: int = Field(default=20261206, ge=0, le=2**31 - 1)

    @model_validator(mode="after")
    def _validate_parameters(self) -> Self:
        if self.wavelength_max_nm <= self.wavelength_min_nm:
            raise ValueError("wavelength_max_nm must exceed wavelength_min_nm")
        if (
            self.broadening_mode == "manual"
            and self.intrinsic_gaussian_sigma_pm == 0.0
            and self.intrinsic_lorentz_hwhm_pm == 0.0
        ):
            raise ValueError(
                "manual broadening requires intrinsic_gaussian_sigma_pm > 0 or "
                "intrinsic_lorentz_hwhm_pm > 0"
            )
        if (
            self.self_absorption_mode == "boltzmann_lower_levels"
            and self.population_mode != "boltzmann_neutral_gas"
        ):
            raise ValueError(
                "boltzmann_lower_levels self-absorption requires population_mode="
                "'boltzmann_neutral_gas' so neutral density and line_of_sight_m are defined"
            )
        explicit_abundance = [
            name
            for name, value in (
                ("ar_ii_to_ar_i_density_ratio", self.ar_ii_to_ar_i_density_ratio),
                ("single_ionization_fraction", self.single_ionization_fraction),
                ("ar_ii_to_ar_i_upper_column_ratio", self.ar_ii_to_ar_i_upper_column_ratio),
            )
            if value is not None
        ]
        if len(explicit_abundance) > 1:
            raise ValueError(
                "at most one explicit Ar II abundance field may be set: "
                f"got {explicit_abundance}"
            )
        if self.population_mode == "boltzmann_neutral_gas":
            if self.ar_ii_to_ar_i_upper_column_ratio is not None:
                raise ValueError(
                    "ar_ii_to_ar_i_upper_column_ratio is only valid for "
                    "population_mode='boltzmann_upper_column'"
                )
        else:
            if (
                self.ar_ii_to_ar_i_density_ratio is not None
                or self.single_ionization_fraction is not None
            ):
                raise ValueError(
                    "ar_ii_to_ar_i_density_ratio and single_ionization_fraction are only valid "
                    "for population_mode='boltzmann_neutral_gas'"
                )
        return self

    def resolved_ar_ii_density_ratio(self) -> float:
        """Resolve r = n_Ar+ / n_Ar for boltzmann_neutral_gas (D-R1-02)."""
        if self.ar_ii_to_ar_i_density_ratio is not None:
            return float(self.ar_ii_to_ar_i_density_ratio)
        if self.single_ionization_fraction is not None:
            return ion_density_ratio_from_ionization_fraction(
                float(self.single_ionization_fraction)
            )
        return float(self.ar_ii_ion_fraction)

    def resolved_ar_ii_upper_column_ratio(self) -> float:
        """Resolve N_u,II / N_u,I for boltzmann_upper_column (D-R1-02)."""
        if self.ar_ii_to_ar_i_upper_column_ratio is not None:
            return float(self.ar_ii_to_ar_i_upper_column_ratio)
        return float(self.ar_ii_ion_fraction)


@dataclass(frozen=True)
class BroadbandForwardInput:
    parameters: BroadbandForwardParameters
    neutral_snapshot: AtomicSnapshot
    instrument: GeneralSpectrometerModel
    ion_snapshot: AtomicSnapshot | None = None


@dataclass(frozen=True, kw_only=True)
class VacuumPlasmaSourceInput:
    """Vacuum source selection via parameters, with an explicit integration domain in metres.

    The sampling scale is the narrowest response width to resolve. It is independent of
    spectrometer pixel edges or scan settings.
    """

    parameters: BroadbandForwardParameters
    neutral_snapshot: AtomicSnapshot
    source_bounds_m: tuple[float, float]
    sampling_fwhm_m: float
    ion_snapshot: AtomicSnapshot | None = None


@dataclass(frozen=True)
class _BroadbandDomain:
    medium: WavelengthMedium
    source_bounds_m: tuple[float, float]
    line_selection_nm: tuple[float, float]
    sampling_fwhm_m: float


@dataclass(frozen=True)
class BroadbandLines:
    transitions: tuple[Transition, ...]
    species: tuple[str, ...]
    levels_by_id: dict[str, AtomicLevel]
    neutral_count: int
    ion_count: int
    radiance_W_m2_sr: FloatArray
    gaussian_sigma_m: FloatArray
    lorentz_hwhm_m: FloatArray
    center_optical_depth: FloatArray
    center_transmission: FloatArray
    maximum_center_optical_depth: float
    optically_thick_count: int
    inverted_count: int


@dataclass(frozen=True)
class BroadbandRadiance:
    thin_density_W_m2_sr_m: FloatArray
    emergent_density_W_m2_sr_m: FloatArray
    thin_total_W_m2_sr: float
    emergent_total_W_m2_sr: float
    line_total_W_m2_sr: float
    neutral_line_total_W_m2_sr: float
    ion_line_total_W_m2_sr: float
    continuum_total_W_m2_sr: float
    free_free_W_m2_sr: float
    free_bound_W_m2_sr: float
    line_quadrature_relative_error: float
    transmission_ratio: float
    finite_window_line_radiance_W_m2_sr: float | None = None


ContinuumIonDensityBasis = Literal["explicit_argon_ion", "electron_density_proxy"]


@dataclass(frozen=True)
class BroadbandAssumptions:
    effective_neutral_upper_column_m2: float
    neutral_density_m3: float | None
    line_of_sight_m: float | None
    neutral_partition_function: float | None
    gas_temperature_K: float | None
    pressure_Pa: float | None
    maximum_natural_hwhm_pm: float
    maximum_vdw_hwhm_pm: float
    maximum_stark_hwhm_pm: float
    stark_model: str | None
    input_electron_density_m3: float | None = None
    line_ion_density_m3: float | None = None
    continuum_ion_density_m3: float | None = None
    continuum_ion_density_basis: ContinuumIonDensityBasis | None = None


@dataclass(frozen=True)
class BroadbandForwardResult:
    source_wavelength_m: FloatArray
    detector_min_nm: float
    detector_max_nm: float
    lines: BroadbandLines
    radiance: BroadbandRadiance
    assumptions: BroadbandAssumptions
    detector: GeneralSpectrometerObservation
    populations: tuple[PopulationState, ...]


@dataclass(frozen=True)
class BroadbandSourceResult:
    """Pre-instrument wavelength grid, radiation, selected lines and model state."""

    source_wavelength_m: FloatArray
    lines: BroadbandLines
    radiance: BroadbandRadiance
    assumptions: BroadbandAssumptions
    populations: tuple[PopulationState, ...]


def doppler_gaussian_sigma_m(wavelength_m: FloatArray, gas_temperature_K: float) -> FloatArray:
    """Thermal Doppler Gaussian standard deviation in metres for Ar I / Ar II."""

    return thermal_doppler_sigma_m(wavelength_m, gas_temperature_K)


def truncated_boltzmann_upper_column_density(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    *,
    excitation_temperature_eV: float,
    neutral_argon_density_m3: float,
    line_of_sight_m: float,
    species: str = "Ar I",
) -> tuple[float, float]:
    """Derive total upper-level column density from species density via truncated Z(T_exc).

    For Ar I, includes ground state 3p6 1S0 (g=1, E=0). For Ar II, includes ground doublet
    3p5 2P*3/2 (g=4, E=0) and 2P*1/2 (g=2, E=0.177493 eV) when not already in snapshot.
    """

    if not math.isfinite(excitation_temperature_eV) or excitation_temperature_eV <= 0.0:
        raise ValueError("excitation_temperature_eV must be positive and finite")
    if not math.isfinite(neutral_argon_density_m3) or neutral_argon_density_m3 <= 0.0:
        raise ValueError("neutral_argon_density_m3 must be positive and finite")
    if not math.isfinite(line_of_sight_m) or line_of_sight_m <= 0.0:
        raise ValueError("line_of_sight_m must be positive and finite")

    levels_by_id = {level.level_id: level for level in snapshot.levels}
    has_ground = any(level.energy_eV == 0.0 for level in snapshot.levels)
    if has_ground:
        z_trunc = 0.0
    elif species.strip().upper() == "AR II":
        z_trunc = sum(
            float(g_val) * math.exp(-e_val / excitation_temperature_eV)
            for g_val, e_val in AR_II_GROUND_LEVELS
        )
    else:
        z_trunc = 1.0

    for level in snapshot.levels:
        z_trunc += float(level.degeneracy) * math.exp(-level.energy_eV / excitation_temperature_eV)

    upper_ids = sorted({transition.upper_level_id for transition in transitions})
    upper_sum = 0.0
    for level_id in upper_ids:
        lvl = levels_by_id[level_id]
        upper_sum += float(lvl.degeneracy) * math.exp(-lvl.energy_eV / excitation_temperature_eV)

    total_upper_col = neutral_argon_density_m3 * line_of_sight_m * (upper_sum / z_trunc)
    if not math.isfinite(total_upper_col) or total_upper_col <= 0.0:
        raise ValueError(
            f"derived upper-level column density for {species} underflowed or is non-positive; "
            "increase excitation_temperature_eV"
        )
    return float(total_upper_col), float(z_trunc)


def build_broadband_source_grid(
    wavelength_min_m: float,
    wavelength_max_m: float,
    centers_m: FloatArray,
    sigmas_m: FloatArray,
    gammas_m: FloatArray,
    *,
    min_ilsf_fwhm_m: float,
    gaussian_core_samples: int = 33,
    minimum_spacing_m: float = 1.0e-16,
    background_ilsf_divisions: int = 6,
) -> FloatArray:
    """Build a strictly increasing adaptive non-uniform grid resolving narrow cores and ILSF."""

    span = wavelength_max_m - wavelength_min_m
    if minimum_spacing_m < 0.0 or background_ilsf_divisions < 1:
        raise ValueError("grid spacing and ILSF sampling controls must be non-negative")
    bg_step = min(min_ilsf_fwhm_m / background_ilsf_divisions, 0.05e-9)
    bg_count = int(min(max(math.ceil(span / bg_step) + 1, 4001), 30001))
    chunks: list[FloatArray] = [np.linspace(wavelength_min_m, wavelength_max_m, bg_count)]

    gauss_offsets = np.linspace(-8.0, 8.0, gaussian_core_samples, dtype=np.float64)
    lorentz_core = np.linspace(-8.0, 8.0, 25, dtype=np.float64)
    lorentz_wing_pos = np.array([10.0, 15.0, 24.0, 40.0, 70.0, 130.0], dtype=np.float64)
    lorentz_offsets = np.concatenate((-lorentz_wing_pos[::-1], lorentz_core, lorentz_wing_pos))

    for center, sigma, gamma in zip(centers_m, sigmas_m, gammas_m, strict=True):
        if sigma > 0.0:
            pts = center + gauss_offsets * sigma
            pts = pts[(pts > wavelength_min_m) & (pts < wavelength_max_m)]
            if pts.size:
                chunks.append(pts)
        if gamma > 0.0 and gamma >= 0.05 * max(sigma, 1.0e-15):
            pts = center + lorentz_offsets * gamma
            pts = pts[(pts > wavelength_min_m) & (pts < wavelength_max_m)]
            if pts.size:
                chunks.append(pts)

    merged = np.unique(np.concatenate(chunks))
    if minimum_spacing_m > 0.0:
        keep = np.concatenate(([True], np.diff(merged) > minimum_spacing_m))
        merged = merged[keep]
    result = np.asarray(merged, dtype=np.float64)
    if result[0] > wavelength_min_m:
        result = np.concatenate(([wavelength_min_m], result))
    else:
        result[0] = wavelength_min_m
    if result[-1] < wavelength_max_m:
        result = np.concatenate((result, [wavelength_max_m]))
    else:
        result[-1] = wavelength_max_m
    return result


def calculate_broadband_forward(inputs: BroadbandForwardInput) -> BroadbandForwardResult:
    """Apply the legacy air broadband assumptions through the array instrument."""
    if inputs.instrument.wavelength_medium is not WavelengthMedium.AIR:
        raise ValueError(
            "broadband Ar I/II (200-1100 nm) requires an air-medium spectrometer configuration"
        )
    return _calculate_broadband_forward(inputs)


def calculate_native_vacuum_broadband_forward(
    inputs: BroadbandForwardInput,
) -> BroadbandForwardResult:
    """Compose existing exploratory plasma operators using native vacuum coordinates.

    Use energy-level differences for line radiance. The existing centre-selection and
    truncated Boltzmann assumptions still apply, including the uniform-slab domain.
    """
    if inputs.instrument.wavelength_medium is not WavelengthMedium.VACUUM:
        raise ValueError("native vacuum plasma forward requires a vacuum instrument")
    _validate_vacuum_plasma(inputs.parameters, inputs.neutral_snapshot, inputs.ion_snapshot)
    return _calculate_broadband_forward(inputs)


def calculate_vacuum_plasma_source(inputs: VacuumPlasmaSourceInput) -> BroadbandSourceResult:
    """Synthesize native vacuum radiance without constructing an array instrument."""
    request = inputs.parameters
    _validate_vacuum_plasma(request, inputs.neutral_snapshot, inputs.ion_snapshot)
    lo, hi = inputs.source_bounds_m
    coordinate_roundoff = 32 * float(np.finfo(np.float64).eps) * 1150e-9
    if not (190e-9 - coordinate_roundoff <= lo < hi <= 1150e-9 + coordinate_roundoff):
        raise ValueError("vacuum source domain must increase within 190–1150 nm")
    if not math.isfinite(inputs.sampling_fwhm_m) or inputs.sampling_fwhm_m <= 0:
        raise ValueError("vacuum source sampling width must be positive and finite")
    domain = _BroadbandDomain(
        WavelengthMedium.VACUUM, (lo, hi),
        (request.wavelength_min_nm, request.wavelength_max_nm), inputs.sampling_fwhm_m,
    )
    return _calculate_broadband_source(
        request, inputs.neutral_snapshot, inputs.ion_snapshot, domain,
    )


def _validate_vacuum_plasma(
    parameters: BroadbandForwardParameters, neutral: AtomicSnapshot, ion: AtomicSnapshot | None,
) -> None:
    snapshots = [(neutral, "Ar I")]
    if parameters.include_ar_ii and ion is not None:
        snapshots.append((ion, "Ar II"))
    level_ids: set[str] = set()
    for snapshot, species in snapshots:
        if any(
            line.wavelength_medium is not WavelengthMedium.VACUUM for line in snapshot.transitions
        ):
            raise ValueError("native vacuum plasma forward requires vacuum atomic snapshots")
        if any(level.species != species for level in snapshot.levels):
            raise ValueError(f"native vacuum plasma forward requires a pure {species} snapshot")
        ids = {level.level_id for level in snapshot.levels}
        if not ids.isdisjoint(level_ids):
            raise ValueError("native vacuum plasma snapshots have overlapping level IDs")
        level_ids.update(ids)
    rejections = vacuum_broadband_option_rejections(
        photon_energy_convention=parameters.photon_energy_convention,
        self_absorption_mode=parameters.self_absorption_mode,
        include_continuum=parameters.include_continuum,
        electron_density_m3=parameters.electron_density_m3,
    )
    if rejections:
        raise ValueError(rejections[0])


def validate_vacuum_forward_workload(
    wavelength_m: FloatArray, profile_count: int, instrument: GeneralSpectrometerModel,
) -> None:
    """Bound profile and instrument pair evaluations before evaluating the spectrum."""
    support = support_for_pseudo_voigt_mass_limit(
        12.0, float(np.max(instrument.ilsf_lorentz_fraction)), 1e-3,
    ) * float(np.max(instrument.ilsf_fwhm_m))
    left = np.searchsorted(wavelength_m, wavelength_m - support, side="left")
    right = np.searchsorted(wavelength_m, wavelength_m + support, side="right")
    work = int(np.sum(right - left, dtype=np.int64)) + wavelength_m.size * profile_count
    # The existing full-vacuum reference needs about 795 million candidate pairs.
    if work > 900_000_000:
        raise ValueError("vacuum forward exceeds the profile and ILSF evaluation budget")


def _line_fraction_in_window(
    lo: float, hi: float, center: float, sigma: float, gamma: float,
    *, stable_tails: bool = False,
) -> float:
    if gamma == 0.0:
        if stable_tails and lo > center:
            return float(ndtr((center - lo) / sigma) - ndtr((center - hi) / sigma))
        return float(ndtr((hi - center) / sigma) - ndtr((lo - center) / sigma))
    if sigma == 0.0:
        if stable_tails:
            return math.atan2(
                gamma * (hi - lo), gamma**2 + (hi - center) * (lo - center),
            ) / math.pi
        return (math.atan((hi - center) / gamma) - math.atan((lo - center) / gamma)) / math.pi
    # Compress the tails so a narrow line stays visible to the reference integrator.
    width = max(sigma, gamma)

    def density(angle: float) -> float:
        offset = math.tan(angle)
        return float(scipy_voigt_profile(offset, sigma / width, gamma / width)) * (1 + offset**2)

    lower = math.atan((lo - center) / width)
    upper = math.atan((hi - center) / width)
    fraction, error = quad(density, lower, upper, epsabs=1e-10, epsrel=1e-9)
    if not math.isfinite(fraction) or error > 1e-8:
        raise ValueError("vacuum finite-window Voigt integral did not converge")
    return float(fraction)


def _calculate_broadband_forward(inputs: BroadbandForwardInput) -> BroadbandForwardResult:
    request = inputs.parameters
    instrument_model = inputs.instrument
    medium = instrument_model.wavelength_medium
    bounds = (float(instrument_model.pixel_edges_m[0]), float(instrument_model.pixel_edges_m[-1]))
    det_min_nm, det_max_nm = bounds[0] * 1.0e9, bounds[1] * 1.0e9
    if medium is WavelengthMedium.VACUUM:
        roundoff_nm = 32 * float(np.finfo(np.float64).eps) * det_max_nm
        if (
            det_min_nm < request.wavelength_min_nm - roundoff_nm
            or det_max_nm > request.wavelength_max_nm + roundoff_nm
        ):
            raise ValueError("vacuum spectrum window must cover the modeled instrument band")
        win_min_nm = det_min_nm - roundoff_nm
        win_max_nm = det_max_nm + roundoff_nm
    else:
        win_min_nm = min(request.wavelength_min_nm, det_min_nm)
        win_max_nm = max(request.wavelength_max_nm, det_max_nm)
    domain = _BroadbandDomain(
        medium, bounds, (win_min_nm, win_max_nm), float(np.min(instrument_model.ilsf_fwhm_m)),
    )
    computed = _calculate_broadband_source(
        request, inputs.neutral_snapshot, inputs.ion_snapshot, domain, instrument_model,
    )
    rng = np.random.default_rng(request.random_seed) if request.include_detector_noise else None
    detector = simulate_general_spectrometer(
        computed.source_wavelength_m, computed.radiance.emergent_density_W_m2_sr_m,
        instrument_model, rng=rng, cosmic_ray_probability=0.0,
        max_ilsf_truncated_mass_fraction=1.0e-3, wavelength_medium=medium,
    )
    return BroadbandForwardResult(
        computed.source_wavelength_m, det_min_nm, det_max_nm, computed.lines, computed.radiance,
        computed.assumptions, detector, computed.populations,
    )


def _calculate_broadband_source(
    request: BroadbandForwardParameters,
    full_snapshot: AtomicSnapshot,
    ion_snapshot: AtomicSnapshot | None,
    domain: _BroadbandDomain,
    instrument_for_budget: GeneralSpectrometerModel | None = None,
) -> BroadbandSourceResult:
    ar_ii_snapshot = ion_snapshot if request.include_ar_ii else None
    if request.include_ar_ii and ar_ii_snapshot is None:
        raise ValueError("Ar II synthesis requires an Ar II atomic snapshot")
    medium = domain.medium
    win_min_nm, win_max_nm = domain.line_selection_nm

    selected_ar_i = tuple(
        tr
        for tr in full_snapshot.transitions
        if win_min_nm <= tr.wavelength_nm <= win_max_nm
        and (not request.require_observed_wavelength or tr.wavelength_kind.value == "observed")
    )
    selected_ar_ii: tuple[Transition, ...] = ()
    if ar_ii_snapshot is not None:
        selected_ar_ii = tuple(
            tr
            for tr in ar_ii_snapshot.transitions
            if win_min_nm <= tr.wavelength_nm <= win_max_nm
            and (not request.require_observed_wavelength or tr.wavelength_kind.value == "observed")
        )
    if not selected_ar_i and not selected_ar_ii:
        raise ValueError(
            f"在波段 [{win_min_nm:.2f}, {win_max_nm:.2f}] nm 内没有符合条件的 NIST 谱线。"
        )

    levels_by_id: dict[str, AtomicLevel] = {lvl.level_id: lvl for lvl in full_snapshot.levels}
    if ar_ii_snapshot is not None:
        for lvl in ar_ii_snapshot.levels:
            levels_by_id[lvl.level_id] = lvl

    # --- Population assumptions for Ar I and optional Ar II ---
    if request.population_mode == "boltzmann_neutral_gas":
        effective_upper_col, z_trunc = (
            truncated_boltzmann_upper_column_density(
                full_snapshot,
                selected_ar_i,
                excitation_temperature_eV=request.excitation_temperature_eV,
                neutral_argon_density_m3=request.neutral_argon_density_m3,
                line_of_sight_m=request.line_of_sight_m,
                species="Ar I",
            )
            if selected_ar_i
            else (0.0, 1.0)
        )
        neutral_density_out: float | None = request.neutral_argon_density_m3
        los_out: float | None = request.line_of_sight_m
        z_trunc_out: float | None = z_trunc
        pressure_pa: float | None = (
            float(request.neutral_argon_density_m3 * float(boltzmann_k) * request.gas_temperature_K)
            if request.broadening_mode != "manual"
            else None
        )
        ar_ii_density_ratio = request.resolved_ar_ii_density_ratio()
        ar_ii_ion_density_m3 = request.neutral_argon_density_m3 * ar_ii_density_ratio
        if ar_ii_snapshot is not None and selected_ar_ii and ar_ii_ion_density_m3 > 0.0:
            ar_ii_upper_col, z_trunc_ar_ii = truncated_boltzmann_upper_column_density(
                ar_ii_snapshot,
                selected_ar_ii,
                excitation_temperature_eV=request.ar_ii_excitation_temperature_eV,
                neutral_argon_density_m3=ar_ii_ion_density_m3,
                line_of_sight_m=request.line_of_sight_m,
                species="Ar II",
            )
        else:
            ar_ii_upper_col, z_trunc_ar_ii = 0.0, 6.0
    else:
        effective_upper_col = request.total_upper_column_density_m2
        neutral_density_out = None
        los_out = None
        z_trunc_out = None
        pressure_pa = None
        ar_ii_ion_density_m3 = request.electron_density_m3
        ar_ii_upper_col = (
            request.total_upper_column_density_m2 * request.resolved_ar_ii_upper_column_ratio()
            if selected_ar_ii
            else 0.0
        )
        z_trunc_ar_ii = 6.0

    # --- Stage A1: Per-line Gaussian and Lorentzian broadening ---
    all_transitions = selected_ar_i + selected_ar_ii
    if medium is WavelengthMedium.VACUUM and len(all_transitions) > 1500:
        raise ValueError("vacuum forward exceeds the 1500 line grid budget")
    all_species = (["Ar I"] * len(selected_ar_i)) + (["Ar II"] * len(selected_ar_ii))
    centers_m = np.array([tr.wavelength_nm * 1.0e-9 for tr in all_transitions], dtype=np.float64)
    nat_max_pm = 0.0
    vdw_max_pm = 0.0
    stark_max_pm = 0.0
    stark_tag: str | None = None

    if request.broadening_mode == "doppler_gas_temperature":
        sigmas_m = doppler_gaussian_sigma_m(centers_m, request.gas_temperature_K)
        gammas_m = np.full(
            centers_m.shape,
            request.intrinsic_lorentz_hwhm_pm * 1.0e-12,
            dtype=np.float64,
        )
        gas_temp_out: float | None = request.gas_temperature_K
    elif request.broadening_mode == "physical_plasma":
        gas_temp_out = request.gas_temperature_K
        sig_chunks: list[FloatArray] = []
        gam_chunks: list[FloatArray] = []
        nat_chunks: list[FloatArray] = []
        vdw_chunks: list[FloatArray] = []
        stark_chunks: list[FloatArray] = []
        for sp_name, sp_trs in (("Ar I", selected_ar_i), ("Ar II", selected_ar_ii)):
            if not sp_trs:
                continue
            bd = compute_physical_broadening(
                sp_trs,
                levels_by_id,
                wavelength_medium=medium,
                species=sp_name,
                gas_temperature_K=request.gas_temperature_K,
                neutral_argon_density_m3=request.neutral_argon_density_m3,
                electron_density_m3=request.electron_density_m3,
                electron_temperature_eV=request.electron_temperature_eV,
                include_natural=request.include_natural_broadening,
                include_van_der_waals=request.include_vdw_broadening,
                include_stark=request.include_stark_broadening,
                extra_lorentz_hwhm_m=request.intrinsic_lorentz_hwhm_pm * 1.0e-12,
            )
            sig_chunks.append(bd.gaussian_sigma_m)
            gam_chunks.append(bd.total_lorentz_hwhm_m)
            nat_chunks.append(bd.natural_hwhm_m)
            vdw_chunks.append(bd.van_der_waals_hwhm_m)
            stark_chunks.append(bd.stark_hwhm_m)
            if request.include_stark_broadening:
                stark_tag = bd.stark_model_tag
        sigmas_m = np.concatenate(sig_chunks)
        gammas_m = np.concatenate(gam_chunks)
        nat_max_pm = float(np.max(np.concatenate(nat_chunks)) * 1.0e12)
        vdw_max_pm = float(np.max(np.concatenate(vdw_chunks)) * 1.0e12)
        stark_max_pm = float(np.max(np.concatenate(stark_chunks)) * 1.0e12)
    else:
        sigmas_m = np.full(
            centers_m.shape,
            request.intrinsic_gaussian_sigma_pm * 1.0e-12,
            dtype=np.float64,
        )
        gammas_m = np.full(
            centers_m.shape,
            request.intrinsic_lorentz_hwhm_pm * 1.0e-12,
            dtype=np.float64,
        )
        gas_temp_out = None

    min_ilsf_fwhm_m = domain.sampling_fwhm_m
    source_grid_m = build_broadband_source_grid(
        *domain.source_bounds_m,
        centers_m,
        sigmas_m,
        gammas_m,
        min_ilsf_fwhm_m=min_ilsf_fwhm_m,
        gaussian_core_samples=129 if medium is WavelengthMedium.VACUUM else 33,
        minimum_spacing_m=0.0 if medium is WavelengthMedium.VACUUM else 1.0e-16,
    )
    if medium is WavelengthMedium.VACUUM and (
        np.max(np.diff(source_grid_m))
        > min_ilsf_fwhm_m / 6 + 32 * np.finfo(np.float64).eps * source_grid_m[-1]
    ):
        raise ValueError("the vacuum instrument band is too wide to resolve its ILSF on one grid")
    if medium is WavelengthMedium.VACUUM:
        profile_passes = 1 + int(request.self_absorption_mode != "none")
        profile_count = profile_passes * len(all_transitions)
        if instrument_for_budget is not None:
            validate_vacuum_forward_workload(source_grid_m, profile_count, instrument_for_budget)
        elif source_grid_m.size * profile_count > 900_000_000:
            raise ValueError("vacuum source exceeds the profile evaluation budget")

    # --- Synthesize thin intrinsic line spectra via core atomic_m1_spectrum ---
    n_ar_i = len(selected_ar_i)
    thin_density = np.zeros_like(source_grid_m, dtype=np.float64)
    ar_i_line_rads = np.zeros(n_ar_i, dtype=np.float64)
    ar_ii_line_rads = np.zeros(len(selected_ar_ii), dtype=np.float64)
    photon_conv = PhotonEnergyConvention(request.photon_energy_convention)
    populations: list[PopulationState] = []

    if selected_ar_i:
        ar_i_spec = atomic_m1_spectrum(
            full_snapshot,
            selected_ar_i,
            source_grid_m,
            total_upper_column_density_m2=effective_upper_col,
            excitation_temperature_eV=request.excitation_temperature_eV,
            gaussian_sigma_m=sigmas_m[:n_ar_i],
            lorentz_hwhm_m=gammas_m[:n_ar_i],
            photon_energy_convention=photon_conv,
            wavelength_medium=medium,
        )
        thin_density += ar_i_spec.spectral_density_W_m2_sr_m
        ar_i_line_rads = ar_i_spec.integrated_line_radiance_W_m2_sr
        populations.append(
            PopulationState(
                species="Ar I",
                role="emission",
                scope="selected_upper_levels",
                quantity="relative_fraction",
                level_ids=ar_i_spec.upper_level_ids,
                values=tuple(map(float, ar_i_spec.upper_relative_population)),
                selected_upper_column_density_m2=effective_upper_col,
                model=request.population_mode,
                state_space_id=full_snapshot.snapshot_id,
                line_of_sight_m=los_out,
            )
        )

    if ar_ii_snapshot is not None and selected_ar_ii and ar_ii_upper_col > 0.0:
        ar_ii_spec = atomic_m1_spectrum(
            ar_ii_snapshot,
            selected_ar_ii,
            source_grid_m,
            total_upper_column_density_m2=ar_ii_upper_col,
            excitation_temperature_eV=request.ar_ii_excitation_temperature_eV,
            gaussian_sigma_m=sigmas_m[n_ar_i:],
            lorentz_hwhm_m=gammas_m[n_ar_i:],
            photon_energy_convention=photon_conv,
            wavelength_medium=medium,
        )
        thin_density += ar_ii_spec.spectral_density_W_m2_sr_m
        ar_ii_line_rads = ar_ii_spec.integrated_line_radiance_W_m2_sr
        populations.append(
            PopulationState(
                species="Ar II",
                role="emission",
                scope="selected_upper_levels",
                quantity="relative_fraction",
                level_ids=ar_ii_spec.upper_level_ids,
                values=tuple(map(float, ar_ii_spec.upper_relative_population)),
                selected_upper_column_density_m2=ar_ii_upper_col,
                model=request.population_mode,
                state_space_id=ar_ii_snapshot.snapshot_id,
                line_of_sight_m=los_out,
            )
        )

    all_line_rads = np.concatenate((ar_i_line_rads, ar_ii_line_rads))
    ar_i_total_rad = float(np.sum(ar_i_line_rads))
    ar_ii_total_rad = float(np.sum(ar_ii_line_rads))
    total_line_radiance = ar_i_total_rad + ar_ii_total_rad

    # Exact quadrature audit on thin line spectrum before continuum / transfer.
    line_grid_integral = float(np.trapezoid(thin_density, source_grid_m))
    quad_rel_err = (
        abs(line_grid_integral - total_line_radiance) / total_line_radiance
        if total_line_radiance > 0.0
        else 0.0
    )
    finite_line_sum = None
    if medium is WavelengthMedium.VACUUM:
        direct_source = instrument_for_budget is None
        lo, hi = map(float, source_grid_m[[0, -1]])
        finite_line_sum = math.fsum(
            float(radiance) * _line_fraction_in_window(
                lo, hi, float(center), float(sigma), float(gamma), stable_tails=direct_source,
            )
            for radiance, center, sigma, gamma in zip(
                all_line_rads, centers_m, sigmas_m, gammas_m, strict=True,
            )
        )
        if direct_source and finite_line_sum == 0.0 and line_grid_integral > 0.0:
            raise ValueError("vacuum finite-window reference cannot resolve positive grid area")
        quad_rel_err = (
            abs(line_grid_integral - finite_line_sum) / finite_line_sum if finite_line_sum else 0.0
        )
        if not math.isfinite(quad_rel_err) or quad_rel_err > 1e-3:
            raise ValueError("vacuum plasma source quadrature did not resolve the in-band radiance")

    # --- Stage A3: Optional electron-ion continuum ---
    cont_ff_rad = 0.0
    cont_fb_rad = 0.0
    cont_total_rad = 0.0
    ion_density_for_cont: float | None = None
    continuum_ion_density_basis: ContinuumIonDensityBasis | None = None
    if request.include_continuum and request.electron_density_m3 > 0.0:
        if request.include_ar_ii and request.population_mode == "boltzmann_neutral_gas":
            ion_density_for_cont = ar_ii_ion_density_m3
            continuum_ion_density_basis = "explicit_argon_ion"
        else:
            ion_density_for_cont = request.electron_density_m3
            continuum_ion_density_basis = "electron_density_proxy"
        cont_spec = electron_ion_continuum_spectrum(
            source_grid_m,
            wavelength_medium=medium,
            electron_density_m3=request.electron_density_m3,
            ion_density_m3=ion_density_for_cont,
            electron_temperature_eV=request.electron_temperature_eV,
            line_of_sight_m=request.line_of_sight_m,
            gaunt_ff=request.continuum_gaunt_ff,
            biberman_xi_fb=request.continuum_biberman_xi_fb,
            include_free_free=request.include_free_free,
            include_free_bound=request.include_free_bound,
        )
        thin_density += cont_spec.total_W_m2_sr_m
        cont_ff_rad = cont_spec.integrated_free_free_W_m2_sr
        cont_fb_rad = cont_spec.integrated_free_bound_W_m2_sr
        cont_total_rad = cont_spec.integrated_total_W_m2_sr

    # --- Stage A2: Optional uniform-slab self-absorption ---
    thin_total_integral = float(np.trapezoid(thin_density, source_grid_m))
    line_tau0 = np.zeros(len(all_transitions), dtype=np.float64)
    line_trans = np.ones(len(all_transitions), dtype=np.float64)
    max_tau0 = 0.0
    thick_count = 0
    inverted_count = 0
    emergent_density = thin_density
    emergent_total_integral = thin_total_integral
    sa_ratio = 1.0

    if request.self_absorption_mode != "none":
        level_densities: dict[str, float] = {}
        if request.population_mode == "boltzmann_neutral_gas":
            level_densities.update(
                boltzmann_level_densities(
                    full_snapshot.levels,
                    species_density_m3=request.neutral_argon_density_m3,
                    excitation_temperature_eV=request.excitation_temperature_eV,
                    partition_function=z_trunc_out or 1.0,
                )
            )
            if ar_ii_snapshot is not None and selected_ar_ii and ar_ii_ion_density_m3 > 0.0:
                level_densities.update(
                    boltzmann_level_densities(
                        ar_ii_snapshot.levels,
                        species_density_m3=ar_ii_ion_density_m3,
                        excitation_temperature_eV=request.ar_ii_excitation_temperature_eV,
                        partition_function=z_trunc_ar_ii,
                    )
                )
        if request.self_absorption_mode == "explicit_4s_metastable_override":
            level_densities = apply_ar_i_4s_density_override(
                level_densities,
                levels_by_id,
                total_4s_density_m3=request.metastable_4s_density_m3,
            )

        neutral_ids = tuple(
            level.level_id for level in full_snapshot.levels if level.level_id in level_densities
        )
        if neutral_ids:
            scope: Literal[
                "explicit_4s_only", "truncated_snapshot_with_4s_override", "truncated_snapshot"
            ] = "truncated_snapshot"
            if request.population_mode == "boltzmann_upper_column":
                scope = "explicit_4s_only"
            elif request.self_absorption_mode == "explicit_4s_metastable_override":
                scope = "truncated_snapshot_with_4s_override"
            populations.append(
                PopulationState(
                    species="Ar I",
                    role="absorption",
                    scope=scope,
                    quantity="number_density_m3",
                    level_ids=neutral_ids,
                    values=tuple(level_densities[level_id] for level_id in neutral_ids),
                    model=request.self_absorption_mode,
                    state_space_id=full_snapshot.snapshot_id,
                    line_of_sight_m=request.line_of_sight_m,
                )
            )
        if ar_ii_snapshot is not None:
            ion_ids = tuple(
                level.level_id
                for level in ar_ii_snapshot.levels
                if level.level_id in level_densities
            )
            if ion_ids:
                populations.append(
                    PopulationState(
                        species="Ar II",
                        role="absorption",
                        scope="truncated_snapshot",
                        quantity="number_density_m3",
                        level_ids=ion_ids,
                        values=tuple(level_densities[level_id] for level_id in ion_ids),
                        model="truncated_boltzmann",
                        state_space_id=ar_ii_snapshot.snapshot_id,
                        line_of_sight_m=request.line_of_sight_m,
                    )
                )

        sa_result = compute_uniform_slab_self_absorption(
            source_grid_m,
            thin_density,
            all_transitions,
            levels_by_id,
            lower_level_densities_m3=level_densities,
            upper_level_densities_m3=level_densities,
            gaussian_sigma_m=sigmas_m,
            lorentz_hwhm_m=gammas_m,
            line_of_sight_m=request.line_of_sight_m,
            wavelength_medium=medium,
        )
        emergent_density = sa_result.transfer.emergent_spectral_radiance
        line_tau0 = sa_result.line_center_optical_depth
        line_trans = sa_result.line_center_transmission
        max_tau0 = sa_result.max_line_center_optical_depth
        thick_count = sa_result.optically_thick_line_count
        inverted_count = sa_result.inverted_line_count
        emergent_total_integral = sa_result.emergent_integrated_radiance_W_m2_sr
        sa_ratio = sa_result.total_transmission_ratio

    return BroadbandSourceResult(
        source_wavelength_m=source_grid_m,
        lines=BroadbandLines(
            transitions=all_transitions,
            species=tuple(all_species),
            levels_by_id=levels_by_id,
            neutral_count=len(selected_ar_i),
            ion_count=len(selected_ar_ii),
            radiance_W_m2_sr=all_line_rads,
            gaussian_sigma_m=sigmas_m,
            lorentz_hwhm_m=gammas_m,
            center_optical_depth=line_tau0,
            center_transmission=line_trans,
            maximum_center_optical_depth=max_tau0,
            optically_thick_count=thick_count,
            inverted_count=inverted_count,
        ),
        radiance=BroadbandRadiance(
            thin_density_W_m2_sr_m=thin_density,
            emergent_density_W_m2_sr_m=emergent_density,
            thin_total_W_m2_sr=thin_total_integral,
            emergent_total_W_m2_sr=emergent_total_integral,
            line_total_W_m2_sr=total_line_radiance,
            neutral_line_total_W_m2_sr=ar_i_total_rad,
            ion_line_total_W_m2_sr=ar_ii_total_rad,
            continuum_total_W_m2_sr=cont_total_rad,
            free_free_W_m2_sr=cont_ff_rad,
            free_bound_W_m2_sr=cont_fb_rad,
            line_quadrature_relative_error=quad_rel_err,
            transmission_ratio=sa_ratio,
            finite_window_line_radiance_W_m2_sr=finite_line_sum,
        ),
        assumptions=BroadbandAssumptions(
            effective_neutral_upper_column_m2=effective_upper_col,
            neutral_density_m3=neutral_density_out,
            line_of_sight_m=los_out,
            neutral_partition_function=z_trunc_out,
            gas_temperature_K=gas_temp_out,
            pressure_Pa=pressure_pa,
            maximum_natural_hwhm_pm=nat_max_pm,
            maximum_vdw_hwhm_pm=vdw_max_pm,
            maximum_stark_hwhm_pm=stark_max_pm,
            stark_model=stark_tag,
            input_electron_density_m3=request.electron_density_m3,
            line_ion_density_m3=(
                ar_ii_ion_density_m3
                if selected_ar_ii and request.population_mode == "boltzmann_neutral_gas"
                else None
            ),
            continuum_ion_density_m3=ion_density_for_cont,
            continuum_ion_density_basis=continuum_ion_density_basis,
        ),
        populations=tuple(populations),
    )
