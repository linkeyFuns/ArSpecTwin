"""V0.15 species-agnostic architecture and non-Ar (He I / H I) forward validation."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from pydantic import ValidationError

from arspectwin.instrument.virtual_twin import (
    TrackedParameter,
    VirtualInstrumentConfig,
    builtin_virtual_instrument_presets,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.capability_registry import evaluate_scientific_compatibility
from arspectwin.simulate.coupled_cr_synthetic import build_synthetic_coupled_cr_dataset
from arspectwin.simulate.parameter_consumption import resolve_operator_key
from arspectwin.simulate.scientific_spec import (
    NumericalSynthesisOptions,
    PersistenceOptions,
    RadiationStructureSpec,
    ScientificModelSpec,
    ScientificSynthesisRequest,
    SpeciesCompositionSpec,
    SpectralRepresentationSpec,
    TransferModelSpec,
)
from arspectwin.simulate.species_contract import (
    BoltzmannSpeciesPopulationComponent,
    ParticleInventorySpec,
    ParticleStateSpec,
    PrescribedStatePopulationComponent,
    ProcessStepSpec,
    ProcessTermSpec,
    RadiativeTransitionSpec,
    ScientificSourceSpec,
    SpeciesCatalogSpec,
    SpeciesDefinition,
    SpeciesDensityEntry,
    SpeciesIndependentPopulationSpec,
    StatePopulationEntry,
)
from arspectwin.simulate.species_forward import synthesize_species_independent_spectrum
from arspectwin.simulate.species_kinetics_adapter import kinetic_dataset_to_species_catalog
from arspectwin.simulate.virtual_observation import (
    observe_steady_spectrum_with_virtual_instrument,
)
from arspectwin.spectra.lines import boltzmann_population
from backend.virtual_lab import VirtualLabService

ROOT = Path(__file__).resolve().parents[1]


def _source() -> ScientificSourceSpec:
    return ScientificSourceSpec(
        source_id="synthetic-v015",
        source_version="1",
        access_date=date(2026, 12, 21),
        source_hash="sha256:" + "a" * 64,
        license_status="reviewed",
        synthetic_fixture=True,
        citation="Original synthetic fixture for V0.15 architecture validation",
    )


def _catalog() -> SpeciesCatalogSpec:
    return SpeciesCatalogSpec(
        catalog_id="he-h-synthetic-v015",
        sources=(_source(),),
        species=(
            SpeciesDefinition(
                species_id="He I", element="He", atomic_number=2, charge=0, kind="atom",
                mass_amu=4.0026,
            ),
            SpeciesDefinition(
                species_id="H I", element="H", atomic_number=1, charge=0, kind="atom",
                mass_amu=1.0079,
            ),
        ),
        states=(
            ParticleStateSpec(
                state_id="he_lower", species_id="He I", energy_eV=20.96,
                degeneracy=9, source_id="synthetic-v015",
            ),
            ParticleStateSpec(
                state_id="he_upper1", species_id="He I", energy_eV=23.07,
                degeneracy=15, source_id="synthetic-v015",
            ),
            ParticleStateSpec(
                state_id="he_upper2", species_id="He I", energy_eV=23.74,
                degeneracy=15, source_id="synthetic-v015",
            ),
            ParticleStateSpec(
                state_id="h_lower", species_id="H I", energy_eV=10.20,
                degeneracy=8, source_id="synthetic-v015",
            ),
            ParticleStateSpec(
                state_id="h_upper1", species_id="H I", energy_eV=12.09,
                degeneracy=18, source_id="synthetic-v015",
            ),
            ParticleStateSpec(
                state_id="h_upper2", species_id="H I", energy_eV=12.75,
                degeneracy=32, source_id="synthetic-v015",
            ),
        ),
        transitions=(
            RadiativeTransitionSpec(
                transition_id="he_587", species_id="He I",
                upper_state_id="he_upper1", lower_state_id="he_lower",
                wavelength_m=587.6e-9, wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=1.0e7, source_id="synthetic-v015",
            ),
            RadiativeTransitionSpec(
                transition_id="he_447", species_id="He I",
                upper_state_id="he_upper2", lower_state_id="he_lower",
                wavelength_m=447.1e-9, wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=8.0e6, source_id="synthetic-v015",
            ),
            RadiativeTransitionSpec(
                transition_id="h_656", species_id="H I",
                upper_state_id="h_upper1", lower_state_id="h_lower",
                wavelength_m=656.3e-9, wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=4.4e7, source_id="synthetic-v015",
            ),
            RadiativeTransitionSpec(
                transition_id="h_486", species_id="H I",
                upper_state_id="h_upper2", lower_state_id="h_lower",
                wavelength_m=486.1e-9, wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=8.4e6, source_id="synthetic-v015",
            ),
        ),
    )


def _spec(
    catalog: SpeciesCatalogSpec | None = None,
    components: tuple[Any, ...] | None = None,
    *,
    inventory: ParticleInventorySpec | None = None,
) -> ScientificModelSpec:
    catalog = _catalog() if catalog is None else catalog
    components = components or (
        BoltzmannSpeciesPopulationComponent(
            species_id="He I", excitation_temperature_eV=1.2,
            total_upper_column_density_m2=1.0e15,
        ),
        BoltzmannSpeciesPopulationComponent(
            species_id="H I", excitation_temperature_eV=1.0,
            total_upper_column_density_m2=8.0e14,
        ),
    )
    return ScientificModelSpec(
        preset_id="species_general",
        species_composition=SpeciesCompositionSpec(
            species=("He I", "H I"), coupling_regime="independent_superposition",
        ),
        population_model=SpeciesIndependentPopulationSpec(
            components=components, inventory=inventory,
        ),
        radiation_structure=RadiationStructureSpec(
            broadening_mode="manual",
            gaussian_sigma_m=0.05e-9,
            lorentz_hwhm_m=0.0,
            photon_energy_convention="hc_over_tabulated_wavelength",
        ),
        transfer_model=TransferModelSpec(mode="optically_thin"),
        spectral_representation=SpectralRepresentationSpec(
            wavelength_medium=WavelengthMedium.VACUUM,
            source_min_nm=430.0,
            source_max_nm=680.0,
            source_sampling_fwhm_nm=0.1,
        ),
        species_catalog=catalog,
    )


def test_species_contract_is_strict_and_enforces_charge_and_process_balance() -> None:
    catalog = _catalog()
    assert catalog.species_by_id()["He I"].atomic_number == 2
    assert catalog.catalog_sha256().startswith("sha256:")
    with pytest.raises(ValidationError, match="charge"):
        SpeciesDefinition(
            species_id="H I", element="H", atomic_number=1, charge=2, kind="ion",
        )
    with pytest.raises(ValidationError, match="duplicate catalog"):
        SpeciesCatalogSpec(
            catalog_id="dup",
            sources=catalog.sources,
            species=catalog.species,
            states=(catalog.states[0], catalog.states[0]),
        )

    # Generic particle inventory with explicit electron density and charge balance.
    ionic = SpeciesCatalogSpec(
        catalog_id="h-charge",
        sources=(_source(),),
        species=(
            SpeciesDefinition(
                species_id="H I", element="H", atomic_number=1, charge=0, kind="atom",
            ),
            SpeciesDefinition(
                species_id="H II", element="H", atomic_number=1, charge=1, kind="ion",
            ),
        ),
        states=(
            ParticleStateSpec(
                state_id="h1_g", species_id="H I", energy_eV=0.0,
                degeneracy=2, source_id="synthetic-v015",
            ),
            ParticleStateSpec(
                state_id="h2_g", species_id="H II", energy_eV=0.0,
                degeneracy=1, source_id="synthetic-v015",
            ),
        ),
        processes=(
            ProcessStepSpec(
                process_id="ionize", kind="ionization",
                reactants=(ProcessTermSpec(state_id="h1_g"),),
                products=(ProcessTermSpec(state_id="h2_g"),),
                electron_change=1,
                source_id="synthetic-v015",
            ),
        ),
    )
    assert ionic.processes[0].electron_change == 1
    with pytest.raises(ValidationError, match="electron_change"):
        SpeciesCatalogSpec(
            catalog_id="bad-process",
            sources=(_source(),),
            species=ionic.species,
            states=ionic.states,
            processes=(
                ProcessStepSpec(
                    process_id="bad", kind="ionization",
                    reactants=(ProcessTermSpec(state_id="h1_g"),),
                    products=(ProcessTermSpec(state_id="h2_g"),),
                    electron_change=0,
                    source_id="synthetic-v015",
                ),
            ),
        )
    with pytest.raises(ValidationError, match="element conservation"):
        SpeciesCatalogSpec(
            catalog_id="bad-element",
            sources=(_source(),),
            species=(
                SpeciesDefinition(
                    species_id="H I", element="H", atomic_number=1, charge=0, kind="atom",
                ),
                SpeciesDefinition(
                    species_id="He I", element="He", atomic_number=2, charge=0, kind="atom",
                ),
            ),
            states=(
                ParticleStateSpec(
                    state_id="h1_g", species_id="H I", energy_eV=0.0,
                    degeneracy=2, source_id="synthetic-v015",
                ),
                ParticleStateSpec(
                    state_id="he_g", species_id="He I", energy_eV=0.0,
                    degeneracy=1, source_id="synthetic-v015",
                ),
            ),
            processes=(
                ProcessStepSpec(
                    process_id="bad", kind="excitation",
                    reactants=(ProcessTermSpec(state_id="h1_g"),),
                    products=(ProcessTermSpec(state_id="he_g"),),
                    electron_change=0,
                    source_id="synthetic-v015",
                ),
            ),
        )

    balanced = ParticleInventorySpec(
        charge_balance_mode="require_zero_net_charge",
        species_densities=(
            SpeciesDensityEntry(species_id="H I", number_density_m3=1.0e18),
            SpeciesDensityEntry(species_id="H II", number_density_m3=1.0e17),
        ),
        electron_density_m3=1.0e17,
    )
    assert balanced.net_charge_density_m3(ionic.species_by_id()) == pytest.approx(0.0)
    with pytest.raises(ValidationError, match="charge conservation"):
        ScientificModelSpec(
            preset_id="species_general",
            species_composition=SpeciesCompositionSpec(
                species=("H I", "H II"), coupling_regime="independent_superposition",
            ),
            population_model=SpeciesIndependentPopulationSpec(
                components=(
                    BoltzmannSpeciesPopulationComponent(
                        species_id="H I", excitation_temperature_eV=1.0,
                        total_upper_column_density_m2=1.0e14,
                    ),
                    BoltzmannSpeciesPopulationComponent(
                        species_id="H II", excitation_temperature_eV=1.0,
                        total_upper_column_density_m2=1.0e14,
                    ),
                ),
                inventory=balanced.model_copy(update={"electron_density_m3": 2.0e17}),
            ),
            radiation_structure=RadiationStructureSpec(
                broadening_mode="manual", gaussian_sigma_m=0.05e-9,
            ),
            spectral_representation=SpectralRepresentationSpec(
                source_min_nm=430.0, source_max_nm=680.0,
            ),
            species_catalog=ionic,
        )


def test_he_h_generic_forward_runs_through_authoritative_entry_and_prescribes_equivalent(
    tmp_path: Path,
) -> None:
    spec = _spec()
    assert spec.inferred_preset_id() == "species_general"
    assert spec.population_model.kind == "species_independent_population"
    compat = evaluate_scientific_compatibility(spec, None)
    assert compat.compatible, compat.rejection_reasons
    assert resolve_operator_key(spec) == "species_general_independent"

    direct = synthesize_species_independent_spectrum(spec, NumericalSynthesisOptions())
    assert direct.evidence_level == "E3"
    assert direct.synthetic_test_only is True
    assert set(direct.species_spectra) == {"He I", "H I"}
    assert direct.line_counts == {"He I": 2, "H I": 2}
    assert direct.charge_residual_m3 is None
    assert "given_population_not_self_consistent_kinetics" in direct.explicit_limitations
    combined = np.asarray(direct.spectrum.spectral_density)
    species_sum = sum(
        np.asarray(item.spectral_density) for item in direct.species_spectra.values()
    )
    assert np.allclose(combined, species_sum, rtol=1e-12, atol=1e-30)
    wl_nm = np.asarray(direct.spectrum.wavelength_m) * 1e9
    assert np.all(np.isfinite(combined)) and np.all(combined >= 0.0)
    for center_nm in (447.1, 486.1, 587.6, 656.3):
        mask = np.abs(wl_nm - center_nm) < 0.4
        assert mask.any()
        assert float(np.max(combined[mask])) > 0.0

    service = VirtualLabService(ROOT, tmp_path / "runs")
    response = service.synthesize_spec(
        ScientificSynthesisRequest(
            scientific_spec=spec,
            persistence_options=PersistenceOptions(save_artifacts=True),
        )
    )
    assert response.species_mode == "species_general"
    assert response.line_counts == {"He I": 2, "H I": 2}
    assert response.review_status == "simulation_assumption_only"
    assert response.evidence_level == "E3"
    assert response.charge_residual_m3 is None
    assert response.run_id is not None
    assert response.source_identity.physical_state_sha256.startswith("sha256:")
    replay = service.replay_run(response.run_id)
    assert replay.replay_matched is True

    # Prescribed state columns derived from the same Boltzmann normalization reproduce
    # the Boltzmann spectrum through the same operator.
    he_states = [state for state in _catalog().states if state.species_id == "He I"]
    he_upper = [state for state in he_states if state.state_id.startswith("he_upper")]
    rel = boltzmann_population(
        [state.energy_eV for state in he_upper],
        [state.degeneracy for state in he_upper],
        1.2,
    )
    he_columns = tuple(
        StatePopulationEntry(
            state_id=state.state_id,
            column_density_m2=float(1.0e15 * weight),
        )
        for state, weight in zip(he_upper, rel, strict=True)
    )
    h_states = [state for state in _catalog().states if state.species_id == "H I"]
    h_upper = [state for state in h_states if state.state_id.startswith("h_upper")]
    h_rel = boltzmann_population(
        [state.energy_eV for state in h_upper],
        [state.degeneracy for state in h_upper],
        1.0,
    )
    h_columns = tuple(
        StatePopulationEntry(
            state_id=state.state_id,
            column_density_m2=float(8.0e14 * weight),
        )
        for state, weight in zip(h_upper, h_rel, strict=True)
    )
    prescribed = _spec(
        components=(
            PrescribedStatePopulationComponent(species_id="He I", populations=he_columns),
            PrescribedStatePopulationComponent(species_id="H I", populations=h_columns),
        )
    )
    prescribed_result = synthesize_species_independent_spectrum(prescribed)
    assert np.allclose(
        np.asarray(prescribed_result.spectrum.spectral_density),
        combined,
        rtol=1e-10,
        atol=1e-25,
    )
    # Physical state identity must not depend on display window or sampling resolution.
    narrower = ScientificModelSpec.model_validate({
        **spec.model_dump(mode="json"),
        "spectral_representation": {
            "wavelength_medium": "vacuum",
            "source_min_nm": 440.0,
            "source_max_nm": 660.0,
            "source_sampling_fwhm_nm": 0.2,
        },
    })
    assert narrower.active_physical_state_payload() == spec.active_physical_state_payload()
    from arspectwin.simulate.layer_contracts import build_five_part_identity

    id_a = build_five_part_identity(
        spec, source_sha256_by_role={}, code_sha256="sha256:" + "0" * 64,
    )
    id_b = build_five_part_identity(
        narrower, source_sha256_by_role={}, code_sha256="sha256:" + "0" * 64,
    )
    assert id_a.kinetics_state_sha256 == id_b.kinetics_state_sha256
    assert id_a.radiation_model_sha256 == id_b.radiation_model_sha256
    assert id_a.numerical_representation_sha256 != id_b.numerical_representation_sha256


def test_generic_rejects_unsupported_combinations_and_instrument_is_species_independent() -> None:
    with pytest.raises(ValidationError, match="species_catalog"):
        ScientificModelSpec(
            preset_id="species_general",
            species_composition=SpeciesCompositionSpec(
                species=("He I", "H I"), coupling_regime="independent_superposition",
            ),
            population_model=SpeciesIndependentPopulationSpec(
                components=(
                    BoltzmannSpeciesPopulationComponent(
                        species_id="He I", excitation_temperature_eV=1.2,
                        total_upper_column_density_m2=1e15,
                    ),
                    BoltzmannSpeciesPopulationComponent(
                        species_id="H I", excitation_temperature_eV=1.0,
                        total_upper_column_density_m2=8e14,
                    ),
                )
            ),
            radiation_structure=RadiationStructureSpec(
                broadening_mode="manual", gaussian_sigma_m=0.05e-9,
            ),
            spectral_representation=SpectralRepresentationSpec(
                source_min_nm=430.0, source_max_nm=680.0,
            ),
        )
    with pytest.raises(ValidationError, match="line_of_sight_m"):
        ScientificModelSpec.model_validate({
            **_spec().model_dump(mode="json"),
            "transfer_model": {
                "mode": "uniform_slab",
                "self_absorption_mode": "boltzmann_lower_levels",
            },
        })
    # Direct constructor validation for broadening/molecular/continuum rejections.
    with pytest.raises(ValidationError, match="manual"):
        ScientificModelSpec.model_validate({
            **_spec().model_dump(mode="json"),
            "radiation_structure": {
                "broadening_mode": "doppler_gas_temperature", "gas_temperature_K": 500.0,
            },
        })
    with pytest.raises(ValidationError, match="molecular_coupling"):
        ScientificModelSpec.model_validate({
            **_spec().model_dump(mode="json"),
            "radiation_structure": {
                "broadening_mode": "manual",
                "gaussian_sigma_m": 0.05e-9,
                "molecular_coupling": "hund_case_b_spin_summed",
            },
        })

    with pytest.raises(ValidationError, match="species_catalog"):
        scientific_ok = _spec().model_copy(update={
            "species_catalog": None,  # type: ignore[arg-type]
        })
        ScientificModelSpec.model_validate(scientific_ok.model_dump(mode="json"))
    # species_catalog cannot be attached to legacy Boltzmann models (ignored-parameter guard).
    ar_legacy = {
        "preset_id": "ar_i",
        "species_composition": {"species": ["Ar I"]},
        "population_model": {
            "kind": "boltzmann_upper_column",
            "excitation_temperature_eV": 1.0,
            "total_upper_column_density_m2": 1.0e15,
        },
        "radiation_structure": {"broadening_mode": "manual", "gaussian_sigma_m": 0.05e-9},
        "spectral_representation": {"source_min_nm": 430.0, "source_max_nm": 680.0},
        "species_catalog": _catalog().model_dump(mode="json"),
    }
    with pytest.raises(ValidationError, match="species_catalog is only valid"):
        ScientificModelSpec.model_validate(ar_legacy)
    # species_general does not masquerade as a legacy flat workbench request.
    from fastapi.testclient import TestClient

    from backend.main import app
    from backend.virtual_lab import VirtualPhysicsRequest

    with pytest.raises(ValueError, match="requires a full ScientificModelSpec"):
        VirtualPhysicsRequest(species_mode="species_general").resolve_scientific_spec()
    client = TestClient(app)
    legacy_http = client.post(
        "/api/scene-lab/virtual/synthesize",
        json={"species_mode": "species_general"},
    )
    assert legacy_http.status_code == 422
    compat_http = client.post(
        "/api/scene-lab/virtual/check-compatibility",
        json={"physics": {"species_mode": "species_general"}, "instrument_enabled": False},
    )
    assert compat_http.status_code == 422
    observe_http = client.post(
        "/api/scene-lab/virtual/observe",
        json={"physics": {"species_mode": "species_general"}, "instrument_enabled": False},
    )
    assert observe_http.status_code == 422
    # Mixed medium transitions and invalid process charge direction are rejected.
    mixed_media = _catalog().model_dump(mode="json")
    mixed_media["transitions"][0]["wavelength_medium"] = "air"
    with pytest.raises(ValidationError, match="one wavelength medium"):
        SpeciesCatalogSpec.model_validate(mixed_media)
    with pytest.raises(ValidationError, match="charge conservation"):
        SpeciesCatalogSpec(
            catalog_id="bad-charge-direction",
            sources=(_source(),),
            species=(
                SpeciesDefinition(
                    species_id="H I", element="H", atomic_number=1, charge=0, kind="atom",
                ),
                SpeciesDefinition(
                    species_id="H II", element="H", atomic_number=1, charge=1, kind="ion",
                ),
            ),
            states=(
                ParticleStateSpec(
                    state_id="h1_g", species_id="H I", energy_eV=0.0,
                    degeneracy=2, source_id="synthetic-v015",
                ),
                ParticleStateSpec(
                    state_id="h2_g", species_id="H II", energy_eV=0.0,
                    degeneracy=1, source_id="synthetic-v015",
                ),
            ),
            processes=(
                ProcessStepSpec(
                    process_id="bad_recombine", kind="recombination",
                    reactants=(ProcessTermSpec(state_id="h1_g"),),
                    products=(ProcessTermSpec(state_id="h2_g"),),
                    electron_change=-1,
                    source_id="synthetic-v015",
                ),
            ),
        )
    # Preflight accepts an explicit source grid budget and Lorentz-only manual width.
    grid_spec = NumericalSynthesisOptions(source_grid_points=1201)
    assert evaluate_scientific_compatibility(_spec(), None, numerical_options=grid_spec).compatible
    lorentz_spec = ScientificModelSpec.model_validate({
        **_spec().model_dump(mode="json"),
        "radiation_structure": {
            "broadening_mode": "manual",
            "gaussian_sigma_m": 0.0,
            "lorentz_hwhm_m": 0.05e-9,
            "photon_energy_convention": "hc_over_tabulated_wavelength",
        },
    })
    assert evaluate_scientific_compatibility(lorentz_spec, None).compatible
    # Real/non-synthetic catalog entries cannot bypass the data admission boundary.
    real_source = ScientificSourceSpec(
        source_id="synthetic-v015",
        source_version="1",
        access_date=date(2026, 12, 21),
        source_hash="sha256:" + "a" * 64,
        license_status="unknown",
        synthetic_fixture=False,
    )
    real_catalog = SpeciesCatalogSpec.model_validate({
        **_catalog().model_dump(mode="json"),
        "sources": [real_source.model_dump(mode="json")],
    })
    with pytest.raises(ValueError, match="approved data admission"):
        synthesize_species_independent_spectrum(_spec(catalog=real_catalog))

    result = synthesize_species_independent_spectrum(_spec())
    presets = builtin_virtual_instrument_presets()
    ideal = next(p for p in presets if p.kind == "ideal_spectrum")
    ideal_cfg = VirtualInstrumentConfig.model_validate({
        **ideal.model_dump(), "band_min_nm": 445.0, "band_max_nm": 660.0,
    })
    ideal_result = observe_steady_spectrum_with_virtual_instrument(
        result.spectrum, ideal_cfg,
    )
    assert ideal_result.output_capability == "ideal_physical_only"
    array = next(p for p in presets if p.kind == "array_spectrometer")
    array_cfg = VirtualInstrumentConfig.model_validate({
        **array.model_dump(),
        "band_min_nm": 445.0,
        "band_max_nm": 660.0,
        "ilsf_fwhm_nm": TrackedParameter(value=0.15, unit="nm", source="user_defined"),
    })
    array_result = observe_steady_spectrum_with_virtual_instrument(
        result.spectrum, array_cfg,
    )
    assert array_result.output_capability != "ideal_physical_only"
    assert np.all(np.isfinite(array_result.expected_observation))
    assert array_result.expected_observation.shape == array_result.observation_axis_m.shape
    # Same instrument can observe a single-species spectrum without species branching.
    he_only = _spec(
        components=(
            BoltzmannSpeciesPopulationComponent(
                species_id="He I", excitation_temperature_eV=1.2,
                total_upper_column_density_m2=1.0e15,
            ),
            PrescribedStatePopulationComponent(
                species_id="H I",
                populations=(StatePopulationEntry(state_id="h_upper1", column_density_m2=0.0),),
            ),
        )
    )
    he_result = synthesize_species_independent_spectrum(he_only)
    he_obs = observe_steady_spectrum_with_virtual_instrument(he_result.spectrum, array_cfg)
    assert np.all(np.isfinite(he_obs.expected_observation))
    assert not np.allclose(
        he_obs.expected_observation, array_result.expected_observation,
    )


def test_coupled_cr_dataset_maps_to_unified_species_catalog_without_gate_bypass() -> None:
    dataset = build_synthetic_coupled_cr_dataset()
    catalog = kinetic_dataset_to_species_catalog(
        dataset,
        catalog_id="coupled-cr-synthetic-v015",
        process_ids=("up1", "up2"),
        transition_ids=("line1", "line2"),
    )
    assert catalog.catalog_id == "coupled-cr-synthetic-v015"
    assert tuple(item.species_id for item in catalog.species) == ("He I",)
    assert len(catalog.states) == 3
    assert len(catalog.transitions) == 2
    assert tuple(item.process_id for item in catalog.processes) == ("up1", "up2")
    assert all(item.electron_change == 0 for item in catalog.processes)
    assert "synthetic_fixture_only_E3" in catalog.explicit_limitations
    assert (
        "given_process_network_not_claimed_as_real_kinetic_dataset_validation"
        in catalog.explicit_limitations
    )
    assert "kinetic_rate_tables_units_applicability_not_migrated_to_catalog" in (
        catalog.explicit_limitations
    )
    with pytest.raises(ValueError, match="selected process_ids exceed"):
        kinetic_dataset_to_species_catalog(
            dataset, catalog_id="bad", process_ids=("missing",),
        )
    # Raw external datasets are rejected; only AdmittedKinetics may cross the gate.
    external_like = dataset.model_copy(update={"origin": "external"})
    with pytest.raises(ValueError, match="AdmittedKinetics"):
        kinetic_dataset_to_species_catalog(external_like, catalog_id="external-mapped")
