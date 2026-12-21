"""Species-independent given-population forward operator (V0.15 / V0.16).

Composes the existing optically thin line-radiance, intrinsic Voigt/Gaussian
profile, uniform-slab transfer, electron-ion continuum and SpectrumV2 primitives
for an arbitrary species catalog.  It introduces no new line-shape, continuum or
kinetics equations.  Species-specific broadening constants are read only from
typed ``physics_data`` records; missing data fails closed instead of reusing
argon constants.  Given populations are NOT self-consistent plasma kinetics and
never claim E4-E6.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from scipy.constants import atomic_mass

from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.broadband_forward import build_broadband_source_grid
from arspectwin.simulate.m2_forward import _build_m2_adaptive_source_grid
from arspectwin.simulate.scientific_spec import (
    NumericalSynthesisOptions,
    ScientificModelSpec,
)
from arspectwin.simulate.species_contract import (
    BoltzmannPartitionPopulationComponent,
    BoltzmannSpeciesPopulationComponent,
    PrescribedStatePopulationComponent,
    SpeciesCatalogSpec,
    SpeciesIndependentPopulationSpec,
    SpeciesPopulationComponent,
)
from arspectwin.spectra.atomic import (
    _line_radiance_for_convention,
    atomic_m1_spectrum,
)
from arspectwin.spectra.broadening import (
    StarkLineParameters,
    compute_species_physical_broadening,
)
from arspectwin.spectra.continuum import electron_ion_continuum_spectrum
from arspectwin.spectra.contract_v2 import (
    SpectralGridDeclaration,
    SpectrumV2,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.lines import (
    intrinsic_spectrum,
    line_centers_for_medium,
)
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from arspectwin.spectra.self_absorption import (
    boltzmann_level_densities,
    compute_uniform_slab_self_absorption,
)

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class SpeciesForwardResult:
    spectrum: SpectrumV2
    intrinsic_spectrum: SpectrumV2
    emergent_spectrum: SpectrumV2
    species_spectra: dict[str, SpectrumV2]
    line_counts: dict[str, int]
    source_sha256_by_role: dict[str, str]
    charge_residual_m3: float | None
    evidence_level: Literal["E2", "E3"]
    synthetic_test_only: bool
    explicit_limitations: tuple[str, ...]


@dataclass
class _RawSpectralSource:
    wavelength_m: FloatArray
    spectral_density_W_m2_sr_m: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


@dataclass(frozen=True)
class _LineWidths:
    sigma_m: FloatArray
    gamma_m: FloatArray


@dataclass(frozen=True)
class _SpeciesPlan:
    species_id: str
    transitions: tuple[Transition, ...]
    component: SpeciesPopulationComponent
    widths: _LineWidths
    centers_m: FloatArray


def _atomic_snapshot(catalog: SpeciesCatalogSpec) -> AtomicSnapshot:
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id=catalog.catalog_id,
        sources=tuple(
            SourceRecord(
                source_id=item.source_id,
                source_version=item.source_version,
                access_date=item.access_date,
                source_hash=item.source_hash,
                license_status=item.license_status,
            )
            for item in catalog.sources
        ),
        levels=tuple(
            AtomicLevel(
                level_id=state.state_id,
                species=state.species_id,
                display_name=state.state_id,
                energy_eV=float(state.energy_eV),
                degeneracy=int(state.degeneracy),
                source_id=state.source_id,
                configuration=state.configuration,
                term=state.term,
                j_value=state.j_value,
            )
            for state in catalog.states
        ),
        transitions=tuple(
            Transition(
                transition_id=item.transition_id,
                upper_level_id=item.upper_state_id,
                lower_level_id=item.lower_state_id,
                wavelength_nm=float(item.wavelength_m) * 1.0e9,
                wavelength_medium=item.wavelength_medium,
                einstein_a_s=float(item.einstein_a_s),
                einstein_a_relative_uncertainty=item.einstein_a_relative_uncertainty,
                source_id=item.source_id,
            )
            for item in catalog.transitions
        ),
    )


def _transitions_for_species(
    snapshot: AtomicSnapshot,
    catalog: SpeciesCatalogSpec,
    species_id: str,
) -> tuple[Transition, ...]:
    selected_ids = {
        item.transition_id for item in catalog.transitions if item.species_id == species_id
    }
    return tuple(
        transition
        for transition in snapshot.transitions
        if transition.transition_id in selected_ids
    )


def _select_transitions(
    transitions: tuple[Transition, ...],
    selected_upper_state_ids: tuple[str, ...],
) -> tuple[Transition, ...]:
    if not selected_upper_state_ids:
        return transitions
    allowed = set(selected_upper_state_ids)
    selected = tuple(item for item in transitions if item.upper_level_id in allowed)
    if not selected:
        raise ValueError("selected_upper_state_ids select no radiative transitions")
    return selected


def _spectrum_v2(
    wavelength_m: FloatArray,
    density: FloatArray,
    *,
    medium: WavelengthMedium,
    convention: PhotonEnergyConvention,
) -> SpectrumV2:
    return spectrum_v2(
        _RawSpectralSource(
            wavelength_m=wavelength_m,
            spectral_density_W_m2_sr_m=density,
            wavelength_medium=medium,
            photon_energy_convention=convention,
        ),
        grid=SpectralGridDeclaration(
            wavelength_medium=medium,
            photon_energy_convention=convention,
            spectral_density_unit=SpectralDensityUnit.PER_METRE,
        ),
    )


def _require_admitted_sources(catalog: SpeciesCatalogSpec) -> bool:
    not_admitted = [
        source.source_id for source in catalog.sources if not source.admitted_for_scientific_use
    ]
    if not_admitted:
        raise ValueError(
            "species catalog requires approved data admission; sources not admitted "
            f"(license/review/state mapping required): {not_admitted}"
        )
    return all(source.synthetic_fixture for source in catalog.sources)


def _line_widths(
    spec: ScientificModelSpec,
    catalog: SpeciesCatalogSpec,
    species_id: str,
    transitions: tuple[Transition, ...],
    levels_by_id: dict[str, AtomicLevel],
    *,
    medium: WavelengthMedium,
) -> _LineWidths:
    rad = spec.radiation_structure
    pop = spec.population_model
    assert isinstance(pop, SpeciesIndependentPopulationSpec)
    count = len(transitions)
    if rad.broadening_mode == "manual":
        sigma = float(rad.gaussian_sigma_m or 0.0)
        gamma = float(rad.lorentz_hwhm_m)
        if sigma == 0.0 and gamma == 0.0:
            raise ValueError("manual broadening requires positive Gaussian or Lorentz width")
        return _LineWidths(
            sigma_m=np.full(count, sigma, dtype=np.float64),
            gamma_m=np.full(count, gamma, dtype=np.float64),
        )
    if rad.broadening_mode != "physical_plasma":
        raise ValueError(f"unsupported species broadening mode: {rad.broadening_mode!r}")
    physics = catalog.physics_data
    if physics is None:
        raise ValueError("physical_plasma broadening requires catalog physics_data")
    atomic = physics.atomic_data_for(species_id)
    if atomic is None:
        raise ValueError(f"physical_plasma broadening lacks atomic data for species {species_id!r}")
    if rad.gas_temperature_K is None:
        raise ValueError("physical_plasma broadening requires gas_temperature_K")
    include_stark = bool(rad.include_stark_broadening)
    if include_stark:
        if rad.electron_density_m3 is None or rad.electron_temperature_eV is None:
            raise ValueError(
                "physical_plasma Stark broadening requires electron_density_m3 and "
                "electron_temperature_eV"
            )
        electron_density_m3 = float(rad.electron_density_m3)
        electron_temperature_eV = float(rad.electron_temperature_eV)
    else:
        electron_density_m3 = float(rad.electron_density_m3 or 0.0)
        electron_temperature_eV = float(rad.electron_temperature_eV or 1.0)
    perturber_density = 0.0
    perturber_mass_kg: float | None = None
    perturber_polarizability: float | None = None
    if rad.include_vdw_broadening:
        pair = physics.collision_pair_for(species_id)
        if pair is None:
            raise ValueError(
                f"van der Waals broadening lacks collision pair data for {species_id!r}"
            )
        if pop.inventory is None:
            raise ValueError(
                "van der Waals broadening requires an inventory with neutral perturber density"
            )
        inventory_species = {entry.species_id for entry in pop.inventory.species_densities}
        if pair.perturber_species_id not in inventory_species:
            raise ValueError(
                f"van der Waals broadening requires inventory density for perturber "
                f"{pair.perturber_species_id!r}"
            )
        perturber_density = pop.inventory.density_of(pair.perturber_species_id)
        perturber_atomic = physics.atomic_data_for(pair.perturber_species_id)
        perturber_mass_amu = (
            perturber_atomic.mass_amu
            if perturber_atomic is not None
            else catalog.species_by_id()[pair.perturber_species_id].mass_amu
        )
        if perturber_mass_amu is None:
            raise ValueError(
                f"van der Waals broadening lacks mass for perturber {pair.perturber_species_id!r}"
            )
        perturber_mass_kg = float(perturber_mass_amu) * float(atomic_mass)
        perturber_polarizability = float(pair.perturber_static_polarizability_m3)
    stark_parameters: list[StarkLineParameters | None] | None = None
    if include_stark:
        stark_parameters = []
        for transition in transitions:
            record = physics.stark_data_for(transition.transition_id)
            if record is None:
                stark_parameters.append(None)
            else:
                stark_parameters.append(
                    StarkLineParameters(
                        reference_hwhm_m=float(record.reference_hwhm_m),
                        reference_nstar=float(record.reference_nstar),
                        reference_electron_density_m3=float(record.reference_electron_density_m3),
                        reference_electron_temperature_eV=float(
                            record.reference_electron_temperature_eV
                        ),
                        temperature_exponent=float(record.temperature_exponent),
                    )
                )
    breakdown = compute_species_physical_broadening(
        transitions,
        levels_by_id,
        wavelength_medium=medium,
        species=species_id,
        gas_temperature_K=float(rad.gas_temperature_K),
        emitter_mass_kg=float(atomic.mass_amu) * float(atomic_mass),
        ionization_energy_eV=float(atomic.ionization_energy_eV),
        core_charge=float(atomic.core_charge),
        electron_density_m3=electron_density_m3,
        electron_temperature_eV=electron_temperature_eV,
        perturber_density_m3=perturber_density,
        perturber_mass_kg=perturber_mass_kg,
        perturber_static_polarizability_m3=perturber_polarizability,
        include_natural=rad.include_natural_broadening,
        include_van_der_waals=rad.include_vdw_broadening,
        include_stark=include_stark,
        extra_lorentz_hwhm_m=float(rad.lorentz_hwhm_m),
        stark_parameters=stark_parameters,
    )
    return _LineWidths(
        sigma_m=np.asarray(breakdown.gaussian_sigma_m, dtype=np.float64),
        gamma_m=np.asarray(breakdown.total_lorentz_hwhm_m, dtype=np.float64),
    )


def _partition_state_densities(
    catalog: SpeciesCatalogSpec,
    component: BoltzmannPartitionPopulationComponent,
) -> dict[str, float]:
    states = [state for state in catalog.states if state.species_id == component.species_id]
    by_id = {state.state_id: state for state in states}
    normalization_ids = set(component.normalization_state_ids)
    if any(state_id not in by_id for state_id in normalization_ids):
        raise ValueError("normalization_state_ids reference states outside the component species")
    normalization_levels = [by_id[state_id] for state_id in component.normalization_state_ids]
    partition = math.fsum(
        float(state.degeneracy)
        * math.exp(-float(state.energy_eV) / float(component.excitation_temperature_eV))
        for state in normalization_levels
    )
    if not math.isfinite(partition) or partition <= 0.0:
        raise ValueError("partition function over normalization_state_ids must be positive")
    populated = boltzmann_level_densities(
        [
            AtomicLevel(
                level_id=state.state_id,
                species=state.species_id,
                display_name=state.state_id,
                energy_eV=float(state.energy_eV),
                degeneracy=int(state.degeneracy),
                source_id=state.source_id,
                configuration=state.configuration,
                term=state.term,
                j_value=state.j_value,
            )
            for state in normalization_levels
        ],
        species_density_m3=float(component.species_number_density_m3),
        excitation_temperature_eV=float(component.excitation_temperature_eV),
        partition_function=partition,
    )
    # States outside the declared normalization scope are explicitly unpopulated.
    return {state.state_id: float(populated.get(state.state_id, 0.0)) for state in states}


def _species_source_grid(
    snapshot: AtomicSnapshot,
    spec: ScientificModelSpec,
    *,
    medium: WavelengthMedium,
    source_grid_points: int,
    line_centers_m: FloatArray,
    line_sigma_m: FloatArray,
    line_gamma_m: FloatArray,
) -> FloatArray:
    rep = spec.spectral_representation
    lower_m = float(rep.source_min_nm) * 1.0e-9
    upper_m = float(rep.source_max_nm) * 1.0e-9
    sampling_m = float(rep.source_sampling_fwhm_nm) * 1.0e-9
    if spec.radiation_structure.broadening_mode == "manual":
        return _build_m2_adaptive_source_grid(
            snapshot,
            wavelength_medium=medium,
            lower_m=lower_m,
            upper_m=upper_m,
            sampling_fwhm_m=sampling_m,
            gaussian_sigma_m=float(line_sigma_m[0]) if line_sigma_m.size else 0.0,
            lorentz_hwhm_m=float(line_gamma_m[0]) if line_gamma_m.size else 0.0,
            source_grid_points=source_grid_points,
        )
    base = np.linspace(lower_m, upper_m, source_grid_points, dtype=np.float64)
    adaptive = build_broadband_source_grid(
        lower_m,
        upper_m,
        line_centers_m,
        line_sigma_m,
        line_gamma_m,
        min_ilsf_fwhm_m=sampling_m,
        gaussian_core_samples=33,
        minimum_spacing_m=0.0,
        background_ilsf_divisions=6,
    )
    grid = np.asarray(np.unique(np.concatenate((base, adaptive))), dtype=np.float64)
    grid.setflags(write=False)
    return grid


def synthesize_species_independent_spectrum(
    spec: ScientificModelSpec,
    numerical_options: NumericalSynthesisOptions | None = None,
) -> SpeciesForwardResult:
    """Synthesize a species-independent given-population spectrum.

    Every radiative species contributes an independent line spectrum on the same
    declared output grid; non-radiative species may participate in inventory and
    kinetics without emission.  Optional uniform-slab self-absorption and
    electron-ion continuum use the same species catalog and typed physics data.
    No cross-species kinetics is implied.
    """
    pop = spec.population_model
    catalog = spec.species_catalog
    if not isinstance(pop, SpeciesIndependentPopulationSpec):
        raise ValueError("species forward requires species_independent_population")
    if catalog is None:
        raise ValueError("species_independent_population requires species_catalog")
    synthetic_only = _require_admitted_sources(catalog)
    if spec.temporal_regime != "steady_state":
        raise ValueError("species_independent_population supports steady_state only")
    if spec.transfer_model.mode not in ("optically_thin", "uniform_slab"):
        raise ValueError("species_independent_population supports optically_thin or uniform_slab")
    if spec.transfer_model.mode == "uniform_slab":
        if spec.transfer_model.line_of_sight_m is None:
            raise ValueError("uniform_slab transfer requires transfer_model.line_of_sight_m")
        if spec.transfer_model.self_absorption_mode != "boltzmann_lower_levels":
            raise ValueError(
                "species general uniform_slab requires "
                "self_absorption_mode='boltzmann_lower_levels'"
            )
    if spec.radiation_structure.broadening_mode not in ("manual", "physical_plasma"):
        raise ValueError(
            "species_independent_population requires manual or physical_plasma broadening"
        )
    rep = spec.spectral_representation
    medium = WavelengthMedium(rep.wavelength_medium)
    convention = PhotonEnergyConvention(spec.radiation_structure.photon_energy_convention)
    snapshot = _atomic_snapshot(catalog)
    levels_by_id = {level.level_id: level for level in snapshot.levels}
    line_of_sight = (
        float(spec.transfer_model.line_of_sight_m)
        if spec.transfer_model.line_of_sight_m is not None
        else None
    )

    species_plans: list[_SpeciesPlan] = []
    all_centers: list[FloatArray] = []
    all_sigmas: list[FloatArray] = []
    all_gammas: list[FloatArray] = []
    for species_def in catalog.species:
        species_id = species_def.species_id
        transitions = _transitions_for_species(snapshot, catalog, species_id)
        if not transitions:
            continue
        component = pop.component_or_none(species_id)
        if component is None:
            raise ValueError(f"radiative species {species_id!r} requires a population component")
        if isinstance(
            component,
            (BoltzmannSpeciesPopulationComponent, BoltzmannPartitionPopulationComponent),
        ):
            transitions = _select_transitions(transitions, component.selected_upper_state_ids)
        elif not isinstance(component, PrescribedStatePopulationComponent):
            raise TypeError("unsupported species population component")
        widths = _line_widths(
            spec,
            catalog,
            species_id,
            transitions,
            levels_by_id,
            medium=medium,
        )
        centers, _ = line_centers_for_medium(transitions, medium)
        species_plans.append(
            _SpeciesPlan(
                species_id=species_id,
                transitions=transitions,
                component=component,
                widths=widths,
                centers_m=centers,
            )
        )
        all_centers.append(centers)
        all_sigmas.append(widths.sigma_m)
        all_gammas.append(widths.gamma_m)

    if not species_plans:
        raise ValueError("species catalog contains no radiative transitions")
    centers_all = np.concatenate(all_centers)
    sigmas_all = np.concatenate(all_sigmas)
    gammas_all = np.concatenate(all_gammas)
    grid = _species_source_grid(
        snapshot,
        spec,
        medium=medium,
        source_grid_points=int(
            (numerical_options.source_grid_points if numerical_options is not None else None)
            or 2001
        ),
        line_centers_m=centers_all,
        line_sigma_m=sigmas_all,
        line_gamma_m=gammas_all,
    )
    wavelength_m = np.asarray(grid, dtype=np.float64)
    total_thin_density = np.zeros_like(wavelength_m)
    species_spectra: dict[str, SpectrumV2] = {}
    line_counts: dict[str, int] = {}
    absorption_transitions: list[Transition] = []
    absorption_sigmas: list[FloatArray] = []
    absorption_gammas: list[FloatArray] = []
    state_densities: dict[str, float] = {}

    for plan in species_plans:
        species_id = plan.species_id
        transitions = plan.transitions
        component = plan.component
        widths = plan.widths
        centers = plan.centers_m
        if isinstance(component, BoltzmannSpeciesPopulationComponent):
            spectrum = atomic_m1_spectrum(
                snapshot,
                transitions,
                wavelength_m,
                total_upper_column_density_m2=float(component.total_upper_column_density_m2),
                excitation_temperature_eV=float(component.excitation_temperature_eV),
                gaussian_sigma_m=widths.sigma_m,
                lorentz_hwhm_m=widths.gamma_m,
                photon_energy_convention=convention,
                wavelength_medium=medium,
            )
            species_density = np.asarray(spectrum.spectral_density_W_m2_sr_m, dtype=np.float64)
        elif isinstance(component, PrescribedStatePopulationComponent):
            state_columns = {
                item.state_id: float(item.column_density_m2) for item in component.populations
            }
            state_map = catalog.state_by_id()
            for state_id in state_columns:
                state = state_map.get(state_id)
                if state is None or state.species_id != species_id:
                    raise ValueError(
                        f"prescribed state {state_id!r} does not belong to {species_id!r}"
                    )
            if spec.transfer_model.mode == "uniform_slab":
                assert line_of_sight is not None
                state_densities.update(
                    {state_id: column / line_of_sight for state_id, column in state_columns.items()}
                )
            upper_columns = np.array(
                [state_columns.get(item.upper_level_id, 0.0) for item in transitions],
                dtype=np.float64,
            )
            radiance = _line_radiance_for_convention(
                snapshot,
                transitions,
                upper_columns,
                convention,
            )
            species_density = intrinsic_spectrum(
                wavelength_m,
                centers,
                np.asarray(radiance, dtype=np.float64),
                widths.sigma_m,
                widths.gamma_m,
            )
        elif isinstance(component, BoltzmannPartitionPopulationComponent):
            densities = _partition_state_densities(catalog, component)
            if spec.transfer_model.mode == "uniform_slab":
                assert line_of_sight is not None
                if abs(float(component.line_of_sight_m) - line_of_sight) > 1.0e-12 * max(
                    1.0,
                    float(component.line_of_sight_m),
                    line_of_sight,
                ):
                    raise ValueError(
                        "boltzmann_partition line_of_sight_m must equal "
                        "transfer_model.line_of_sight_m for uniform_slab"
                    )
                state_densities.update(densities)
                upper_columns = np.array(
                    [
                        densities.get(item.upper_level_id, 0.0) * line_of_sight
                        for item in transitions
                    ],
                    dtype=np.float64,
                )
            else:
                upper_columns = np.array(
                    [
                        densities.get(item.upper_level_id, 0.0) * float(component.line_of_sight_m)
                        for item in transitions
                    ],
                    dtype=np.float64,
                )
            radiance = _line_radiance_for_convention(
                snapshot,
                transitions,
                upper_columns,
                convention,
            )
            species_density = intrinsic_spectrum(
                wavelength_m,
                centers,
                np.asarray(radiance, dtype=np.float64),
                widths.sigma_m,
                widths.gamma_m,
            )
        else:  # pragma: no cover - discriminated union closed
            raise TypeError("unsupported species population component")
        species_spectra[species_id] = _spectrum_v2(
            wavelength_m,
            np.asarray(species_density, dtype=np.float64),
            medium=medium,
            convention=convention,
        )
        total_thin_density += np.asarray(species_density, dtype=np.float64)
        line_counts[species_id] = len(transitions)
        absorption_transitions.extend(transitions)
        absorption_sigmas.append(widths.sigma_m)
        absorption_gammas.append(widths.gamma_m)

    if spec.radiation_structure.include_continuum:
        if catalog.physics_data is None:
            raise ValueError("continuum requires catalog physics_data")
        if pop.inventory is None:
            raise ValueError("continuum requires particle inventory")
        if line_of_sight is None:
            raise ValueError("continuum requires explicit transfer_model.line_of_sight_m")
        electron_density = spec.radiation_structure.electron_density_m3
        electron_temperature = spec.radiation_structure.electron_temperature_eV
        assert electron_density is not None and electron_temperature is not None
        continuum_used = False
        species_map = catalog.species_by_id()
        for entry in pop.inventory.species_densities:
            species = species_map.get(entry.species_id)
            if species is None:
                raise ValueError(f"inventory references unknown species {entry.species_id!r}")
            if species.charge <= 0 or float(entry.number_density_m3) <= 0.0:
                continue
            record = catalog.physics_data.continuum_data_for(species.species_id)
            if record is None:
                raise ValueError(
                    f"continuum lacks explicit data for ionic species {species.species_id!r}"
                )
            continuum = electron_ion_continuum_spectrum(
                wavelength_m,
                wavelength_medium=medium,
                electron_density_m3=float(electron_density),
                ion_density_m3=float(entry.number_density_m3),
                electron_temperature_eV=float(electron_temperature),
                line_of_sight_m=line_of_sight,
                effective_ion_charge=float(record.effective_ion_charge),
                gaunt_ff=float(record.gaunt_ff),
                biberman_xi_fb=float(record.biberman_xi_fb),
                include_free_free=spec.radiation_structure.include_free_free,
                include_free_bound=spec.radiation_structure.include_free_bound,
            )
            total_thin_density += continuum.total_W_m2_sr_m
            continuum_used = True
        if not continuum_used:
            raise ValueError("continuum enabled but no positive ionic inventory density found")

    emergent_density = total_thin_density
    absorption_limitation: tuple[str, ...] = ()
    if spec.transfer_model.mode == "uniform_slab":
        if line_of_sight is None:
            raise ValueError("uniform_slab requires line_of_sight_m")
        if not absorption_transitions:
            raise ValueError("uniform_slab requires at least one radiative transition")
        for transition in absorption_transitions:
            if transition.lower_level_id not in state_densities:
                raise ValueError(
                    "uniform_slab self-absorption requires an explicit lower-state density "
                    f"for state {transition.lower_level_id!r} "
                    f"(transition {transition.transition_id!r})"
                )
        sa_result = compute_uniform_slab_self_absorption(
            wavelength_m,
            total_thin_density,
            absorption_transitions,
            levels_by_id,
            lower_level_densities_m3=state_densities,
            upper_level_densities_m3=state_densities,
            gaussian_sigma_m=np.concatenate(absorption_sigmas),
            lorentz_hwhm_m=np.concatenate(absorption_gammas),
            line_of_sight_m=line_of_sight,
            wavelength_medium=medium,
        )
        emergent_density = sa_result.transfer.emergent_spectral_radiance
        absorption_limitation = ("uniform_slab_line_absorption_only",)

    intrinsic = _spectrum_v2(
        wavelength_m,
        total_thin_density,
        medium=medium,
        convention=convention,
    )
    emergent = _spectrum_v2(
        wavelength_m,
        np.asarray(emergent_density, dtype=np.float64),
        medium=medium,
        convention=convention,
    )
    charge_residual: float | None = None
    if pop.inventory is not None:
        charge_residual = pop.inventory.net_charge_density_m3(catalog.species_by_id())
    source_hashes = {"species_catalog": catalog.catalog_sha256()}
    for source in catalog.sources:
        source_hashes[f"species_source:{source.source_id}"] = source.source_hash
    limitations = tuple(
        dict.fromkeys(
            (
                "given_population_not_self_consistent_kinetics",
                "optically_thin_no_self_absorption"
                if spec.transfer_model.mode == "optically_thin"
                else "uniform_slab_uniform_nonscattering_no_line_overlap_coupling",
                *absorption_limitation,
                *(
                    ("species_spectra_report_intrinsic_line_spectra_only",)
                    if spec.transfer_model.mode == "uniform_slab"
                    else ()
                ),
                *(
                    ("continuum_added_to_total_spectrum_not_species_spectra",)
                    if spec.radiation_structure.include_continuum
                    else ()
                ),
                "space_resolved_medium_not_applied",
                *catalog.explicit_limitations,
                "admitted_real_source_not_experimental_validation"
                if not synthetic_only
                else "synthetic_fixture_only_E3",
                "no_E4_E6_experimental_validation",
            )
        )
    )
    return SpeciesForwardResult(
        spectrum=emergent,
        intrinsic_spectrum=intrinsic,
        emergent_spectrum=emergent,
        species_spectra=species_spectra,
        line_counts=line_counts,
        source_sha256_by_role=source_hashes,
        charge_residual_m3=charge_residual,
        evidence_level="E3" if synthetic_only else "E2",
        synthetic_test_only=synthetic_only,
        explicit_limitations=limitations,
    )


__all__ = ["SpeciesForwardResult", "synthesize_species_independent_spectrum"]
