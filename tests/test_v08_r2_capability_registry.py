"""V0.8-R2 acceptance tests (G-R2): authoritative capability registry & domain intersection gate."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from arspectwin.instrument.virtual_twin import TrackedParameter, VirtualInstrumentConfig
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.capability_registry import (
    CAPABILITY_BY_PRESET,
    CAPABILITY_REGISTRY,
    UNIMPLEMENTED_CAPABILITIES,
    evaluate_scientific_compatibility,
)
from arspectwin.simulate.scientific_spec import (
    MolecularRotationalBoltzmannSpec,
    RadiationStructureSpec,
    ScientificModelSpec,
    SpeciesCompositionSpec,
    SpectralRepresentationSpec,
    TransferModelSpec,
)
from backend.main import app
from backend.virtual_lab import VirtualLabService, VirtualPhysicsRequest


def test_r2_capability_registry_completeness_and_explicit_limitations() -> None:
    assert len(CAPABILITY_REGISTRY) == 9
    assert set(CAPABILITY_BY_PRESET) == {
        "ar_i",
        "ar_i_ar_ii",
        "n2_sps",
        "n2_triplet",
        "m2_cr",
        "m2_eedf",
        "ar_n2",
        "transient_ar_i",
        "species_general",
    }
    assert CAPABILITY_BY_PRESET["m2_eedf"].review_status == "unreviewed"
    assert any(
        "2 synthetic" in lim for lim in CAPABILITY_BY_PRESET["ar_n2"].explicit_limitations
    )
    assert "ar_ii_state_resolved_cr_kinetics" in UNIMPLEMENTED_CAPABILITIES
    assert "real_instrument_calibration_e4" in UNIMPLEMENTED_CAPABILITIES


def test_r2_domain_intersection_and_instrument_free_independence() -> None:
    # 1. Valid N2 SPS without instrument: instrument domain does NOT restrict source synthesis.
    spec_n2 = VirtualPhysicsRequest(
        species_mode="n2_sps", source_min_nm=330.0, source_max_nm=385.0
    ).resolve_scientific_spec()
    res_free = evaluate_scientific_compatibility(spec_n2, instrument=None)
    assert res_free.compatible is True
    assert res_free.effective_wavelength_domain_nm == (330.0, 385.0)
    assert "instrument_observation_band_nm" not in res_free.stage_domains_nm

    # 2. Disjoint wavelength window vs N2 model valid domain (310-420 nm) -> rejected pre-flight!
    spec_oob = VirtualPhysicsRequest(
        species_mode="n2_sps", source_min_nm=700.0, source_max_nm=800.0
    ).resolve_scientific_spec()
    res_oob = evaluate_scientific_compatibility(spec_oob, instrument=None)
    assert res_oob.compatible is False
    assert res_oob.effective_wavelength_domain_nm is None
    assert any("无交集" in r for r in res_oob.rejection_reasons)

    # 3. Unsupported transfer mode (uniform_slab on N2 SPS) -> rejected pre-flight!
    spec_slab_n2 = ScientificModelSpec(
        preset_id="n2_sps",
        species_composition=SpeciesCompositionSpec(species=("N2",)),
        population_model=MolecularRotationalBoltzmannSpec(
            rotational_temperature_K=650.0, upper_v0_column_density_m2=1.0e14
        ),
        radiation_structure=RadiationStructureSpec(
            broadening_mode="manual",
            gaussian_sigma_m=1.2e-11,
            molecular_coupling="hund_case_b_spin_summed",
        ),
        transfer_model=TransferModelSpec(
            mode="uniform_slab", self_absorption_mode="boltzmann_lower_levels"
        ),
        spectral_representation=SpectralRepresentationSpec(
            wavelength_medium=WavelengthMedium.VACUUM,
            source_min_nm=330.0,
            source_max_nm=385.0,
        ),
    )
    res_slab = evaluate_scientific_compatibility(spec_slab_n2, instrument=None)
    assert res_slab.compatible is False
    assert any("传输模式" in r for r in res_slab.rejection_reasons)

    # 4. Disjoint instrument band & high-res Hund(b) warning
    arr_disjoint = VirtualInstrumentConfig(
        config_id="arr-oob",
        label="Disjoint Array",
        mode="parametric",
        kind="array_spectrometer",
        band_min_nm=500.0,
        band_max_nm=600.0,
        ilsf_fwhm_nm=TrackedParameter(value=0.1, unit="nm", source="user_defined"),
    )
    res_inst_oob = evaluate_scientific_compatibility(spec_n2, instrument=arr_disjoint)
    assert res_inst_oob.compatible is False
    assert any("仪器观测波段" in r for r in res_inst_oob.rejection_reasons)

    arr_highres = VirtualInstrumentConfig(
        config_id="arr-hi",
        label="High-Res Array",
        mode="parametric",
        kind="array_spectrometer",
        band_min_nm=334.0,
        band_max_nm=340.0,
        ilsf_fwhm_nm=TrackedParameter(value=0.08, unit="nm", source="user_defined"),
    )
    res_hi = evaluate_scientific_compatibility(spec_n2, instrument=arr_highres)
    assert res_hi.compatible is True
    assert res_hi.effective_wavelength_domain_nm == (334.0, 340.0)
    assert any("FWHM < 0.25 nm" in w for w in res_hi.warnings)


def test_r2_rest_capabilities_and_preflight_rejection(tmp_path: Path, monkeypatch) -> None:
    svc = VirtualLabService(Path(__file__).resolve().parents[1], tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)

    r_cap = client.get("/api/scene-lab/virtual/capabilities")
    assert r_cap.status_code == 200
    data = r_cap.json()
    assert len(data["capabilities"]) == 9
    assert "ar_ii_state_resolved_cr_kinetics" in data["unimplemented_do_not_claim"]

    # Pre-flight compatibility endpoint identifies disjoint N2 band without throwing 500
    r_chk = client.post(
        "/api/scene-lab/virtual/check-compatibility",
        json={
            "physics": {"species_mode": "n2_sps", "source_min_nm": 700.0, "source_max_nm": 800.0},
            "instrument_enabled": False,
        },
    )
    assert r_chk.status_code == 200
    chk = r_chk.json()
    assert chk["compatible"] is False
    assert chk["rejection_reasons"]

    # Direct /synthesize rejects unsupported out-of-band N2 cleanly with 422
    r_syn = client.post(
        "/api/scene-lab/virtual/synthesize",
        json={"species_mode": "n2_sps", "source_min_nm": 700.0, "source_max_nm": 800.0},
    )
    assert r_syn.status_code == 422


def test_r2_preflight_rejects_medium_mismatch_and_partial_steady_coverage() -> None:
    """REQ-4: pre-flight check enforces wavelength medium equality and steady full coverage."""
    spec_n2 = VirtualPhysicsRequest(
        species_mode="n2_sps", source_min_nm=333.0, source_max_nm=342.0
    ).resolve_scientific_spec()

    # Air instrument against vacuum source -> rejected
    air_inst = VirtualInstrumentConfig(
        config_id="arr-air",
        label="Air Array",
        mode="parametric",
        kind="array_spectrometer",
        wavelength_medium=WavelengthMedium.AIR,
        band_min_nm=334.0,
        band_max_nm=340.0,
        ilsf_fwhm_nm=TrackedParameter(value=0.1, unit="nm", source="user_defined"),
    )
    res_med = evaluate_scientific_compatibility(spec_n2, instrument=air_inst)
    assert res_med.compatible is False
    assert any("波长介质" in r for r in res_med.rejection_reasons)

    # Partial overlap (band_min_nm=330 < source_min_nm=333) -> rejected for steady state
    partial_inst = VirtualInstrumentConfig(
        config_id="arr-partial",
        label="Partial Array",
        mode="parametric",
        kind="array_spectrometer",
        wavelength_medium=WavelengthMedium.VACUUM,
        band_min_nm=330.0,
        band_max_nm=340.0,
        ilsf_fwhm_nm=TrackedParameter(value=0.1, unit="nm", source="user_defined"),
    )
    res_part = evaluate_scientific_compatibility(spec_n2, instrument=partial_inst)
    assert res_part.compatible is False
    assert any("未完整覆盖" in r for r in res_part.rejection_reasons)

    # Scanning monochromator passband half-width extending beyond source edge -> rejected
    scan_edge = VirtualInstrumentConfig(
        config_id="scan-edge",
        label="Edge Scanner",
        mode="parametric",
        kind="scanning_monochromator",
        wavelength_medium=WavelengthMedium.VACUUM,
        band_min_nm=333.05,
        band_max_nm=341.0,
        ilsf_fwhm_nm=TrackedParameter(value=0.2, unit="nm", source="user_defined"),
    )
    res_scan = evaluate_scientific_compatibility(spec_n2, instrument=scan_edge)
    assert res_scan.compatible is False
    assert any("未完整覆盖" in r for r in res_scan.rejection_reasons)
