"""V09.1-B verification: ScientificModelSpec authority, preset separation, and migration parity."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from arspectwin.instrument.virtual_twin import VirtualInstrumentConfig
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.capability_registry import evaluate_scientific_compatibility
from arspectwin.simulate.layer_contracts import build_five_part_identity
from arspectwin.simulate.scientific_spec import (
    PRESET_TEMPLATE_DESCRIPTORS,
    BoltzmannUpperColumnPopulationSpec,
    NumericalSynthesisOptions,
    PersistenceOptions,
    RadiationStructureSpec,
    ReducedCRSteadyPopulationSpec,
    ScientificModelSpec,
    ScientificSynthesisRequest,
    SpeciesCompositionSpec,
    SpectralRepresentationSpec,
    TabulatedEEDFSpec,
    TransferModelSpec,
    build_preset_scientific_spec,
)
from backend.m2_eedf_rates import M2EEDFCRRequest
from backend.main import create_app
from backend.virtual_lab import (
    ArN2SourceConditions,
    M2MaxwellianSourceConditions,
    ScientificObservationRequest,
    VirtualLabService,
    VirtualObserveRequest,
    VirtualPhysicsRequest,
    VirtualTransientConditions,
    VirtualTransientDrive,
    migrate_legacy_virtual_observe_request,
    migrate_legacy_virtual_physics_request,
)

ROOT = Path(__file__).resolve().parents[1]


def _default_eedf_grid() -> tuple[tuple[float, ...], tuple[float, ...]]:
    energies = np.linspace(0.0, 25.0, 120)
    te = 2.0
    raw = np.sqrt(energies) * np.exp(-1.5 * energies / te)
    pdf = raw / np.trapezoid(raw, energies)
    return tuple(float(x) for x in energies), tuple(float(y) for y in pdf)


def test_preset_templates_are_independent_of_scientific_model_spec() -> None:
    """Every registered PresetTemplateId yields a valid, compatible ScientificModelSpec."""
    assert len(PRESET_TEMPLATE_DESCRIPTORS) == 13
    seen_ids = set()
    for desc in PRESET_TEMPLATE_DESCRIPTORS:
        seen_ids.add(desc.template_id)
        spec = build_preset_scientific_spec(desc.template_id)
        assert isinstance(spec, ScientificModelSpec)
        assert spec.inferred_preset_id() == desc.preset_id
        compat = evaluate_scientific_compatibility(spec, None)
        assert compat.compatible, (desc.template_id, compat.rejection_reasons)

    # Mutating a preset-generated spec produces a distinct scientific identity
    base = build_preset_scientific_spec("ar_i")
    mutated = base.model_copy(
        update={
            "population_model": base.population_model.model_copy(
                update={"excitation_temperature_eV": 1.65},
            )
        }
    )
    id_base = build_five_part_identity(base, source_sha256_by_role={}, code_sha256="sha256:test")
    id_mut = build_five_part_identity(mutated, source_sha256_by_role={}, code_sha256="sha256:test")
    assert id_base.kinetics_state_sha256 != id_mut.kinetics_state_sha256
    assert id_base.numerical_representation_sha256 == id_mut.numerical_representation_sha256


@pytest.mark.local_raw_data
def test_broadband_dcms_and_hipims_presets_execute_via_scientific_spec(tmp_path: Path) -> None:
    """DCMS/HiPIMS A1+A2+A3 broadband physics run natively through ScientificModelSpec."""
    svc = VirtualLabService(ROOT, tmp_path)
    for template_id in ("ar_discharge_dcms", "ar_discharge_hipims"):
        spec = build_preset_scientific_spec(template_id)
        # Narrow window for fast unit test execution while preserving A1/A2/A3 physics
        narrow_spec = spec.model_copy(
            update={
                "spectral_representation": spec.spectral_representation.model_copy(
                    update={"source_min_nm": 750.0, "source_max_nm": 815.0}
                )
            }
        )
        res = svc.synthesize_spec(
            ScientificSynthesisRequest(
                scientific_spec=narrow_spec,
                persistence_options=PersistenceOptions(save_artifacts=True),
            )
        )
        assert res.wavelength_medium == "air"
        assert res.broadband_summary is not None
        assert res.broadband_summary.broadening_mode == "physical_plasma"
        assert res.broadband_summary.include_continuum is True
        assert res.broadband_summary.continuum_total_W_m2_sr > 0.0
        assert res.run_id is not None
        replay = svc.replay_run(res.run_id)
        assert replay.replay_matched is True
        assert replay.five_part_identity_matched is True


@pytest.mark.local_raw_data
def test_air_medium_broadband_synthesis_via_scientific_spec(tmp_path: Path) -> None:
    """ScientificModelSpec supports AIR medium synthesis without separate broadband service."""
    svc = VirtualLabService(ROOT, tmp_path)
    base = build_preset_scientific_spec("ar_discharge_dcms")
    air_spec = base.model_copy(
        update={
            "spectral_representation": SpectralRepresentationSpec(
                wavelength_medium=WavelengthMedium.AIR,
                source_min_nm=750.0,
                source_max_nm=775.0,
                source_sampling_fwhm_nm=0.10,
            ),
        }
    )
    res = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=air_spec))
    assert res.wavelength_medium == "air"
    assert res.line_counts["Ar I"] > 0
    assert res.broadband_summary is not None
    assert res.broadband_summary.max_stark_hwhm_pm > 0.0

    # Ideal observation without instrument respects AIR medium
    obs = svc.observe_spec(
        ScientificObservationRequest(
            physics_cache_id=res.physics_cache_id,
            instrument_enabled=False,
        )
    )
    assert obs.kinetics_recomputed is False
    assert obs.wavelength_medium == "air"


@pytest.mark.local_raw_data
def test_tabulated_eedf_description_invariance_and_unreviewed_status(tmp_path: Path) -> None:
    """TabulatedEEDFSpec description is metadata-only and does not perturb kinetics identity."""
    energies, pdf = _default_eedf_grid()
    base = build_preset_scientific_spec("m2_eedf")
    pop_a = ReducedCRSteadyPopulationSpec(
        eedf_model="tabulated_eedf",
        electron_density_m3=1e17,
        neutral_argon_density_m3=1e21,
        line_of_sight_m=0.05,
        energy_gap_convention="atomic_gap",
        review_status="unreviewed",
        eedf_distribution=TabulatedEEDFSpec(
            energy_eV=energies,
            probability_per_eV=pdf,
            omitted_probability=0.0,
            description="Run A label",
        ),
    )
    pop_b = pop_a.model_copy(
        update={
            "eedf_distribution": pop_a.eedf_distribution.model_copy(  # type: ignore[union-attr]
                update={"description": "Run B label — different prose"}
            )
        }
    )
    spec_a = base.model_copy(update={"population_model": pop_a})
    spec_b = base.model_copy(update={"population_model": pop_b})

    id_a = build_five_part_identity(spec_a, source_sha256_by_role={}, code_sha256="sha256:x")
    id_b = build_five_part_identity(spec_b, source_sha256_by_role={}, code_sha256="sha256:x")
    assert id_a.kinetics_state_sha256 == id_b.kinetics_state_sha256

    svc = VirtualLabService(ROOT, tmp_path)
    res_a = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=spec_a))
    res_b = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=spec_b))
    assert res_a.review_status == "unreviewed"
    assert res_a.spectrum_sha256 == res_b.spectrum_sha256
    assert res_a.kinetics_diagnostics is not None
    assert res_a.kinetics_diagnostics.model == "tabulated_eedf"
    assert res_a.kinetics_diagnostics.state_count == 15


def test_scientific_compatibility_rejects_inconsistent_combinations() -> None:
    """Capability registry rejects invalid transfer/radiation/population combinations."""
    # boltzmann_lower_levels requires boltzmann_neutral_gas
    upper_col = ScientificModelSpec(
        species_composition=SpeciesCompositionSpec(species=("Ar I",)),
        population_model=BoltzmannUpperColumnPopulationSpec(
            excitation_temperature_eV=1.2,
            total_upper_column_density_m2=1e16,
        ),
        radiation_structure=RadiationStructureSpec(
            broadening_mode="doppler_gas_temperature",
            gas_temperature_K=400.0,
        ),
        transfer_model=TransferModelSpec(
            mode="uniform_slab",
            self_absorption_mode="boltzmann_lower_levels",
            line_of_sight_m=0.05,
        ),
        spectral_representation=SpectralRepresentationSpec(
            source_min_nm=740.0, source_max_nm=820.0, source_sampling_fwhm_nm=0.08,
        ),
    )
    res_transfer = evaluate_scientific_compatibility(upper_col, None)
    assert not res_transfer.compatible
    assert any("boltzmann_neutral_gas" in reason for reason in res_transfer.rejection_reasons)

    # include_continuum is invalid on N2 SPS
    n2_spec = build_preset_scientific_spec("n2_sps")
    bad_n2 = n2_spec.model_copy(
        update={
            "radiation_structure": n2_spec.radiation_structure.model_copy(
                update={"include_continuum": True}
            )
        }
    )
    res_cont = evaluate_scientific_compatibility(bad_n2, None)
    assert not res_cont.compatible
    assert any("连续谱" in reason for reason in res_cont.rejection_reasons)

    # explicit_4s_metastable_override is restricted to AIR broadband NIST table
    dcms = build_preset_scientific_spec("ar_discharge_dcms")
    vac_dcms = dcms.model_copy(
        update={
            "spectral_representation": dcms.spectral_representation.model_copy(
                update={"wavelength_medium": WavelengthMedium.VACUUM}
            )
        }
    )
    res_vac_4s = evaluate_scientific_compatibility(vac_dcms, None)
    assert not res_vac_4s.compatible
    assert any(
        "explicit_4s_metastable_override" in reason for reason in res_vac_4s.rejection_reasons
    )


@pytest.mark.parametrize(
    "legacy_req",
    [
        pytest.param(
            VirtualPhysicsRequest(
                species_mode="ar_i", source_min_nm=745.0, source_max_nm=765.0,
                excitation_temperature_eV=1.1, gas_temperature_K=420.0,
            ),
            marks=pytest.mark.local_raw_data,
        ),
        pytest.param(
            VirtualPhysicsRequest(
                species_mode="ar_i_ar_ii", source_min_nm=430.0, source_max_nm=465.0,
                population_mode="boltzmann_neutral_gas",
                ar_ii_to_ar_i_density_ratio=0.08, ar_ii_excitation_temperature_eV=1.9,
            ),
            marks=pytest.mark.local_raw_data,
        ),
        VirtualPhysicsRequest(
            species_mode="n2_sps", source_min_nm=334.0, source_max_nm=340.0,
            n2_rotational_temperature_K=680.0, n2_upper_v0_column_density_m2=2e14,
            n2_gaussian_sigma_nm=0.015,
        ),
        VirtualPhysicsRequest(
            species_mode="n2_triplet", source_min_nm=334.0, source_max_nm=340.0,
            n2_rotational_temperature_K=680.0, n2_upper_v0_column_density_m2=2e14,
            n2_gaussian_sigma_nm=0.025,
        ),
        VirtualPhysicsRequest(
            species_mode="ar_n2", source_min_nm=335.0, source_max_nm=358.0,
            ar_n2=ArN2SourceConditions(
                n2_rotational_temperature_K=650.0,
                n2_upper_v0_column_density_m2=1.5e14,
                ar_blend_population_m3=2e16,
                ar_isolated_population_m3=1e16,
            ),
        ),
        pytest.param(
            VirtualPhysicsRequest(
                species_mode="m2_cr", source_min_nm=745.0, source_max_nm=815.0,
                maxwellian=M2MaxwellianSourceConditions(
                    electron_temperature_eV=2.2,
                    electron_density_m3=1e17,
                    neutral_argon_density_m3=1e21,
                ),
            ),
            marks=pytest.mark.local_raw_data,
        ),
    ],
)
def test_lossless_migration_equivalence_across_models(
    tmp_path: Path, legacy_req: VirtualPhysicsRequest,
) -> None:
    """Legacy VirtualPhysicsRequest and migrated ScientificSynthesisRequest are bit-identical."""
    svc = VirtualLabService(ROOT, tmp_path)
    migrated = migrate_legacy_virtual_physics_request(legacy_req)
    res_legacy = svc.synthesize(legacy_req)
    res_spec = svc.synthesize_spec(migrated)

    assert res_legacy.spectrum_sha256 == res_spec.spectrum_sha256
    assert res_legacy.species_mode == res_spec.species_mode
    assert res_legacy.line_counts == res_spec.line_counts
    assert res_legacy.five_part_identity == res_spec.five_part_identity


@pytest.mark.local_raw_data
def test_lossless_migration_equivalence_eedf_and_transient(tmp_path: Path) -> None:
    """Verify bit-identical migration parity for m2_eedf and transient_ar_i."""
    svc = VirtualLabService(ROOT, tmp_path)
    energies, pdf = _default_eedf_grid()
    legacy_eedf = VirtualPhysicsRequest(
        species_mode="m2_eedf",
        source_min_nm=745.0,
        source_max_nm=815.0,
        eedf=M2EEDFCRRequest(
            energy_eV=list(energies),
            probability_per_eV=list(pdf),
            omitted_probability=0.0,
            description="Synthetic Maxwellian-like EEDF test",
            energy_gap_convention="atomic_gap",
            electron_density_m3=1e17,
            neutral_argon_density_m3=1e21,
            beta_1s4=0.05,
            beta_1s2=0.10,
        ),
    )
    res_l = svc.synthesize(legacy_eedf)
    res_s = svc.synthesize_spec(migrate_legacy_virtual_physics_request(legacy_eedf))
    assert res_l.spectrum_sha256 == res_s.spectrum_sha256
    assert res_l.five_part_identity == res_s.five_part_identity

    legacy_trans = VirtualPhysicsRequest(
        species_mode="transient_ar_i",
        source_min_nm=748.0,
        source_max_nm=753.0,
        transient=VirtualTransientConditions(
            drive=VirtualTransientDrive(
                time_s=(0.0, 2e-6, 10e-6, 30e-6),
                electron_temperature_eV=(1.0, 3.0, 2.5, 1.2),
                electron_density_m3=(1e15, 2e18, 1.5e18, 2e16),
                neutral_argon_density_m3=1e21,
                line_of_sight_m=0.05,
            )
        ),
    )
    tr_l = svc.synthesize(legacy_trans)
    tr_s = svc.synthesize_spec(migrate_legacy_virtual_physics_request(legacy_trans))
    assert tr_l.spectrum_sha256 == tr_s.spectrum_sha256
    assert tr_l.five_part_identity == tr_s.five_part_identity
    assert tr_l.transient_source is not None and tr_s.transient_source is not None
    assert tr_l.transient_source.trajectory_sha256 == tr_s.transient_source.trajectory_sha256


@pytest.mark.local_raw_data
def test_authoritative_spec_http_endpoints_and_observation_replay(tmp_path: Path) -> None:
    """End-to-end REST test for /preset-spec and /spec/{check-compatibility,synthesize,observe}."""
    app = create_app()
    client = TestClient(app)

    # 1. Preset template endpoint
    preset_resp = client.get("/api/scene-lab/virtual/preset-spec/ar_i")
    assert preset_resp.status_code == 200
    spec_dict = preset_resp.json()
    spec_dict["spectral_representation"]["source_min_nm"] = 745.0
    spec_dict["spectral_representation"]["source_max_nm"] = 770.0

    # 2. Pre-flight compatibility check
    compat_resp = client.post(
        "/api/scene-lab/virtual/spec/check-compatibility",
        json={"scientific_spec": spec_dict, "instrument_enabled": False},
    )
    assert compat_resp.status_code == 200
    assert compat_resp.json()["compatible"] is True

    # 3. Authoritative synthesis
    synth_resp = client.post(
        "/api/scene-lab/virtual/spec/synthesize",
        json={
            "scientific_spec": spec_dict,
            "numerical_options": {"source_sampling_fwhm_nm": 0.08},
            "persistence_options": {"save_artifacts": False},
        },
    )
    assert synth_resp.status_code == 200
    synth_data = synth_resp.json()
    cache_id = synth_data["physics_cache_id"]
    assert synth_data["wavelength_medium"] == "vacuum"

    # 4. Cached observation with instrument
    inst = VirtualInstrumentConfig(
        config_id="test-array-v091",
        label="Test Array",
        mode="ideal",
        kind="array_spectrometer",
        wavelength_medium=WavelengthMedium.VACUUM,
        band_min_nm=748.0,
        band_max_nm=766.0,
        n_channels=128,
    )
    obs_resp = client.post(
        "/api/scene-lab/virtual/spec/observe",
        json={
            "physics_cache_id": cache_id,
            "require_cached": True,
            "instrument_enabled": True,
            "instrument": inst.model_dump(mode="json"),
        },
    )
    assert obs_resp.status_code == 200
    obs_data = obs_resp.json()
    assert obs_data["kinetics_recomputed"] is False
    assert obs_data["spectrum_sha256"] == synth_data["spectrum_sha256"]

    # 5. Service-level archive + cold replay for ScientificObservationRequest
    svc = VirtualLabService(ROOT, tmp_path)
    spec_obj = ScientificModelSpec.model_validate(spec_dict)
    saved_obs = svc.observe_spec(
        ScientificObservationRequest(
            scientific_spec=spec_obj,
            numerical_options=NumericalSynthesisOptions(source_sampling_fwhm_nm=0.08),
            instrument_enabled=True,
            instrument=inst,
            persistence_options=PersistenceOptions(save_artifacts=True),
        )
    )
    assert saved_obs.run_id is not None
    replay_obs = svc.replay_run(saved_obs.run_id)
    assert replay_obs.replay_matched is True
    assert replay_obs.five_part_identity_matched is True
    assert replay_obs.archived_observation_sha256 == saved_obs.observation_sha256

    # 6. Legacy observe migration helper produces matching observation SHA
    legacy_obs = VirtualObserveRequest(
        physics=VirtualPhysicsRequest(
            species_mode="ar_i", source_min_nm=745.0, source_max_nm=770.0,
            source_sampling_fwhm_nm=0.08,
        ),
        instrument_enabled=True,
        instrument=inst,
    )
    obs_legacy = svc.observe(legacy_obs)
    obs_migrated = svc.observe_spec(migrate_legacy_virtual_observe_request(legacy_obs))
    assert obs_legacy.observation_sha256 == obs_migrated.observation_sha256


def test_authoritative_spec_http_endpoints_n2_sps_ci_safe(tmp_path: Path) -> None:
    """CI-safe (no local_raw_data) HTTP verification for /spec/{synthesize,observe} & replay."""
    client = TestClient(create_app())
    preset_resp = client.get("/api/scene-lab/virtual/preset-spec/n2_sps")
    assert preset_resp.status_code == 200
    spec_dict = preset_resp.json()
    spec_dict["spectral_representation"]["source_min_nm"] = 334.0
    spec_dict["spectral_representation"]["source_max_nm"] = 340.0

    synth_resp = client.post(
        "/api/scene-lab/virtual/spec/synthesize",
        json={"scientific_spec": spec_dict},
    )
    assert synth_resp.status_code == 200, synth_resp.text
    synth_data = synth_resp.json()

    inst = VirtualInstrumentConfig(
        config_id="ci-n2-array",
        label="CI N2 Array",
        mode="ideal",
        kind="array_spectrometer",
        wavelength_medium=WavelengthMedium.VACUUM,
        band_min_nm=335.0,
        band_max_nm=339.0,
        n_channels=64,
    )
    obs_resp = client.post(
        "/api/scene-lab/virtual/spec/observe",
        json={
            "physics_cache_id": synth_data["physics_cache_id"],
            "require_cached": True,
            "instrument_enabled": True,
            "instrument": inst.model_dump(mode="json"),
        },
    )
    assert obs_resp.status_code == 200, obs_resp.text
    obs_data = obs_resp.json()
    assert obs_data["kinetics_recomputed"] is False
    assert obs_data["spectrum_sha256"] == synth_data["spectrum_sha256"]

    svc = VirtualLabService(ROOT, tmp_path)
    saved = svc.observe_spec(
        ScientificObservationRequest(
            scientific_spec=ScientificModelSpec.model_validate(spec_dict),
            instrument_enabled=True,
            instrument=inst,
            persistence_options=PersistenceOptions(save_artifacts=True),
        )
    )
    assert saved.run_id is not None
    assert svc.replay_run(saved.run_id).replay_matched is True
