"""V0.8-R3 acceptance tests (G-R3): SourceSynthesisSpec, 5-part identity, and 5-domain ledger."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.layer_contracts import (
    build_five_part_identity,
    build_spectral_domain_ledger,
)
from arspectwin.simulate.scene import (
    SceneCapabilities,
    SceneSource,
    SceneSpec,
    SourceSynthesisSpec,
)
from backend.m2_eedf_rates import M2EEDFCRRequest
from backend.main import app
from backend.transient_molecular_workbench import ArN2SourceConditions
from backend.virtual_lab import (
    VirtualLabService,
    VirtualPhysicsRequest,
    _CachedPhysicsEntry,
    _five_part_for_entry,
)


def test_r3_source_synthesis_spec_has_no_instrument_observation_field() -> None:
    """Verify A02: pure source synthesis contract does not require an instrument mode."""
    spec = SourceSynthesisSpec(
        run_id="0123456789ab",
        sources=(SceneSource(role="atomic:Ar I:test", sha256="a" * 64),),
        wavelength_medium=WavelengthMedium.VACUUM,
        transfer="optically_thin",
        evidence="simulation_assumption_only",
    )
    assert not hasattr(spec, "observation")
    assert "observation" not in spec.model_dump()

    # Legacy SceneSpec remains a compatible subclass requiring observation
    obs_spec = SceneSpec(
        run_id="0123456789ab",
        sources=(SceneSource(role="atomic:Ar I:test", sha256="a" * 64),),
        wavelength_medium=WavelengthMedium.VACUUM,
        transfer="optically_thin",
        observation="array_expected_counts",
        evidence="simulation_assumption_only",
    )
    assert isinstance(obs_spec, SourceSynthesisSpec)
    assert obs_spec.observation == "array_expected_counts"


def test_r3_scene_capabilities_supports_molecular_and_transient_metadata() -> None:
    cap_tr = SceneCapabilities(
        population_model="transient_maxwellian_cr",
        population_scope="reduced_network",
        supports_transient=True,
    )
    assert cap_tr.supports_transient is True
    cap_mol = SceneCapabilities(
        population_model="molecular_rotational_boltzmann",
        population_scope="rotational_manifold",
        supports_molecular=True,
    )
    assert cap_mol.supports_molecular is True


def test_r3_five_part_identity_separates_physics_from_numerical_sampling() -> None:
    req_coarse = VirtualPhysicsRequest(
        species_mode="n2_sps",
        source_min_nm=330.0,
        source_max_nm=342.0,
        source_sampling_fwhm_nm=0.05,
        n2_rotational_temperature_K=650.0,
    )
    req_fine = VirtualPhysicsRequest(
        species_mode="n2_sps",
        source_min_nm=330.0,
        source_max_nm=342.0,
        source_sampling_fwhm_nm=0.01,
        n2_rotational_temperature_K=650.0,
    )
    req_hot = VirtualPhysicsRequest(
        species_mode="n2_sps",
        source_min_nm=330.0,
        source_max_nm=342.0,
        source_sampling_fwhm_nm=0.05,
        n2_rotational_temperature_K=750.0,
    )
    src = {"n2_sps_catalog": "sha256:" + "b" * 64}
    id_coarse = build_five_part_identity(
        req_coarse.resolve_scientific_spec(), source_sha256_by_role=src, code_sha256="sha256:code"
    )
    id_fine = build_five_part_identity(
        req_fine.resolve_scientific_spec(), source_sha256_by_role=src, code_sha256="sha256:code"
    )
    id_hot = build_five_part_identity(
        req_hot.resolve_scientific_spec(), source_sha256_by_role=src, code_sha256="sha256:code"
    )

    # Refining numerical grid changes ONLY numerical_representation_sha256!
    assert id_coarse.state_space_sha256 == id_fine.state_space_sha256
    assert id_coarse.kinetics_state_sha256 == id_fine.kinetics_state_sha256
    assert id_coarse.radiation_model_sha256 == id_fine.radiation_model_sha256
    assert id_coarse.numerical_representation_sha256 != id_fine.numerical_representation_sha256
    assert id_coarse.instrument_observation_sha256 is None

    # Changing rotational temperature changes kinetics_state_sha256 while preserving state_space
    assert id_coarse.state_space_sha256 == id_hot.state_space_sha256
    assert id_coarse.kinetics_state_sha256 != id_hot.kinetics_state_sha256


def test_r3_spectral_domain_ledger_flags_expanded_integration_domain() -> None:
    spec = VirtualPhysicsRequest(
        species_mode="n2_sps", source_min_nm=333.0, source_max_nm=341.0
    ).resolve_scientific_spec()
    ledger = build_spectral_domain_ledger(
        spec,
        physical_integration_nm=(331.0, 343.0),
        detector_axis_nm=(334.0, 340.0),
    )
    assert ledger.requested_output_nm == (333.0, 341.0)
    assert ledger.physical_integration_nm == (331.0, 343.0)
    assert ledger.detector_coverage_nm == (334.0, 340.0)
    assert ledger.integration_domain_expanded is True


def test_r3_virtual_lab_exposes_five_part_identity_domain_ledger_and_photon_convention(
    tmp_path: Path, monkeypatch
) -> None:
    svc = VirtualLabService(Path(__file__).resolve().parents[1], tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)

    r_syn = client.post(
        "/api/scene-lab/virtual/synthesize",
        json={"species_mode": "n2_sps", "source_min_nm": 333.0, "source_max_nm": 342.0},
    )
    assert r_syn.status_code == 200, r_syn.text
    syn = r_syn.json()
    assert syn["photon_energy_convention"] == "level_energy_difference"
    assert syn["five_part_identity"]["instrument_observation_sha256"] is None
    assert syn["domain_ledger"]["requested_output_nm"] == [333.0, 342.0]
    assert syn["domain_ledger"]["detector_coverage_nm"] is None

    presets = client.get("/api/scene-lab/virtual/presets").json()["builtin_presets"]
    arr = next(p for p in presets if p["config_id"] == "array-standard-v08")
    r_obs = client.post(
        "/api/scene-lab/virtual/observe",
        json={
            "physics_cache_id": syn["physics_cache_id"],
            "instrument_enabled": True,
            "instrument": {**arr, "band_min_nm": 334.0, "band_max_nm": 340.0},
        },
    )
    assert r_obs.status_code == 200, r_obs.text
    obs = r_obs.json()
    assert obs["five_part_identity"]["instrument_observation_sha256"] == obs["observation_sha256"]
    assert obs["five_part_identity"]["kinetics_state_sha256"] == (
        syn["five_part_identity"]["kinetics_state_sha256"]
    )
    assert obs["domain_ledger"]["detector_coverage_nm"] is not None


@pytest.mark.local_reports
@pytest.mark.local_raw_data
def test_r3_transient_observation_records_expanded_physical_integration_domain(
    tmp_path: Path, monkeypatch
) -> None:
    svc = VirtualLabService(Path(__file__).resolve().parents[1], tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)
    presets = client.get("/api/scene-lab/virtual/presets").json()
    if not presets["m2_available"]:
        pytest.skip("local M2 source tables unavailable")

    physics = {
        "species_mode": "transient_ar_i",
        "source_min_nm": 748.0,
        "source_max_nm": 754.0,
        "transient": {
            "drive": {
                "time_s": [0.0, 10e-6, 18e-6, 35e-6, 80e-6],
                "electron_temperature_eV": [1.0, 1.0, 3.8, 1.0, 1.0],
                "electron_density_m3": [1e14, 1e14, 5e17, 5e14, 1e14],
                "neutral_argon_density_m3": 1e21,
                "line_of_sight_m": 0.05,
            }
        },
    }
    iccd = next(p for p in presets["builtin_presets"] if p["config_id"] == "iccd-gated-v08")
    r_obs = client.post(
        "/api/scene-lab/virtual/observe",
        json={"physics": physics, "instrument_enabled": True, "instrument": iccd},
    )
    assert r_obs.status_code == 200, r_obs.text
    data = r_obs.json()
    assert data["photon_energy_convention"] == "hc_over_tabulated_wavelength"
    ledger = data["domain_ledger"]
    assert ledger["integration_domain_expanded"] is True
    assert ledger["physical_integration_nm"][0] < ledger["requested_output_nm"][0]
    assert ledger["physical_integration_nm"][1] > ledger["requested_output_nm"][1]


def test_r3_five_part_identity_distinguishes_ar_n2_sigma_and_eedf_shape() -> None:
    """REQ-2: FivePartRunIdentity must separate distinct ar_n2 sigmas and EEDF distributions."""
    ar_n2_cond = ArN2SourceConditions(
        ar_blend_population_m3=1.0e14,
        ar_isolated_population_m3=2.0e14,
        n2_rotational_temperature_K=650.0,
        n2_upper_v0_column_density_m2=2.0e14,
    )
    r_n2_a = VirtualPhysicsRequest(
        species_mode="ar_n2",
        source_min_nm=332.0,
        source_max_nm=383.0,
        ar_n2=ar_n2_cond,
        ar_n2_gaussian_sigma_nm=0.010,
    )
    r_n2_b = VirtualPhysicsRequest(
        species_mode="ar_n2",
        source_min_nm=332.0,
        source_max_nm=383.0,
        ar_n2=ar_n2_cond,
        ar_n2_gaussian_sigma_nm=0.025,
    )
    id_a = build_five_part_identity(
        r_n2_a.resolve_scientific_spec(),
        source_sha256_by_role={"n2": "sha256:a"},
        code_sha256="sha256:code",
    )
    id_b = build_five_part_identity(
        r_n2_b.resolve_scientific_spec(),
        source_sha256_by_role={"n2": "sha256:a"},
        code_sha256="sha256:code",
    )
    assert id_a.kinetics_state_sha256 != id_b.kinetics_state_sha256

    # Two distinct EEDF shapes sharing identical scalar densities & metadata
    eedf_1 = M2EEDFCRRequest(
        energy_eV=(0.0, 2.0, 10.0),
        probability_per_eV=(0.0, 0.2, 0.0),
        omitted_probability=0.0,
        description="shape-1",
        energy_gap_convention="atomic_gap",
        electron_density_m3=1.0e16,
        neutral_argon_density_m3=1.0e21,
        beta_1s4=1.0,
        beta_1s2=1.0,
    )
    eedf_2 = M2EEDFCRRequest(
        energy_eV=(0.0, 6.0, 10.0),
        probability_per_eV=(0.0, 0.2, 0.0),
        omitted_probability=0.0,
        description="shape-2",
        energy_gap_convention="atomic_gap",
        electron_density_m3=1.0e16,
        neutral_argon_density_m3=1.0e21,
        beta_1s4=1.0,
        beta_1s2=1.0,
    )
    req_e1 = VirtualPhysicsRequest(
        species_mode="m2_eedf", source_min_nm=680.0, source_max_nm=920.0, eedf=eedf_1
    )
    req_e2 = VirtualPhysicsRequest(
        species_mode="m2_eedf", source_min_nm=680.0, source_max_nm=920.0, eedf=eedf_2
    )
    dummy = object()
    ent_1 = _CachedPhysicsEntry(
        cache_id="000000000001",
        request=req_e1,
        species_mode="m2_eedf",
        intrinsic=dummy,  # type: ignore[arg-type]
        emergent=dummy,  # type: ignore[arg-type]
        spectrum_sha256="sha256:1",
        line_counts={},
        scientific_scope="test",
    )
    ent_2 = _CachedPhysicsEntry(
        cache_id="000000000002",
        request=req_e2,
        species_mode="m2_eedf",
        intrinsic=dummy,  # type: ignore[arg-type]
        emergent=dummy,  # type: ignore[arg-type]
        spectrum_sha256="sha256:2",
        line_counts={},
        scientific_scope="test",
    )
    fp_1 = _five_part_for_entry(ent_1, code_sha256="sha256:code", observation_sha256=None)
    fp_2 = _five_part_for_entry(ent_2, code_sha256="sha256:code", observation_sha256=None)
    assert fp_1.kinetics_state_sha256 != fp_2.kinetics_state_sha256
