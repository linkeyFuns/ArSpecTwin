"""Species-independent given-population forward operator (V0.15).

Composes the existing optically thin line-radiance, intrinsic Voigt/Gaussian
profile, SpectralGridDeclaration and SpectrumV2 primitives for an arbitrary
species catalog.  It introduces no new line-shape or kinetics equations:
Boltzmann components reuse ``atomic_m1_spectrum``/``atomic_m1_line_radiance``;
prescribed components reuse the existing line-radiance convention helper.
Given populations are NOT self-consistent plasma kinetics and never claim E4-E6.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.m2_forward import _build_m2_adaptive_source_grid
from arspectwin.simulate.scientific_spec import (
    NumericalSynthesisOptions,
    ScientificModelSpec,
)
from arspectwin.simulate.species_contract import (
    BoltzmannSpeciesPopulationComponent,
    PrescribedStatePopulationComponent,
    SpeciesCatalogSpec,
    SpeciesIndependentPopulationSpec,
)
from arspectwin.spectra.atomic import (
    _line_radiance_for_convention,
    atomic_m1_spectrum,
)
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

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class SpeciesForwardResult:
    spectrum: SpectrumV2
    species_spectra: dict[str, SpectrumV2]
    line_counts: dict[str, int]
    source_sha256_by_role: dict[str, str]
    charge_residual_m3: float | None
    evidence_level: Literal["E3"]
    synthetic_test_only: Literal[True]
    explicit_limitations: tuple[str, ...]


@dataclass
class _RawSpectralSource:
    wavelength_m: FloatArray
    spectral_density_W_m2_sr_m: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


def _atomic_snapshot(catalog: SpeciesCatalogSpec) -> AtomicSnapshot:
    source_ids = {item.source_id for item in catalog.sources}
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
            if item.source_id in source_ids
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
    snapshot: AtomicSnapshot, catalog: SpeciesCatalogSpec, species_id: str,
) -> tuple[Transition, ...]:
    selected_ids = {
        item.transition_id for item in catalog.transitions
        if item.species_id == species_id
    }
    return tuple(
        transition for transition in snapshot.transitions
        if transition.transition_id in selected_ids
    )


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


def synthesize_species_independent_spectrum(
    spec: ScientificModelSpec,
    numerical_options: NumericalSynthesisOptions | None = None,
) -> SpeciesForwardResult:
    """Synthesize a species-independent optically thin given-population spectrum.

    Every species component contributes an independent line spectrum on the same
    declared output grid; no cross-species kinetics or self-absorption is implied.
    """
    pop = spec.population_model
    catalog = spec.species_catalog
    if not isinstance(pop, SpeciesIndependentPopulationSpec):
        raise ValueError("species forward requires species_independent_population")
    if catalog is None:
        raise ValueError("species_independent_population requires species_catalog")
    if any(not source.synthetic_fixture for source in catalog.sources):
        raise ValueError(
            "species catalog with non-synthetic sources requires approved data admission; "
            "the generic forward operator currently accepts synthetic fixtures only"
        )
    if spec.temporal_regime != "steady_state":
        raise ValueError("species_independent_population supports steady_state only")
    if spec.transfer_model.mode != "optically_thin":
        raise ValueError("species_independent_population supports optically_thin only")
    if spec.radiation_structure.broadening_mode != "manual":
        raise ValueError("species_independent_population requires manual broadening")
    sigma_m = float(spec.radiation_structure.gaussian_sigma_m or 0.0)
    gamma_m = float(spec.radiation_structure.lorentz_hwhm_m)
    if sigma_m < 0.0 or (sigma_m == 0.0 and gamma_m == 0.0):
        raise ValueError("manual species broadening requires positive Gaussian or Lorentz width")
    rep = spec.spectral_representation
    medium = WavelengthMedium(rep.wavelength_medium)
    convention = PhotonEnergyConvention(spec.radiation_structure.photon_energy_convention)
    snapshot = _atomic_snapshot(catalog)
    grid = _build_m2_adaptive_source_grid(
        snapshot,
        wavelength_medium=medium,
        lower_m=float(rep.source_min_nm) * 1.0e-9,
        upper_m=float(rep.source_max_nm) * 1.0e-9,
        sampling_fwhm_m=float(rep.source_sampling_fwhm_nm) * 1.0e-9,
        gaussian_sigma_m=sigma_m,
        lorentz_hwhm_m=gamma_m,
        source_grid_points=int(
            (numerical_options.source_grid_points if numerical_options is not None else None)
            or 2001
        ),
    )
    wavelength_m = np.asarray(grid, dtype=np.float64)
    total_density = np.zeros_like(wavelength_m)
    species_spectra: dict[str, SpectrumV2] = {}
    line_counts: dict[str, int] = {}
    for species_def in catalog.species:
        species_id = species_def.species_id
        component = pop.component_for(species_id)
        transitions = _transitions_for_species(snapshot, catalog, species_id)
        if not transitions:
            raise ValueError(f"species {species_id!r} has no radiative transitions")
        if isinstance(component, BoltzmannSpeciesPopulationComponent):
            if component.selected_upper_state_ids:
                allowed = set(component.selected_upper_state_ids)
                transitions = tuple(
                    item for item in transitions if item.upper_level_id in allowed
                )
                if not transitions:
                    raise ValueError(
                        f"species {species_id!r} selected_upper_state_ids select no transitions"
                    )
            spectrum = atomic_m1_spectrum(
                snapshot,
                transitions,
                wavelength_m,
                total_upper_column_density_m2=float(component.total_upper_column_density_m2),
                excitation_temperature_eV=float(component.excitation_temperature_eV),
                gaussian_sigma_m=sigma_m,
                lorentz_hwhm_m=gamma_m,
                photon_energy_convention=convention,
                wavelength_medium=medium,
            )
            species_density = np.asarray(
                spectrum.spectral_density_W_m2_sr_m, dtype=np.float64
            )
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
            upper_columns = np.array(
                [state_columns.get(item.upper_level_id, 0.0) for item in transitions],
                dtype=np.float64,
            )
            radiance = _line_radiance_for_convention(
                snapshot, transitions, upper_columns, convention,
            )
            centers, _ = line_centers_for_medium(transitions, medium)
            species_density = intrinsic_spectrum(
                wavelength_m,
                centers,
                np.asarray(radiance, dtype=np.float64),
                np.full(centers.shape, sigma_m, dtype=np.float64),
                np.full(centers.shape, gamma_m, dtype=np.float64),
            )
        else:  # pragma: no cover - discriminated union closed
            raise TypeError("unsupported species population component")
        species_spectra[species_id] = _spectrum_v2(
            wavelength_m,
            np.asarray(species_density, dtype=np.float64),
            medium=medium,
            convention=convention,
        )
        total_density += np.asarray(species_density, dtype=np.float64)
        line_counts[species_id] = len(transitions)
    combined = _spectrum_v2(wavelength_m, total_density, medium=medium, convention=convention)
    charge_residual: float | None = None
    if pop.inventory is not None:
        charge_residual = pop.inventory.net_charge_density_m3(catalog.species_by_id())
    source_hashes = {"species_catalog": catalog.catalog_sha256()}
    for source in catalog.sources:
        source_hashes[f"species_source:{source.source_id}"] = source.source_hash
    limitations = tuple(dict.fromkeys((
        "given_population_not_self_consistent_kinetics",
        "optically_thin_no_self_absorption",
        "space_resolved_medium_not_applied",
        *catalog.explicit_limitations,
        "no_E4_E6_experimental_validation",
    )))
    return SpeciesForwardResult(
        spectrum=combined,
        species_spectra=species_spectra,
        line_counts=line_counts,
        source_sha256_by_role=source_hashes,
        charge_residual_m3=charge_residual,
        evidence_level="E3",
        synthetic_test_only=True,
        explicit_limitations=limitations,
    )


__all__ = ["SpeciesForwardResult", "synthesize_species_independent_spectrum"]
