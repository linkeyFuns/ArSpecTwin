"""V0.15-R / V0.16 species-object, data-admission and Al/Cu synthetic benchmarks."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from arspectwin.instrument.virtual_twin import (
    TrackedParameter,
    VirtualInstrumentConfig,
    builtin_virtual_instrument_presets,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.capability_registry import evaluate_scientific_compatibility
from arspectwin.simulate.parameter_consumption import resolve_operator_key
from arspectwin.simulate.scientific_spec import (
    PersistenceOptions,
    RadiationStructureSpec,
    ScientificModelSpec,
    ScientificSynthesisRequest,
    SpeciesCompositionSpec,
    SpectralRepresentationSpec,
    TransferModelSpec,
)
from arspectwin.simulate.species_contract import (
    BoltzmannPartitionPopulationComponent,
    BoltzmannSpeciesPopulationComponent,
    CollisionPairDataSpec,
    ContinuumSpeciesDataSpec,
    ElementCountSpec,
    LineStarkDataSpec,
    ParticleInventorySpec,
    ParticleStateSpec,
    PrescribedStatePopulationComponent,
    ProcessStepSpec,
    ProcessTermSpec,
    RadiativeTransitionSpec,
    ScientificSourceSpec,
    SpeciesAtomicDataSpec,
    SpeciesCatalogSpec,
    SpeciesDefinition,
    SpeciesDensityEntry,
    SpeciesIndependentPopulationSpec,
    SpeciesPhysicsDataSpec,
    StatePopulationEntry,
)
from arspectwin.simulate.species_forward import synthesize_species_independent_spectrum
from arspectwin.simulate.virtual_observation import observe_steady_spectrum_with_virtual_instrument
from backend.main import app
from backend.virtual_lab import VirtualLabService

HC_EV_M = 1.239841984e-6


def _wavelength(delta_e: float) -> float:
    return HC_EV_M / delta_e


def _source(
    *,
    synthetic: bool = True,
    license_status: str = "reviewed",
    review_status: str | None = None,
    state_mapping: str | None = None,
    review_reference: str | None = None,
    review_record_hash: str | None = None,
    units: str | None = None,
    applicability: str | None = None,
    uncertainty_declaration: str | None = None,
    citation: str = "Local test-only review record (not a real external dataset)",
) -> ScientificSourceSpec:
    if synthetic:
        return ScientificSourceSpec(
            source_id="synthetic-v016",
            source_version="1",
            access_date=date(2026, 12, 21),
            source_hash="sha256:" + "b" * 64,
            license_status="reviewed",
            synthetic_fixture=True,
            citation="Original synthetic fixture; not real Al/Cu/N atomic data",
        )
    return ScientificSourceSpec(
        source_id="external-v016",
        source_version="1",
        access_date=date(2026, 12, 21),
        source_hash="sha256:" + "c" * 64,
        license_status=license_status,
        scientific_review_status=review_status or "pending_review",
        state_mapping_status=state_mapping or "pending",
        review_reference=review_reference,
        review_record_hash=review_record_hash,
        units=units or "eV; m; s^-1 (test declaration)",
        applicability=applicability or "controlled test scope only",
        uncertainty_declaration=uncertainty_declaration
        or ("relative A uncertainty 5% (test declaration)"),
        citation=citation,
    )


def _metals(metals: tuple[str, ...]) -> tuple[str, ...]:
    result: list[str] = []
    for metal in metals:
        result.extend((f"{metal} I", f"{metal} II"))
    return tuple(result)


def _metal_records(
    metal: str,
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
                source_id="synthetic-v016",
            ),
            ParticleStateSpec(
                state_id="al1_u1",
                species_id="Al I",
                energy_eV=2.48,
                degeneracy=4,
                configuration="3s2 4s",
                source_id="synthetic-v016",
            ),
            ParticleStateSpec(
                state_id="al1_u2",
                species_id="Al I",
                energy_eV=2.07,
                degeneracy=6,
                configuration="3s2 3d",
                source_id="synthetic-v016",
            ),
            ParticleStateSpec(
                state_id="al2_g",
                species_id="Al II",
                energy_eV=0.0,
                degeneracy=1,
                configuration="3s2",
                source_id="synthetic-v016",
            ),
            ParticleStateSpec(
                state_id="al2_u1",
                species_id="Al II",
                energy_eV=2.55,
                degeneracy=3,
                configuration="3s 4s",
                source_id="synthetic-v016",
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
                source_id="synthetic-v016",
            ),
            RadiativeTransitionSpec(
                transition_id="al1_599",
                species_id="Al I",
                upper_state_id="al1_u2",
                lower_state_id="al1_g",
                wavelength_m=_wavelength(2.07),
                wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=1.0e8,
                source_id="synthetic-v016",
            ),
            RadiativeTransitionSpec(
                transition_id="al2_486",
                species_id="Al II",
                upper_state_id="al2_u1",
                lower_state_id="al2_g",
                wavelength_m=_wavelength(2.55),
                wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=1.5e8,
                source_id="synthetic-v016",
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
                source_id="synthetic-v016",
            ),
            ParticleStateSpec(
                state_id="cu1_u1",
                species_id="Cu I",
                energy_eV=2.10,
                degeneracy=4,
                configuration="3d10 4p",
                source_id="synthetic-v016",
            ),
            ParticleStateSpec(
                state_id="cu2_g",
                species_id="Cu II",
                energy_eV=0.0,
                degeneracy=1,
                configuration="3d10",
                source_id="synthetic-v016",
            ),
            ParticleStateSpec(
                state_id="cu2_u1",
                species_id="Cu II",
                energy_eV=2.384,
                degeneracy=3,
                configuration="3d9 4s",
                source_id="synthetic-v016",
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
                source_id="synthetic-v016",
            ),
            RadiativeTransitionSpec(
                transition_id="cu2_520",
                species_id="Cu II",
                upper_state_id="cu2_u1",
                lower_state_id="cu2_g",
                wavelength_m=_wavelength(2.384),
                wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=1.2e8,
                source_id="synthetic-v016",
            ),
        ]
        return species, states, transitions
    raise ValueError(metal)


def _catalog(
    metals: tuple[str, ...],
    *,
    source: ScientificSourceSpec | None = None,
    with_physics: bool = True,
) -> SpeciesCatalogSpec:
    source = _source() if source is None else source
    species: list[SpeciesDefinition] = []
    states: list[ParticleStateSpec] = []
    transitions: list[RadiativeTransitionSpec] = []
    for metal in metals:
        sp, st, tr = _metal_records(metal)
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
    states.append(
        ParticleStateSpec(
            state_id="ar1_g",
            species_id="Ar I",
            energy_eV=0.0,
            degeneracy=1,
            configuration="3s2 3p6",
            source_id=source.source_id,
        )
    )
    transitions = [item.model_copy(update={"source_id": source.source_id}) for item in transitions]
    states = [item.model_copy(update={"source_id": source.source_id}) for item in states]
    physics: SpeciesPhysicsDataSpec | None = None
    if with_physics:
        atomic_data = []
        for metal in metals:
            mass = 27.0 if metal == "Al" else 63.5
            atomic_data.extend(
                (
                    SpeciesAtomicDataSpec(
                        species_id=f"{metal} I",
                        mass_amu=mass,
                        ionization_energy_eV=6.0,
                        core_charge=2.0,
                        static_polarizability_m3=1.0e-30,
                        source_id=source.source_id,
                        units="u; eV; 1; m^3",
                        applicability="synthetic fixture only",
                        uncertainty_declaration="synthetic fixture, no experimental uncertainty",
                    ),
                    SpeciesAtomicDataSpec(
                        species_id=f"{metal} II",
                        mass_amu=mass,
                        ionization_energy_eV=18.0,
                        core_charge=3.0,
                        static_polarizability_m3=1.0e-30,
                        source_id=source.source_id,
                        units="u; eV; 1; m^3",
                        applicability="synthetic fixture only",
                        uncertainty_declaration="synthetic fixture, no experimental uncertainty",
                    ),
                )
            )
        atomic_data.append(
            SpeciesAtomicDataSpec(
                species_id="Ar I",
                mass_amu=40.0,
                ionization_energy_eV=15.76,
                core_charge=1.0,
                static_polarizability_m3=1.0e-30,
                source_id=source.source_id,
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
                source_id=source.source_id,
                units="m; 1; m^-3; eV",
                applicability="synthetic fixture only",
                uncertainty_declaration="synthetic fixture, no experimental uncertainty",
            )
            for tr in transitions
        )
        pairs = tuple(
            CollisionPairDataSpec(
                pair_id=f"pair_{metal}_{charge}_ar",
                emitter_species_id=f"{metal} {charge}",
                perturber_species_id="Ar I",
                perturber_static_polarizability_m3=1.0e-30,
                source_id=source.source_id,
                units="m^3",
                applicability="synthetic fixture only",
                uncertainty_declaration="synthetic fixture, no experimental uncertainty",
            )
            for metal in metals
            for charge in ("I", "II")
        )
        continuum = tuple(
            ContinuumSpeciesDataSpec(
                continuum_id=f"continuum_{metal}_II",
                species_id=f"{metal} II",
                effective_ion_charge=1.0,
                gaunt_ff=1.1,
                biberman_xi_fb=1.4,
                source_id=source.source_id,
                units="1",
                applicability="synthetic fixture only",
                uncertainty_declaration="synthetic fixture, no experimental uncertainty",
            )
            for metal in metals
        )
        physics = SpeciesPhysicsDataSpec(
            atomic_data=tuple(atomic_data),
            line_stark_data=stark,
            collision_pairs=pairs,
            continuum_data=continuum,
        )
    return SpeciesCatalogSpec(
        catalog_id="al-cu-synthetic-v016-" + "-".join(metals),
        sources=(source,),
        species=tuple(species),
        states=tuple(states),
        transitions=tuple(transitions),
        physics_data=physics,
        explicit_limitations=("synthetic_benchmark_not_real_atomic_data",),
    )


def _components(
    metals: tuple[str, ...],
    *,
    include_ion: bool = True,
    al_density: float = 1.0e18,
    cu_density: float = 1.0e18,
) -> tuple[Any, ...]:
    components: list[Any] = []
    for metal in metals:
        temperature = 0.8 if metal == "Al" else 0.9
        density = al_density if metal == "Al" else cu_density
        components.append(
            BoltzmannSpeciesPopulationComponent(
                species_id=f"{metal} I",
                excitation_temperature_eV=temperature,
                total_upper_column_density_m2=density * 0.01,
            )
        )
        if include_ion:
            components.append(
                BoltzmannSpeciesPopulationComponent(
                    species_id=f"{metal} II",
                    excitation_temperature_eV=1.0,
                    total_upper_column_density_m2=density * 1.0e-3,
                )
            )
    return tuple(components)


def _spec(
    catalog: SpeciesCatalogSpec,
    components: tuple[Any, ...] | None = None,
    *,
    inventory: ParticleInventorySpec | None = None,
    broadening: dict[str, Any] | None = None,
    transfer: dict[str, Any] | None = None,
) -> ScientificModelSpec:
    species = tuple(item.species_id for item in catalog.species)
    cumulative = len(species) > 1
    radiative = {item.species_id for item in catalog.transitions}
    if components is None:
        components = tuple(
            component
            for component in _components(("Al", "Cu"))
            if component.species_id in radiative
        )
    radiation_kwargs: dict[str, Any] = {
        "broadening_mode": "manual",
        "gaussian_sigma_m": 0.02e-9,
        "lorentz_hwhm_m": 0.0,
        "photon_energy_convention": "level_energy_difference",
    }
    radiation_kwargs.update(broadening or {})
    if radiation_kwargs.get("broadening_mode") == "physical_plasma" and "gaussian_sigma_m" not in (
        broadening or {}
    ):
        radiation_kwargs["gaussian_sigma_m"] = None
    return ScientificModelSpec(
        preset_id="species_general",
        species_composition=SpeciesCompositionSpec(
            species=species,
            coupling_regime="independent_superposition" if cumulative else "single_species",
        ),
        population_model=SpeciesIndependentPopulationSpec(
            components=components,
            inventory=inventory,
        ),
        radiation_structure=RadiationStructureSpec(**radiation_kwargs),
        transfer_model=TransferModelSpec(**{"mode": "optically_thin", **(transfer or {})}),
        spectral_representation=SpectralRepresentationSpec(
            wavelength_medium=WavelengthMedium.VACUUM,
            source_min_nm=430.0,
            source_max_nm=680.0,
            source_sampling_fwhm_nm=0.1,
        ),
        species_catalog=catalog,
    )


def _inventory(
    metals: tuple[str, ...] = ("Al",),
    *,
    ar_density: float = 1.0e20,
    electron_density: float = 1.0e17,
) -> ParticleInventorySpec:
    entries = []
    for metal in metals:
        entries.extend(
            (
                SpeciesDensityEntry(species_id=f"{metal} I", number_density_m3=1.0e18),
                SpeciesDensityEntry(species_id=f"{metal} II", number_density_m3=1.0e17),
            )
        )
    entries.append(SpeciesDensityEntry(species_id="Ar I", number_density_m3=ar_density))
    return ParticleInventorySpec(
        species_densities=tuple(entries),
        electron_density_m3=electron_density,
    )


def test_multi_element_stoichiometry_and_nonradiative_species_are_supported() -> None:
    n2 = SpeciesDefinition(
        species_id="N2",
        elements=(ElementCountSpec(element="N", atomic_number=7, count=2),),
        charge=0,
        kind="molecule",
        mass_amu=28.0,
    )
    n2_plus = SpeciesDefinition(
        species_id="N2+",
        elements=(ElementCountSpec(element="N", atomic_number=7, count=2),),
        charge=1,
        kind="ion",
        mass_amu=28.0,
    )
    no = SpeciesDefinition(
        species_id="NO",
        elements=(
            ElementCountSpec(element="N", atomic_number=7, count=1),
            ElementCountSpec(element="O", atomic_number=8, count=1),
        ),
        charge=0,
        kind="molecule",
        mass_amu=30.0,
    )
    aln = SpeciesDefinition(
        species_id="AlN",
        elements=(
            ElementCountSpec(element="Al", atomic_number=13, count=1),
            ElementCountSpec(element="N", atomic_number=7, count=1),
        ),
        charge=0,
        kind="molecule",
        mass_amu=41.0,
    )
    assert (n2.formula, n2.atomic_number, n2.neutral_atom_count) == ("N2", 14, 2)
    assert (n2_plus.formula, n2_plus.charge) == ("N2+", 1)
    assert no.element_counts() == {"N": 1, "O": 1}
    assert aln.element_counts() == {"Al": 1, "N": 1}
    with pytest.raises(ValidationError, match="duplicate element"):
        SpeciesDefinition(
            species_id="N2",
            elements=(
                ElementCountSpec(element="N", atomic_number=7, count=1),
                ElementCountSpec(element="N", atomic_number=7, count=1),
            ),
            charge=0,
            kind="molecule",
        )

    source = _source()
    n_catalog = SpeciesCatalogSpec(
        catalog_id="molecular-schema-v016",
        sources=(source,),
        species=(n2, n2_plus),
        states=(
            ParticleStateSpec(
                state_id="n2_g",
                species_id="N2",
                energy_eV=0.0,
                degeneracy=1,
                source_id=source.source_id,
            ),
            ParticleStateSpec(
                state_id="n2p_g",
                species_id="N2+",
                energy_eV=0.0,
                degeneracy=2,
                source_id=source.source_id,
            ),
        ),
        processes=(
            ProcessStepSpec(
                process_id="n2_ionize",
                kind="ionization",
                reactants=(ProcessTermSpec(state_id="n2_g"),),
                products=(ProcessTermSpec(state_id="n2p_g"),),
                electron_change=1,
                source_id=source.source_id,
            ),
        ),
    )
    assert n_catalog.processes[0].electron_change == 1
    with pytest.raises(ValidationError, match="inconsistent"):
        bad_energy = _catalog(("Al",), with_physics=False).model_dump(mode="json")
        bad_energy["transitions"][0]["wavelength_m"] = 700.0e-9
        SpeciesCatalogSpec.model_validate(bad_energy)
    with pytest.raises(ValidationError, match="element conservation"):
        SpeciesCatalogSpec(
            catalog_id="bad-molecular-element",
            sources=(source,),
            species=(n2, no),
            states=(
                ParticleStateSpec(
                    state_id="n2_g",
                    species_id="N2",
                    energy_eV=0.0,
                    degeneracy=1,
                    source_id=source.source_id,
                ),
                ParticleStateSpec(
                    state_id="no_g",
                    species_id="NO",
                    energy_eV=0.0,
                    degeneracy=1,
                    source_id=source.source_id,
                ),
            ),
            processes=(
                ProcessStepSpec(
                    process_id="bad",
                    kind="dissociation",
                    reactants=(ProcessTermSpec(state_id="n2_g"),),
                    products=(ProcessTermSpec(state_id="no_g"),),
                    source_id=source.source_id,
                ),
            ),
        )

    # Non-radiative Ar I participates in composition/inventory without emission.
    catalog = _catalog(("Al",), with_physics=False)
    inventory = _inventory(("Al",))
    spec = _spec(catalog, inventory=inventory)
    bad_inventory = ParticleInventorySpec(
        species_densities=(
            *inventory.species_densities,
            SpeciesDensityEntry(species_id="Cu I", number_density_m3=1.0e10),
        ),
        electron_density_m3=inventory.electron_density_m3,
    )
    with pytest.raises(ValidationError, match="outside species_catalog"):
        _spec(catalog, inventory=bad_inventory)
    invalid_payload = _spec(catalog, inventory=inventory).model_dump(mode="json")
    invalid_payload["population_model"]["inventory"]["species_densities"].append(
        {"species_id": "Cu I", "number_density_m3": 1.0e10}
    )
    http_response = TestClient(app).post(
        "/api/scene-lab/virtual/spec/synthesize",
        json={"scientific_spec": invalid_payload},
    )
    assert http_response.status_code == 422
    result = synthesize_species_independent_spectrum(spec)
    assert set(result.line_counts) == {"Al I", "Al II"}
    assert "Ar I" not in result.species_spectra
    assert result.charge_residual_m3 == pytest.approx(1.0e17 - 1.0e17)


def test_data_admission_requires_review_and_rejects_synthetic_flag_bypass() -> None:
    pending_source = _source(
        synthetic=False,
        license_status="unknown",
        review_status="pending_review",
        state_mapping="pending",
    )
    assert pending_source.admitted_for_scientific_use is False
    pending_catalog = _catalog(("Al",), source=pending_source, with_physics=False)
    with pytest.raises(ValueError, match="approved data admission"):
        synthesize_species_independent_spectrum(_spec(pending_catalog))

    with pytest.raises(ValidationError, match="review_reference"):
        _source(
            synthetic=False,
            license_status="reviewed",
            review_status="reviewed",
            state_mapping="complete",
            review_reference=None,
        )
    with pytest.raises(ValidationError, match="state_mapping_status"):
        _source(
            synthetic=False,
            license_status="reviewed",
            review_status="reviewed",
            state_mapping="pending",
            review_reference="review-1",
            review_record_hash="sha256:" + "e" * 64,
        )
    with pytest.raises(ValidationError, match="review_record_hash"):
        _source(
            synthetic=False,
            license_status="reviewed",
            review_status="reviewed",
            state_mapping="complete",
            review_reference="review-1",
        )
    with pytest.raises(ValidationError, match="synthetic fixture declarations"):
        _source(
            synthetic=False,
            license_status="reviewed",
            review_status="reviewed",
            state_mapping="complete",
            review_reference="review-1",
            review_record_hash="sha256:" + "e" * 64,
            applicability="synthetic architecture validation only",
        )
    with pytest.raises(ValidationError, match="synthetic fixture declarations"):
        _source(
            synthetic=False,
            license_status="reviewed",
            review_status="reviewed",
            state_mapping="complete",
            review_reference="review-1",
            review_record_hash="sha256:" + "e" * 64,
            units="synthetic fixture units",
        )
    with pytest.raises(ValidationError, match="citation"):
        _source(
            synthetic=False,
            license_status="reviewed",
            review_status="reviewed",
            state_mapping="complete",
            review_reference="review-1",
            review_record_hash="sha256:" + "e" * 64,
            citation="",
        )
    default_source = ScientificSourceSpec(
        source_id="unclassified",
        source_version="1",
        access_date=date(2026, 12, 21),
        source_hash="sha256:" + "f" * 64,
        license_status="unknown",
    )
    assert default_source.scientific_review_status == "pending_review"
    assert default_source.synthetic_fixture is False
    assert default_source.admitted_for_scientific_use is False
    with pytest.raises(ValidationError, match="restricted"):
        ScientificSourceSpec(
            source_id="restricted",
            source_version="1",
            access_date=date(2026, 12, 21),
            source_hash="sha256:" + "d" * 64,
            license_status="restricted",
            scientific_review_status="pending_review",
            state_mapping_status="pending",
            units="eV",
            applicability="test",
            uncertainty_declaration="missing",
        )

    reviewed_source = _source(
        synthetic=False,
        license_status="reviewed",
        review_status="reviewed",
        state_mapping="complete",
        review_reference="local-review-test-2026-12-21",
        review_record_hash="sha256:" + "e" * 64,
    )
    assert reviewed_source.admitted_for_scientific_use is True
    reviewed_catalog = _catalog(("Al",), source=reviewed_source, with_physics=False)
    accepted_spec = _spec(reviewed_catalog)
    result = synthesize_species_independent_spectrum(accepted_spec)
    assert result.synthetic_test_only is False
    assert result.evidence_level == "E2"
    assert "admitted_real_source_not_experimental_validation" in result.explicit_limitations
    assert "no_E4_E6_experimental_validation" in result.explicit_limitations
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        service = VirtualLabService(Path(__file__).resolve().parents[1], Path(tmp) / "runs")
        response = service.synthesize_spec(
            ScientificSynthesisRequest(
                scientific_spec=accepted_spec,
                persistence_options=PersistenceOptions(save_artifacts=False),
            )
        )
        assert response.evidence_level == "E2"
        assert response.review_status == "simulation_assumption_only"


def test_boltzmann_partition_normalization_and_uniform_slab_self_absorption() -> None:
    catalog = _catalog(("Al",), with_physics=False)
    components = (
        BoltzmannPartitionPopulationComponent(
            species_id="Al I",
            excitation_temperature_eV=0.6,
            species_number_density_m3=1.0e18,
            line_of_sight_m=0.02,
            normalization_state_ids=("al1_g", "al1_u1", "al1_u2"),
        ),
        BoltzmannPartitionPopulationComponent(
            species_id="Al II",
            excitation_temperature_eV=0.8,
            species_number_density_m3=1.0e16,
            line_of_sight_m=0.02,
            normalization_state_ids=("al2_g", "al2_u1"),
        ),
    )
    thin_spec = _spec(catalog, components)
    thin = synthesize_species_independent_spectrum(thin_spec)
    assert thin.line_counts == {"Al I": 2, "Al II": 1}
    assert float(np.max(np.asarray(thin.spectrum.spectral_density))) > 0.0
    slab_spec = _spec(
        catalog,
        components,
        transfer={
            "mode": "uniform_slab",
            "self_absorption_mode": "boltzmann_lower_levels",
            "line_of_sight_m": 0.02,
        },
    )
    thick = synthesize_species_independent_spectrum(slab_spec)
    thin_integral = float(
        np.trapezoid(
            np.asarray(thin.spectrum.spectral_density), np.asarray(thin.spectrum.wavelength_m)
        )
    )
    thick_integral = float(
        np.trapezoid(
            np.asarray(thick.emergent_spectrum.spectral_density),
            np.asarray(thick.emergent_spectrum.wavelength_m),
        )
    )
    assert 0.0 < thick_integral < thin_integral
    assert thick.emergent_spectrum.spectral_density is not thin.intrinsic_spectrum.spectral_density
    assert "uniform_slab_line_absorption_only" in thick.explicit_limitations

    # Explicit normalization scope: ground + two upper levels sum to the species number density.
    al_states = [state for state in catalog.states if state.species_id == "Al I"]
    partition = sum(state.degeneracy * np.exp(-state.energy_eV / 0.6) for state in al_states)
    expected_upper_columns = {
        state.state_id: 1.0e18
        * state.degeneracy
        * np.exp(-state.energy_eV / 0.6)
        / partition
        * 0.02
        for state in al_states
    }
    prescribed = (
        PrescribedStatePopulationComponent(
            species_id="Al I",
            populations=tuple(
                StatePopulationEntry(
                    state_id=state.state_id,
                    column_density_m2=expected_upper_columns[state.state_id],
                )
                for state in al_states
            ),
        ),
        PrescribedStatePopulationComponent(
            species_id="Al II",
            populations=(
                StatePopulationEntry(
                    state_id="al2_u1",
                    column_density_m2=1.0e16
                    * 3
                    * np.exp(-2.55 / 0.8)
                    / (1 + 3 * np.exp(-2.55 / 0.8))
                    * 0.02,
                ),
            ),
        ),
    )
    prescribed_result = synthesize_species_independent_spectrum(_spec(catalog, prescribed))
    assert np.allclose(
        np.asarray(prescribed_result.spectrum.spectral_density),
        np.asarray(thin.spectrum.spectral_density),
        rtol=1e-10,
        atol=1e-25,
    )


def test_physical_broadening_uses_typed_species_data_and_fails_closed() -> None:
    catalog = _catalog(("Al",), with_physics=True)
    inventory = _inventory(ar_density=2.0e20, electron_density=1.0e16)
    spec = _spec(
        catalog,
        inventory=inventory,
        broadening={
            "broadening_mode": "physical_plasma",
            "gas_temperature_K": 1000.0,
            "electron_density_m3": 1.0e20,
            "electron_temperature_eV": 2.0,
            "include_natural_broadening": True,
            "include_vdw_broadening": True,
            "include_stark_broadening": True,
        },
    )
    assert evaluate_scientific_compatibility(spec, None).compatible
    assert resolve_operator_key(spec) == "species_general_independent"
    result = synthesize_species_independent_spectrum(spec)
    density = np.asarray(result.spectrum.spectral_density)
    assert np.all(np.isfinite(density)) and float(np.max(density)) > 0.0

    # Changing explicit line Stark data changes the computed spectrum (no Ar fallback).
    raw = catalog.model_dump(mode="json")
    raw["physics_data"]["line_stark_data"][0]["reference_hwhm_m"] = 2.0e-11
    changed = SpeciesCatalogSpec.model_validate(raw)
    changed_result = synthesize_species_independent_spectrum(
        _spec(
            changed,
            inventory=inventory,
            broadening=spec.radiation_structure.model_dump(mode="json"),
        )
    )
    assert not np.allclose(
        np.asarray(changed_result.spectrum.spectral_density),
        density,
    )

    missing_atomic = catalog.model_dump(mode="json")
    missing_atomic["physics_data"]["atomic_data"] = [
        item
        for item in missing_atomic["physics_data"]["atomic_data"]
        if item["species_id"] != "Al I"
    ]
    with pytest.raises(ValueError, match="atomic data"):
        synthesize_species_independent_spectrum(
            _spec(
                SpeciesCatalogSpec.model_validate(missing_atomic),
                inventory=inventory,
                broadening=spec.radiation_structure.model_dump(mode="json"),
            )
        )

    missing_stark = catalog.model_dump(mode="json")
    missing_stark["physics_data"]["line_stark_data"] = [
        item
        for item in missing_stark["physics_data"]["line_stark_data"]
        if item["transition_id"] != "al1_500"
    ]
    with pytest.raises(ValueError, match="Stark broadening"):
        synthesize_species_independent_spectrum(
            _spec(
                SpeciesCatalogSpec.model_validate(missing_stark),
                inventory=inventory,
                broadening=spec.radiation_structure.model_dump(mode="json"),
            )
        )

    missing_pair = catalog.model_dump(mode="json")
    missing_pair["physics_data"]["collision_pairs"] = [
        item
        for item in missing_pair["physics_data"]["collision_pairs"]
        if item["emitter_species_id"] != "Al I"
    ]
    with pytest.raises(ValueError, match="collision pair"):
        synthesize_species_independent_spectrum(
            _spec(
                SpeciesCatalogSpec.model_validate(missing_pair),
                inventory=inventory,
                broadening=spec.radiation_structure.model_dump(mode="json"),
            )
        )

    no_physics = _catalog(("Al",), with_physics=False)
    with pytest.raises(ValidationError, match="physics_data"):
        _spec(
            no_physics,
            inventory=inventory,
            broadening={
                "broadening_mode": "physical_plasma",
                "gas_temperature_K": 1000.0,
                "electron_density_m3": 1.0e20,
                "electron_temperature_eV": 2.0,
            },
        )


def test_generic_continuum_uses_species_parameters_and_requires_ionic_data() -> None:
    catalog = _catalog(("Al",), with_physics=True)
    inventory = _inventory(electron_density=1.0e16)
    common_broadening = {
        "broadening_mode": "manual",
        "gaussian_sigma_m": 0.02e-9,
    }
    line_only = synthesize_species_independent_spectrum(
        _spec(
            catalog,
            inventory=inventory,
            broadening=common_broadening,
        )
    )
    continuum_spec = _spec(
        catalog,
        inventory=inventory,
        broadening={
            **common_broadening,
            "include_continuum": True,
            "electron_density_m3": 1.0e16,
            "electron_temperature_eV": 2.0,
        },
        transfer={"mode": "optically_thin", "line_of_sight_m": 0.01},
    )
    assert evaluate_scientific_compatibility(continuum_spec, None).compatible
    with_cont = synthesize_species_independent_spectrum(continuum_spec)
    line_integral = float(
        np.trapezoid(
            np.asarray(line_only.spectrum.spectral_density),
            np.asarray(line_only.spectrum.wavelength_m),
        )
    )
    cont_integral = float(
        np.trapezoid(
            np.asarray(with_cont.spectrum.spectral_density),
            np.asarray(with_cont.spectrum.wavelength_m),
        )
    )
    assert cont_integral > line_integral

    raw = catalog.model_dump(mode="json")
    raw["physics_data"]["continuum_data"][0]["gaunt_ff"] = 2.0
    changed = synthesize_species_independent_spectrum(
        _spec(
            SpeciesCatalogSpec.model_validate(raw),
            inventory=inventory,
            broadening={
                **common_broadening,
                "include_continuum": True,
                "electron_density_m3": 1.0e16,
                "electron_temperature_eV": 2.0,
            },
            transfer={"mode": "optically_thin", "line_of_sight_m": 0.01},
        )
    )
    assert not np.allclose(
        np.asarray(changed.spectrum.spectral_density),
        np.asarray(with_cont.spectrum.spectral_density),
    )

    missing = catalog.model_dump(mode="json")
    missing["physics_data"]["continuum_data"] = []
    with pytest.raises(ValidationError, match="continuum data"):
        _spec(
            SpeciesCatalogSpec.model_validate(missing),
            inventory=inventory,
            broadening={
                **common_broadening,
                "include_continuum": True,
                "electron_density_m3": 1.0e16,
                "electron_temperature_eV": 2.0,
            },
            transfer={"mode": "optically_thin", "line_of_sight_m": 0.01},
        )


def test_al_cu_cross_species_benchmarks_mixed_spectrum_and_virtual_instrument(
    tmp_path: Any,
) -> None:
    al_catalog = _catalog(("Al",), with_physics=False)
    cu_catalog = _catalog(("Cu",), with_physics=False)
    al_spec = _spec(
        al_catalog,
        (
            BoltzmannSpeciesPopulationComponent(
                species_id="Al I",
                excitation_temperature_eV=0.8,
                total_upper_column_density_m2=1.0e15,
            ),
            BoltzmannSpeciesPopulationComponent(
                species_id="Al II",
                excitation_temperature_eV=1.0,
                total_upper_column_density_m2=5.0e13,
            ),
        ),
    )
    cu_spec = _spec(
        cu_catalog,
        (
            BoltzmannSpeciesPopulationComponent(
                species_id="Cu I",
                excitation_temperature_eV=0.9,
                total_upper_column_density_m2=1.0e15,
            ),
            BoltzmannSpeciesPopulationComponent(
                species_id="Cu II",
                excitation_temperature_eV=1.0,
                total_upper_column_density_m2=5.0e13,
            ),
        ),
    )
    al = synthesize_species_independent_spectrum(al_spec)
    cu = synthesize_species_independent_spectrum(cu_spec)
    for result, centers in (
        (al, (486.2, 499.9, 599.0)),
        (cu, (520.1, 590.4)),
    ):
        wl_nm = np.asarray(result.spectrum.wavelength_m) * 1.0e9
        density = np.asarray(result.spectrum.spectral_density)
        for center in centers:
            mask = np.abs(wl_nm - center) < 1.0
            assert mask.any() and float(np.max(density[mask])) > 0.0

    mixed_catalog = _catalog(("Al", "Cu"), with_physics=False)
    mixed = synthesize_species_independent_spectrum(_spec(mixed_catalog))
    assert mixed.line_counts == {"Al I": 2, "Al II": 1, "Cu I": 1, "Cu II": 1}
    combined = np.asarray(mixed.spectrum.spectral_density)
    summed = sum(np.asarray(item.spectral_density) for item in mixed.species_spectra.values())
    assert np.allclose(combined, summed, rtol=1e-12, atol=1e-28)
    wl_nm = np.asarray(mixed.spectrum.wavelength_m) * 1.0e9
    for center in (486.2, 499.9, 520.1, 590.4, 599.0):
        assert float(np.max(combined[np.abs(wl_nm - center) < 1.0])) > 0.0

    presets = builtin_virtual_instrument_presets()
    ideal = next(p for p in presets if p.kind == "ideal_spectrum")
    ideal_cfg = VirtualInstrumentConfig.model_validate(
        {
            **ideal.model_dump(),
            "band_min_nm": 440.0,
            "band_max_nm": 650.0,
        }
    )
    ideal_obs = observe_steady_spectrum_with_virtual_instrument(mixed.emergent_spectrum, ideal_cfg)
    assert ideal_obs.output_capability == "ideal_physical_only"
    array = next(p for p in presets if p.kind == "array_spectrometer")
    array_cfg = VirtualInstrumentConfig.model_validate(
        {
            **array.model_dump(),
            "band_min_nm": 440.0,
            "band_max_nm": 650.0,
            "ilsf_fwhm_nm": TrackedParameter(value=0.15, unit="nm", source="user_defined"),
        }
    )
    mixed_obs = observe_steady_spectrum_with_virtual_instrument(mixed.emergent_spectrum, array_cfg)
    al_obs = observe_steady_spectrum_with_virtual_instrument(al.emergent_spectrum, array_cfg)
    cu_obs = observe_steady_spectrum_with_virtual_instrument(cu.emergent_spectrum, array_cfg)
    for obs in (mixed_obs, al_obs, cu_obs):
        assert np.all(np.isfinite(obs.expected_observation))
    assert not np.allclose(mixed_obs.expected_observation, al_obs.expected_observation)
    assert not np.allclose(mixed_obs.expected_observation, cu_obs.expected_observation)

    # Authoritative Python, REST and archive replay paths share the same scientific result.
    client = TestClient(app)
    mixed_model = _spec(mixed_catalog)
    payload = {
        "scientific_spec": mixed_model.model_dump(mode="json"),
        "persistence_options": {"save_artifacts": False},
    }
    rest = client.post("/api/scene-lab/virtual/spec/synthesize", json=payload)
    assert rest.status_code == 200, rest.text
    body = rest.json()
    assert body["species_mode"] == "species_general"
    assert body["line_counts"] == {"Al I": 2, "Al II": 1, "Cu I": 1, "Cu II": 1}
    assert body["evidence_level"] == "E3"
    preview = body["spectrum"]
    from backend.workbench_cli import execute

    cli_request = tmp_path / "species_general_request.json"
    cli_request.write_text(
        json.dumps(
            {
                "scientific_spec": mixed_model.model_dump(mode="json"),
                "persistence_options": {"save_artifacts": False},
            }
        ),
        encoding="utf-8",
    )
    cli_response = execute("synthesize-spec", cli_request)
    assert cli_response.line_counts == body["line_counts"]
    assert cli_response.species_mode == "species_general"
    assert cli_response.evidence_level == "E3"
    assert cli_response.spectrum_sha256 == body["spectrum_sha256"]
    assert len(preview["wavelength_nm"]) == preview["full_point_count"] or preview[
        "full_point_count"
    ] >= len(preview["wavelength_nm"])
    assert all(np.isfinite(preview["emergent_W_m2_sr_nm"]))
    assert max(preview["emergent_W_m2_sr_nm"]) > 0.0
    # Archive replay via the authoritative service keeps identical physical output.
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        service = VirtualLabService(Path(__file__).resolve().parents[1], Path(tmp) / "runs")
        response = service.synthesize_spec(
            ScientificSynthesisRequest(
                scientific_spec=mixed_model,
                persistence_options=PersistenceOptions(save_artifacts=True),
            )
        )
        assert response.run_id is not None
        replay = service.replay_run(response.run_id)
        assert replay.replay_matched is True


def test_synthetic_benchmark_templates_parameter_sweep_and_physical_state_identity(
    tmp_path: Any,
) -> None:
    from pathlib import Path

    from arspectwin.simulate.scientific_spec import build_preset_scientific_spec
    from backend.virtual_sweep import (
        WorkbenchSweepRequest,
        run_workbench_sweep,
        workbench_sweep_axes,
    )

    for template_id, expected_species in (
        ("species_general_al_synthetic", {"Ar I", "Al I", "Al II"}),
        ("species_general_cu_synthetic", {"Ar I", "Cu I", "Cu II"}),
        ("species_general_al_cu_synthetic", {"Ar I", "Al I", "Al II", "Cu I", "Cu II"}),
    ):
        spec = build_preset_scientific_spec(template_id)
        assert spec.inferred_preset_id() == "species_general"
        assert spec.species_catalog is not None
        assert spec.species_catalog.sources[0].synthetic_fixture is True
        result = synthesize_species_independent_spectrum(spec)
        assert set(spec.species_composition.species) == expected_species
        assert result.evidence_level == "E3"
        assert result.synthetic_test_only is True
        assert float(np.max(np.asarray(result.spectrum.spectral_density))) > 0.0
        # Display window / sampling grid do not change the physical-state identity.
        resampled = ScientificModelSpec.model_validate(
            {
                **spec.model_dump(mode="json"),
                "spectral_representation": {
                    "wavelength_medium": "vacuum",
                    "source_min_nm": 450.0,
                    "source_max_nm": 620.0,
                    "source_sampling_fwhm_nm": 0.2,
                },
            }
        )
        assert resampled.active_physical_state_payload() == spec.active_physical_state_payload()

    from arspectwin.simulate.species_benchmarks import (
        build_synthetic_species_catalog,
        default_synthetic_population,
    )

    for benchmark_id, expected in (
        ("ar_al_synthetic", {"Ar I", "Al I", "Al II"}),
        ("ar_cu_synthetic", {"Ar I", "Cu I", "Cu II"}),
    ):
        catalog = build_synthetic_species_catalog(benchmark_id)
        population = default_synthetic_population(catalog)
        result = synthesize_species_independent_spectrum(_spec(catalog, population.components))
        assert expected == set(result.line_counts)

    spec = build_preset_scientific_spec("species_general_al_cu_synthetic")
    axes = workbench_sweep_axes(spec)
    parameters = {axis.parameter for axis in axes}
    assert "excitation_temperature_eV" in parameters
    from arspectwin.simulate.parameter_consumption import OPERATOR_CONSUMPTION_BY_KEY

    consumption = {
        entry.parameter_path: entry.status
        for entry in OPERATOR_CONSUMPTION_BY_KEY["species_general_independent"].entries
    }
    assert consumption["radiation_structure.gas_temperature_K"] == "physics_consumed"
    assert consumption["radiation_structure.include_continuum"] == "physics_consumed"
    assert consumption["radiation_structure.electron_density_m3"] == "physics_consumed"
    assert consumption["radiation_structure.continuum_gaunt_ff"] == "not_applicable"
    assert consumption["transfer_model.line_of_sight_m"] == "physics_consumed"
    presets = builtin_virtual_instrument_presets()
    array = next(p for p in presets if p.kind == "array_spectrometer")
    array_cfg = VirtualInstrumentConfig.model_validate(
        {
            **array.model_dump(),
            "band_min_nm": 440.0,
            "band_max_nm": 650.0,
            "ilsf_fwhm_nm": TrackedParameter(value=0.15, unit="nm", source="user_defined"),
        }
    )
    request = WorkbenchSweepRequest(
        scientific_spec=spec,
        parameter="excitation_temperature_eV",
        values=(0.65, 0.95),
        instruments=(array_cfg,),
        save_artifacts=False,
    )
    service = VirtualLabService(Path(__file__).resolve().parents[1], tmp_path / "runs")
    sweep = run_workbench_sweep(service, request)
    assert sweep.physical_synthesis_count == 2
    assert sweep.instrument_config_count == 1
    assert sweep.total_observations == 2
    assert sweep.leakage_audit.passed is True
    assert len({record.emergent_sha256 for record in sweep.records}) == 2
    assert len({record.physical_group_id for record in sweep.records}) == 2
    # Applied sweep models are valid physical states through the common spec validator.
    applied_a = ScientificModelSpec.model_validate(
        {
            **spec.model_dump(mode="json"),
            "population_model": {
                **spec.population_model.model_dump(mode="json"),
                "components": [
                    {**component.model_dump(mode="json"), "excitation_temperature_eV": 0.65}
                    for component in spec.population_model.components
                ],
            },
        }
    )
    applied_b = ScientificModelSpec.model_validate(
        {
            **spec.model_dump(mode="json"),
            "population_model": {
                **spec.population_model.model_dump(mode="json"),
                "components": [
                    {**component.model_dump(mode="json"), "excitation_temperature_eV": 0.95}
                    for component in spec.population_model.components
                ],
            },
        }
    )
    assert not np.allclose(
        np.asarray(synthesize_species_independent_spectrum(applied_a).spectrum.spectral_density),
        np.asarray(synthesize_species_independent_spectrum(applied_b).spectrum.spectral_density),
    )


def test_al_synthetic_diagnostic_recovers_boltzmann_temperature_and_column() -> None:
    from arspectwin.simulate.species_recovery import recover_species_boltzmann_component

    catalog = _catalog(("Al",), with_physics=False)
    true_spec = _spec(
        catalog,
        (
            BoltzmannSpeciesPopulationComponent(
                species_id="Al I",
                excitation_temperature_eV=0.8,
                total_upper_column_density_m2=1.0e15,
            ),
            BoltzmannSpeciesPopulationComponent(
                species_id="Al II",
                excitation_temperature_eV=1.0,
                total_upper_column_density_m2=5.0e13,
            ),
        ),
    )
    true_result = synthesize_species_independent_spectrum(true_spec)
    observed = np.asarray(true_result.intrinsic_spectrum.spectral_density)
    wl = np.asarray(true_result.intrinsic_spectrum.wavelength_m)
    # Downsample the 480-620 nm region covering Al I 500/599 nm lines.
    mask = (wl >= 480.0e-9) & (wl <= 620.0e-9)
    recovery = recover_species_boltzmann_component(
        true_spec,
        "Al I",
        wl[mask],
        observed[mask],
        initial_excitation_temperature_eV=0.65,
        initial_total_upper_column_density_m2=5.0e14,
        temperature_bounds_eV=(0.4, 1.5),
        column_bounds_m2=(1.0e14, 5.0e15),
        standard_deviation_W_m2_sr_m=max(float(np.max(observed[mask])) * 1.0e-3, 1.0e-30),
        max_evaluations=60,
    )
    assert recovery.status == "fitted", recovery.reason_code
    assert recovery.evidence_level == "E3"
    assert recovery.synthetic_test_only is True
    assert recovery.fitted_excitation_temperature_eV == pytest.approx(0.8, rel=5.0e-2)
    assert recovery.fitted_total_upper_column_density_m2 == pytest.approx(1.0e15, rel=5.0e-2)
    assert "synthetic_recovery_only_E3" in recovery.explicit_limitations
    with pytest.raises(ValueError, match="no population component"):
        recover_species_boltzmann_component(
            true_spec,
            "Cu I",
            wl[mask],
            observed[mask],
            initial_excitation_temperature_eV=0.8,
            initial_total_upper_column_density_m2=1.0e15,
        )
    reviewed_source = _source(
        synthetic=False,
        license_status="reviewed",
        review_status="reviewed",
        state_mapping="complete",
        review_reference="local-review-test-2026-12-21",
        review_record_hash="sha256:" + "e" * 64,
    )
    reviewed_spec = _spec(
        _catalog(("Al",), source=reviewed_source, with_physics=False),
        components=(
            BoltzmannSpeciesPopulationComponent(
                species_id="Al I",
                excitation_temperature_eV=0.8,
                total_upper_column_density_m2=1.0e15,
            ),
            BoltzmannSpeciesPopulationComponent(
                species_id="Al II",
                excitation_temperature_eV=1.0,
                total_upper_column_density_m2=5.0e13,
            ),
        ),
    )
    reviewed_result = synthesize_species_independent_spectrum(reviewed_spec)
    reviewed_mask = (np.asarray(reviewed_result.emergent_spectrum.wavelength_m) >= 480.0e-9) & (
        np.asarray(reviewed_result.emergent_spectrum.wavelength_m) <= 620.0e-9
    )
    reviewed_recovery = recover_species_boltzmann_component(
        reviewed_spec,
        "Al I",
        np.asarray(reviewed_result.emergent_spectrum.wavelength_m)[reviewed_mask],
        np.asarray(reviewed_result.emergent_spectrum.spectral_density)[reviewed_mask],
        initial_excitation_temperature_eV=0.7,
        initial_total_upper_column_density_m2=5.0e14,
        temperature_bounds_eV=(0.5, 1.2),
        column_bounds_m2=(1.0e14, 5.0e15),
        max_evaluations=60,
    )
    assert reviewed_recovery.status == "fitted", reviewed_recovery.reason_code
    assert reviewed_recovery.evidence_level == "E2"
    assert reviewed_recovery.synthetic_test_only is False
    assert reviewed_recovery.fitted_excitation_temperature_eV == pytest.approx(0.8, rel=5.0e-2)
    assert reviewed_recovery.fitted_total_upper_column_density_m2 == pytest.approx(
        1.0e15, rel=5.0e-2
    )
    assert (
        "admitted_source_recovery_reported_as_E2_not_experimental_validation"
        in reviewed_recovery.explicit_limitations
    )
    blocked_recovery = recover_species_boltzmann_component(
        true_spec,
        "Al I",
        wl[mask],
        observed[mask],
        initial_excitation_temperature_eV=0.2,
        initial_total_upper_column_density_m2=1.0e10,
        temperature_bounds_eV=(0.15, 10.0),
        column_bounds_m2=(1.0e8, 1.0e24),
        standard_deviation_W_m2_sr_m=max(float(np.max(observed[mask])) * 1.0e-3, 1.0e-30),
        max_evaluations=5,
    )
    assert blocked_recovery.status == "blocked"
    assert blocked_recovery.reason_code is not None
    assert blocked_recovery.fitted_excitation_temperature_eV is None
    assert blocked_recovery.fitted_total_upper_column_density_m2 is None


def test_physical_plasma_broadening_flag_combinations() -> None:
    catalog = _catalog(("Al",), with_physics=True)
    inventory = _inventory(ar_density=2.0e20, electron_density=1.0e16)
    spectra: dict[tuple[bool, bool, bool], tuple[np.ndarray, np.ndarray]] = {}
    shared_wl = np.linspace(499.0e-9, 501.0e-9, 2001)
    for include_natural, include_vdw, include_stark in (
        (natural, vdw, stark)
        for natural in (False, True)
        for vdw in (False, True)
        for stark in (False, True)
    ):
        broadening: dict[str, Any] = {
            "broadening_mode": "physical_plasma",
            "gas_temperature_K": 1000.0,
            "include_natural_broadening": include_natural,
            "include_vdw_broadening": include_vdw,
            "include_stark_broadening": include_stark,
        }
        if include_stark:
            broadening["electron_density_m3"] = 1.0e20
            broadening["electron_temperature_eV"] = 2.0
        spec = _spec(catalog, inventory=inventory, broadening=broadening)
        compatibility = evaluate_scientific_compatibility(spec, None)
        assert compatibility.compatible, (
            include_natural,
            include_vdw,
            include_stark,
            compatibility.rejection_reasons,
        )
        result = synthesize_species_independent_spectrum(spec)
        density = np.asarray(result.spectrum.spectral_density)
        assert np.all(np.isfinite(density)) and float(np.max(density)) > 0.0
        spectra[(include_natural, include_vdw, include_stark)] = (
            np.asarray(result.spectrum.wavelength_m),
            density,
        )

    def _sampled(key: tuple[bool, bool, bool]) -> np.ndarray:
        wl, values = spectra[key]
        return np.asarray(np.interp(shared_wl, wl, values), dtype=np.float64)

    assert not np.allclose(_sampled((True, False, False)), _sampled((False, True, False)))
    assert not np.allclose(_sampled((True, False, False)), _sampled((False, False, True)))
    assert not np.allclose(_sampled((False, True, False)), _sampled((True, True, True)))
    assert not np.allclose(_sampled((False, False, False)), _sampled((True, True, True)))
    bad = _spec(
        catalog,
        inventory=inventory,
        broadening={
            "broadening_mode": "physical_plasma",
            "gas_temperature_K": 1000.0,
            "include_natural_broadening": True,
            "include_vdw_broadening": False,
            "include_stark_broadening": False,
            "electron_density_m3": 1.0e20,
            "electron_temperature_eV": 2.0,
        },
    )
    assert not evaluate_scientific_compatibility(bad, None).compatible


def test_uniform_slab_requires_lower_state_density_and_absorbs_across_species() -> None:
    catalog = _catalog(("Al",), with_physics=False)
    upper_only = (
        PrescribedStatePopulationComponent(
            species_id="Al I",
            populations=(StatePopulationEntry(state_id="al1_u1", column_density_m2=1.0e12),),
        ),
        PrescribedStatePopulationComponent(
            species_id="Al II",
            populations=(StatePopulationEntry(state_id="al2_u1", column_density_m2=1.0e12),),
        ),
    )
    slab_transfer = {
        "mode": "uniform_slab",
        "self_absorption_mode": "boltzmann_lower_levels",
        "line_of_sight_m": 0.02,
    }
    with pytest.raises(ValueError, match="lower-state density"):
        synthesize_species_independent_spectrum(_spec(catalog, upper_only, transfer=slab_transfer))

    absorbing = (
        PrescribedStatePopulationComponent(
            species_id="Al I",
            populations=(
                StatePopulationEntry(state_id="al1_g", column_density_m2=2.0e16),
                StatePopulationEntry(state_id="al1_u1", column_density_m2=1.0e12),
                StatePopulationEntry(state_id="al1_u2", column_density_m2=1.0e12),
            ),
        ),
        PrescribedStatePopulationComponent(
            species_id="Al II",
            populations=(
                StatePopulationEntry(state_id="al2_g", column_density_m2=2.0e16),
                StatePopulationEntry(state_id="al2_u1", column_density_m2=1.0e12),
            ),
        ),
    )
    thin = synthesize_species_independent_spectrum(_spec(catalog, absorbing))
    thick = synthesize_species_independent_spectrum(
        _spec(catalog, absorbing, transfer=slab_transfer)
    )
    thin_integral = float(
        np.trapezoid(
            np.asarray(thin.intrinsic_spectrum.spectral_density),
            np.asarray(thin.intrinsic_spectrum.wavelength_m),
        )
    )
    thick_integral = float(
        np.trapezoid(
            np.asarray(thick.emergent_spectrum.spectral_density),
            np.asarray(thick.emergent_spectrum.wavelength_m),
        )
    )
    assert 0.0 < thick_integral < thin_integral
    assert np.allclose(
        np.asarray(thick.intrinsic_spectrum.spectral_density),
        np.asarray(thin.spectrum.spectral_density),
        rtol=1e-12,
        atol=1e-30,
    )


def test_partition_normalization_scope_excludes_outside_states() -> None:
    catalog = _catalog(("Al",), with_physics=False)
    partitioned = (
        BoltzmannPartitionPopulationComponent(
            species_id="Al I",
            excitation_temperature_eV=0.6,
            species_number_density_m3=1.0e18,
            line_of_sight_m=0.02,
            normalization_state_ids=("al1_g", "al1_u1"),
        ),
        BoltzmannPartitionPopulationComponent(
            species_id="Al II",
            excitation_temperature_eV=0.8,
            species_number_density_m3=1.0e16,
            line_of_sight_m=0.02,
            normalization_state_ids=("al2_g", "al2_u1"),
        ),
    )
    result = synthesize_species_independent_spectrum(_spec(catalog, partitioned))
    z_al = 2.0 + 4.0 * np.exp(-2.48 / 0.6)
    z_al2 = 1.0 + 3.0 * np.exp(-2.55 / 0.8)
    columns_al = {
        "al1_g": 1.0e18 * 2.0 / z_al * 0.02,
        "al1_u1": 1.0e18 * 4.0 * np.exp(-2.48 / 0.6) / z_al * 0.02,
        "al1_u2": 0.0,
    }
    columns_al2 = {
        "al2_g": 1.0e16 * 1.0 / z_al2 * 0.02,
        "al2_u1": 1.0e16 * 3.0 * np.exp(-2.55 / 0.8) / z_al2 * 0.02,
    }
    prescribed = (
        PrescribedStatePopulationComponent(
            species_id="Al I",
            populations=tuple(
                StatePopulationEntry(state_id=state_id, column_density_m2=value)
                for state_id, value in columns_al.items()
            ),
        ),
        PrescribedStatePopulationComponent(
            species_id="Al II",
            populations=tuple(
                StatePopulationEntry(state_id=state_id, column_density_m2=value)
                for state_id, value in columns_al2.items()
            ),
        ),
    )
    expected = synthesize_species_independent_spectrum(_spec(catalog, prescribed))
    assert np.allclose(
        np.asarray(result.spectrum.spectral_density),
        np.asarray(expected.spectrum.spectral_density),
        rtol=1e-10,
        atol=1e-25,
    )
    wl_nm = np.asarray(result.spectrum.wavelength_m) * 1.0e9
    density = np.asarray(result.spectrum.spectral_density)
    assert float(np.max(density[np.abs(wl_nm - 598.957) < 0.5])) <= 1.0e-12 * float(
        np.max(density[np.abs(wl_nm - 499.936) < 0.5])
    )


def test_generic_continuum_multiple_ions_and_air_medium() -> None:
    catalog = _catalog(("Al", "Cu"), with_physics=True)
    inventory = _inventory(("Al", "Cu"), electron_density=1.0e16)
    spec = _spec(
        catalog,
        inventory=inventory,
        broadening={
            "broadening_mode": "manual",
            "gaussian_sigma_m": 0.02e-9,
            "include_continuum": True,
            "electron_density_m3": 1.0e16,
            "electron_temperature_eV": 2.0,
        },
        transfer={"mode": "optically_thin", "line_of_sight_m": 0.01},
    )
    assert evaluate_scientific_compatibility(spec, None).compatible
    result = synthesize_species_independent_spectrum(spec)
    density = np.asarray(result.spectrum.spectral_density)
    assert np.all(np.isfinite(density)) and np.all(density > 0.0)
    assert "continuum_added_to_total_spectrum_not_species_spectra" in result.explicit_limitations
    no_cu_inventory = ParticleInventorySpec(
        species_densities=tuple(
            entry
            if entry.species_id != "Cu II"
            else SpeciesDensityEntry(species_id="Cu II", number_density_m3=0.0)
            for entry in inventory.species_densities
        ),
        electron_density_m3=inventory.electron_density_m3,
    )
    no_cu_result = synthesize_species_independent_spectrum(
        _spec(
            catalog,
            inventory=no_cu_inventory,
            broadening={
                "broadening_mode": "manual",
                "gaussian_sigma_m": 0.02e-9,
                "include_continuum": True,
                "electron_density_m3": 1.0e16,
                "electron_temperature_eV": 2.0,
            },
            transfer={"mode": "optically_thin", "line_of_sight_m": 0.01},
        )
    )
    assert np.allclose(
        np.asarray(result.spectrum.wavelength_m),
        np.asarray(no_cu_result.spectrum.wavelength_m),
    )
    continuum_difference = density - np.asarray(no_cu_result.spectrum.spectral_density)
    assert float(np.min(continuum_difference)) >= -1.0e-25
    assert float(np.max(continuum_difference)) > 0.0

    vacuum_spec = _spec(_catalog(("Al",), with_physics=False))
    vacuum_result = synthesize_species_independent_spectrum(vacuum_spec)
    air_spec = ScientificModelSpec.model_validate(
        {
            **vacuum_spec.model_dump(mode="json"),
            "spectral_representation": {
                "wavelength_medium": "air",
                "source_min_nm": 430.0,
                "source_max_nm": 680.0,
                "source_sampling_fwhm_nm": 0.1,
            },
        }
    )
    air_result = synthesize_species_independent_spectrum(air_spec)
    assert air_result.spectrum.grid.wavelength_medium.value == "air"
    assert float(np.max(np.asarray(air_result.spectrum.spectral_density))) > 0.0
    vacuum_wl = np.asarray(vacuum_result.spectrum.wavelength_m) * 1.0e9
    vacuum_density = np.asarray(vacuum_result.spectrum.spectral_density)
    air_wl = np.asarray(air_result.spectrum.wavelength_m) * 1.0e9
    air_density = np.asarray(air_result.spectrum.spectral_density)
    vacuum_mask = np.abs(vacuum_wl - 500.0) < 2.0
    air_mask = np.abs(air_wl - 500.0) < 2.0
    vacuum_peak = float(vacuum_wl[vacuum_mask][np.argmax(vacuum_density[vacuum_mask])])
    air_peak = float(air_wl[air_mask][np.argmax(air_density[air_mask])])
    assert abs(air_peak - vacuum_peak) > 0.05


def test_architecture_guard_detects_species_hardcoding_in_concatenation_and_fstrings() -> None:
    from scripts.check_architecture_compliance import species_hardcoding_errors

    assert species_hardcoding_errors('value = "Al " + "I"', "sample.py")
    assert species_hardcoding_errors('value = f"{species_prefix} I"', "sample.py")
    assert species_hardcoding_errors('value = f"{name} III"', "sample.py")
    assert species_hardcoding_errors("value = f\"{'Al'} I\"", "sample.py")
    assert species_hardcoding_errors('value = "Fe III"', "sample.py")
    assert species_hardcoding_errors('value = "N2+"', "sample.py")
    assert not species_hardcoding_errors('"""Al I in docstring only"""\nvalue = 1', "sample.py")
    assert not species_hardcoding_errors(
        'labels = [f"{element} {roman}" for element, roman in pairs]', "sample.py"
    )
