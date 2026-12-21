"""Original synthetic species catalogs for V0.16 Al/Cu architecture benchmarks.

These are deliberately synthetic fixtures (not NIST/real atomic data and not
licensed measurements).  They exercise the same species-agnostic contracts and
operator as any future admitted catalog; all numeric values are chosen for
numerical verification only and are labeled synthetic in provenance.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from arspectwin.schemas import LicenseStatus, WavelengthMedium
from arspectwin.simulate.species_contract import (
    BoltzmannSpeciesPopulationComponent,
    CollisionPairDataSpec,
    ContinuumSpeciesDataSpec,
    ElementCountSpec,
    LineStarkDataSpec,
    ParticleStateSpec,
    RadiativeTransitionSpec,
    ScientificSourceSpec,
    SpeciesAtomicDataSpec,
    SpeciesCatalogSpec,
    SpeciesDefinition,
    SpeciesIndependentPopulationSpec,
    SpeciesPhysicsDataSpec,
    SpeciesPopulationComponent,
)

SyntheticSpeciesBenchmarkId = Literal[
    "al_i_ii_synthetic",
    "cu_i_ii_synthetic",
    "ar_al_synthetic",
    "ar_cu_synthetic",
    "al_i_ii_cu_i_ii_synthetic",
]
HC_EV_M = 1.239841984e-6


def _wavelength(delta_e: float) -> float:
    return HC_EV_M / delta_e


def _source() -> ScientificSourceSpec:
    return ScientificSourceSpec(
        source_id="synthetic-v016-benchmark",
        source_version="1",
        access_date=date(2026, 12, 21),
        source_hash="sha256:" + "b" * 64,
        license_status=LicenseStatus.REVIEWED,
        scientific_review_status="synthetic_fixture",
        citation="Original synthetic V0.16 benchmark fixture; not real Al/Cu/Ar atomic data",
        units="SI/eV normalized synthetic fixture units",
        applicability="synthetic architecture and numerical benchmark only",
        uncertainty_declaration="synthetic fixture: no experimental uncertainty claimed",
    )


def _metal_records(
    metal: str,
    source_id: str,
) -> tuple[list[SpeciesDefinition], list[ParticleStateSpec], list[RadiativeTransitionSpec]]:
    if metal == "Al":
        species = [
            SpeciesDefinition(
                species_id="Al I",
                elements=(ElementCountSpec(element="Al", atomic_number=13, count=1),),
                charge=0,
                kind="atom",
                mass_amu=27.0,
            ),
            SpeciesDefinition(
                species_id="Al II",
                elements=(ElementCountSpec(element="Al", atomic_number=13, count=1),),
                charge=1,
                kind="ion",
                mass_amu=27.0,
            ),
        ]
        states = [
            ParticleStateSpec(
                state_id="al1_g",
                species_id="Al I",
                energy_eV=0.0,
                degeneracy=2,
                configuration="3s2 3p",
                source_id=source_id,
            ),
            ParticleStateSpec(
                state_id="al1_u1",
                species_id="Al I",
                energy_eV=2.48,
                degeneracy=4,
                configuration="3s2 3p 4s",
                source_id=source_id,
            ),
            ParticleStateSpec(
                state_id="al1_u2",
                species_id="Al I",
                energy_eV=2.07,
                degeneracy=6,
                configuration="3s2 3p 3d",
                source_id=source_id,
            ),
            ParticleStateSpec(
                state_id="al2_g",
                species_id="Al II",
                energy_eV=0.0,
                degeneracy=1,
                configuration="3s2 3p6",
                source_id=source_id,
            ),
            ParticleStateSpec(
                state_id="al2_u1",
                species_id="Al II",
                energy_eV=2.55,
                degeneracy=3,
                configuration="3s2 3p5 4s",
                source_id=source_id,
            ),
        ]
        transitions = [
            RadiativeTransitionSpec(
                transition_id="al1_500",
                species_id="Al I",
                upper_state_id="al1_u1",
                lower_state_id="al1_g",
                wavelength_m=_wavelength(2.48),
                wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=2.0e8,
                source_id=source_id,
            ),
            RadiativeTransitionSpec(
                transition_id="al1_599",
                species_id="Al I",
                upper_state_id="al1_u2",
                lower_state_id="al1_g",
                wavelength_m=_wavelength(2.07),
                wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=1.0e8,
                source_id=source_id,
            ),
            RadiativeTransitionSpec(
                transition_id="al2_486",
                species_id="Al II",
                upper_state_id="al2_u1",
                lower_state_id="al2_g",
                wavelength_m=_wavelength(2.55),
                wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=1.5e8,
                source_id=source_id,
            ),
        ]
        return species, states, transitions
    if metal == "Cu":
        species = [
            SpeciesDefinition(
                species_id="Cu I",
                elements=(ElementCountSpec(element="Cu", atomic_number=29, count=1),),
                charge=0,
                kind="atom",
                mass_amu=63.5,
            ),
            SpeciesDefinition(
                species_id="Cu II",
                elements=(ElementCountSpec(element="Cu", atomic_number=29, count=1),),
                charge=1,
                kind="ion",
                mass_amu=63.5,
            ),
        ]
        states = [
            ParticleStateSpec(
                state_id="cu1_g",
                species_id="Cu I",
                energy_eV=0.0,
                degeneracy=2,
                configuration="3d10 4s",
                source_id=source_id,
            ),
            ParticleStateSpec(
                state_id="cu1_u1",
                species_id="Cu I",
                energy_eV=2.10,
                degeneracy=4,
                configuration="3d10 4p",
                source_id=source_id,
            ),
            ParticleStateSpec(
                state_id="cu2_g",
                species_id="Cu II",
                energy_eV=0.0,
                degeneracy=1,
                configuration="3d10",
                source_id=source_id,
            ),
            ParticleStateSpec(
                state_id="cu2_u1",
                species_id="Cu II",
                energy_eV=2.384,
                degeneracy=3,
                configuration="3d9 4p",
                source_id=source_id,
            ),
        ]
        transitions = [
            RadiativeTransitionSpec(
                transition_id="cu1_590",
                species_id="Cu I",
                upper_state_id="cu1_u1",
                lower_state_id="cu1_g",
                wavelength_m=_wavelength(2.10),
                wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=2.5e8,
                source_id=source_id,
            ),
            RadiativeTransitionSpec(
                transition_id="cu2_520",
                species_id="Cu II",
                upper_state_id="cu2_u1",
                lower_state_id="cu2_g",
                wavelength_m=_wavelength(2.384),
                wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=1.2e8,
                source_id=source_id,
            ),
        ]
        return species, states, transitions
    raise ValueError(f"unsupported synthetic benchmark metal: {metal!r}")


def build_synthetic_species_catalog(
    benchmark_id: SyntheticSpeciesBenchmarkId,
) -> SpeciesCatalogSpec:
    """Build an original synthetic catalog for Al, Cu or the combined benchmark."""
    metals: tuple[str, ...]
    if benchmark_id in ("al_i_ii_synthetic", "ar_al_synthetic"):
        metals = ("Al",)
    elif benchmark_id in ("cu_i_ii_synthetic", "ar_cu_synthetic"):
        metals = ("Cu",)
    elif benchmark_id == "al_i_ii_cu_i_ii_synthetic":
        metals = ("Al", "Cu")
    else:  # pragma: no cover - Literal closed
        raise ValueError(benchmark_id)
    include_ar_emission = benchmark_id in (
        "ar_al_synthetic",
        "ar_cu_synthetic",
        "al_i_ii_cu_i_ii_synthetic",
    )
    source = _source()
    source_id = source.source_id
    species: list[SpeciesDefinition] = []
    states: list[ParticleStateSpec] = []
    transitions: list[RadiativeTransitionSpec] = []
    for metal in metals:
        sp, st, tr = _metal_records(metal, source_id)
        species.extend(sp)
        states.extend(st)
        transitions.extend(tr)
    species.append(
        SpeciesDefinition(
            species_id="Ar I",
            elements=(ElementCountSpec(element="Ar", atomic_number=18, count=1),),
            charge=0,
            kind="atom",
            mass_amu=40.0,
        )
    )
    states.extend(
        (
            ParticleStateSpec(
                state_id="ar1_g",
                species_id="Ar I",
                energy_eV=0.0,
                degeneracy=1,
                configuration="3s2 3p6",
                source_id=source_id,
            ),
            ParticleStateSpec(
                state_id="ar1_u1",
                species_id="Ar I",
                energy_eV=2.254,
                degeneracy=3,
                configuration="3s2 3p5 4s",
                source_id=source_id,
            ),
        )
    )
    if include_ar_emission:
        transitions.append(
            RadiativeTransitionSpec(
                transition_id="ar1_550",
                species_id="Ar I",
                upper_state_id="ar1_u1",
                lower_state_id="ar1_g",
                wavelength_m=_wavelength(2.254),
                wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=1.0e8,
                source_id=source_id,
            )
        )
    atomic_data: list[SpeciesAtomicDataSpec] = []
    for metal in metals:
        mass = 27.0 if metal == "Al" else 63.5
        for charge, ionization, core in (("I", 6.0, 2.0), ("II", 18.0, 3.0)):
            atomic_data.append(
                SpeciesAtomicDataSpec(
                    species_id=f"{metal} {charge}",
                    mass_amu=mass,
                    ionization_energy_eV=ionization,
                    core_charge=core,
                    static_polarizability_m3=1.0e-30,
                    source_id=source_id,
                    units="u; eV; 1; m^3",
                    applicability="synthetic fixture only",
                    uncertainty_declaration="synthetic fixture, no experimental uncertainty",
                )
            )
    atomic_data.append(
        SpeciesAtomicDataSpec(
            species_id="Ar I",
            mass_amu=40.0,
            ionization_energy_eV=15.76,
            core_charge=1.0,
            static_polarizability_m3=1.0e-30,
            source_id=source_id,
            units="u; eV; 1; m^3",
            applicability="synthetic perturber fixture only",
            uncertainty_declaration="synthetic fixture, no experimental uncertainty",
        )
    )
    stark = tuple(
        LineStarkDataSpec(
            stark_id=f"stark_{tr.transition_id}",
            transition_id=tr.transition_id,
            species_id=tr.species_id,
            reference_hwhm_m=1.0e-11,
            reference_nstar=2.0,
            reference_electron_density_m3=1.0e22,
            reference_electron_temperature_eV=1.0,
            temperature_exponent=0.2,
            source_id=source_id,
            units="m; 1; m^-3; eV",
            applicability="synthetic fixture only",
            uncertainty_declaration="synthetic fixture, no experimental uncertainty",
        )
        for tr in transitions
    )
    emitter_species = [f"{metal} {charge}" for metal in metals for charge in ("I", "II")]
    if include_ar_emission:
        emitter_species.append("Ar I")
    pairs = tuple(
        CollisionPairDataSpec(
            pair_id=f"pair_{emitter}_ar",
            emitter_species_id=emitter,
            perturber_species_id="Ar I",
            perturber_static_polarizability_m3=1.0e-30,
            source_id=source_id,
            units="m^3",
            applicability="synthetic fixture only",
            uncertainty_declaration="synthetic fixture, no experimental uncertainty",
        )
        for emitter in emitter_species
    )
    continuum = tuple(
        ContinuumSpeciesDataSpec(
            continuum_id=f"continuum_{metal}_II",
            species_id=f"{metal} II",
            effective_ion_charge=1.0,
            gaunt_ff=1.1,
            biberman_xi_fb=1.4,
            source_id=source_id,
            units="1",
            applicability="synthetic fixture only",
            uncertainty_declaration="synthetic fixture, no experimental uncertainty",
        )
        for metal in metals
    )
    return SpeciesCatalogSpec(
        catalog_id=f"synthetic-v016-{benchmark_id}",
        sources=(source,),
        species=tuple(species),
        states=tuple(states),
        transitions=tuple(transitions),
        physics_data=SpeciesPhysicsDataSpec(
            atomic_data=tuple(atomic_data),
            line_stark_data=stark,
            collision_pairs=pairs,
            continuum_data=continuum,
        ),
        explicit_limitations=(
            "synthetic_benchmark_not_real_atomic_data",
            "synthetic_reference_for_architecture_and_numerics_only",
        ),
    )


def default_synthetic_population(catalog: SpeciesCatalogSpec) -> SpeciesIndependentPopulationSpec:
    """Default given-population components for a synthetic benchmark catalog."""
    components: list[SpeciesPopulationComponent] = []
    for species in catalog.species:
        species_id = species.species_id
        if species_id.startswith("Al"):
            components.append(
                BoltzmannSpeciesPopulationComponent(
                    species_id=species_id,
                    excitation_temperature_eV=0.8 if species_id.endswith("I") else 1.0,
                    total_upper_column_density_m2=1.0e15 if species_id.endswith("I") else 5.0e13,
                )
            )
        elif species_id.startswith("Cu"):
            components.append(
                BoltzmannSpeciesPopulationComponent(
                    species_id=species_id,
                    excitation_temperature_eV=0.9 if species_id.endswith("I") else 1.0,
                    total_upper_column_density_m2=1.0e15 if species_id.endswith("I") else 5.0e13,
                )
            )
        elif species_id == "Ar I" and any(
            item.species_id == "Ar I" for item in catalog.transitions
        ):
            components.append(
                BoltzmannSpeciesPopulationComponent(
                    species_id="Ar I",
                    excitation_temperature_eV=0.7,
                    total_upper_column_density_m2=1.0e15,
                )
            )
    return SpeciesIndependentPopulationSpec(components=tuple(components))


__all__ = [
    "SyntheticSpeciesBenchmarkId",
    "build_synthetic_species_catalog",
    "default_synthetic_population",
]
