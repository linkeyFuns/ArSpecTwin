"""V0.9.2 P0 regression tests: C01 coverage tiers, C02 parameter consumption, C04 lineage."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from arspectwin.instrument.virtual_twin import builtin_virtual_instrument_presets
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.capability_registry import (
    AR_BOLTZMANN_EXECUTABLE_BOUNDS_NM,
    AR_BOLTZMANN_VALIDATED_BOUNDS_NM,
    AR_FULL_VACUUM_CATALOG_BOUNDS_NM,
    CAPABILITY_BY_PRESET,
    CAPABILITY_REGISTRY,
    evaluate_scientific_compatibility,
)
from arspectwin.simulate.dispatcher import ALL_OPERATOR_KEYS
from arspectwin.simulate.parameter_consumption import (
    OPERATOR_CONSUMPTION_BY_KEY,
    OPERATOR_PARAMETER_CONSUMPTION_MATRIX,
)
from arspectwin.simulate.scientific_spec import (
    NumericalSynthesisOptions,
    PersistenceOptions,
    ScientificSynthesisRequest,
    build_preset_scientific_spec,
)
from backend.errors import SimulatorInvalidRequestError, SimulatorUnavailableError
from backend.main import app
from backend.runs import PROJECT_ROOT
from backend.virtual_lab import (
    ScientificObservationRequest,
    VirtualLabService,
)


def _with_window(spec, lo_nm: float, hi_nm: float, *, medium: WavelengthMedium | None = None):
    updates: dict[str, object] = {"source_min_nm": lo_nm, "source_max_nm": hi_nm}
    if medium is not None:
        updates["wavelength_medium"] = medium
    return spec.model_copy(
        update={
            "spectral_representation": spec.spectral_representation.model_copy(update=updates)
        }
    )


# ---------------------------------------------------------------------------
# C01: Four-tier coverage domains & pre-flight / executor alignment
# ---------------------------------------------------------------------------


def test_c01_capability_registry_four_tier_coverage_invariants() -> None:
    assert len(CAPABILITY_REGISTRY) == 9
    for rec in CAPABILITY_REGISTRY:
        assert rec.wavelength_valid_nm == rec.executable_coverage_nm
        assert rec.catalog_coverage_nm[0] <= rec.executable_coverage_nm[0]
        assert rec.executable_coverage_nm[1] <= rec.catalog_coverage_nm[1]
        assert rec.executable_coverage_nm[0] <= rec.validated_coverage_nm[0]
        assert rec.validated_coverage_nm[1] <= rec.executable_coverage_nm[1]
        if rec.diagnostic_applicable:
            assert rec.diagnostic_coverage_nm is not None
            assert rec.executable_coverage_nm[0] <= rec.diagnostic_coverage_nm[0]
            assert rec.diagnostic_coverage_nm[1] <= rec.executable_coverage_nm[1]
        else:
            assert rec.diagnostic_coverage_nm is None

    for preset in ("ar_i", "ar_i_ar_ii"):
        rec = CAPABILITY_BY_PRESET[preset]
        assert rec.catalog_coverage_nm == AR_FULL_VACUUM_CATALOG_BOUNDS_NM
        assert rec.executable_coverage_nm == AR_BOLTZMANN_EXECUTABLE_BOUNDS_NM
        assert rec.validated_coverage_nm == AR_BOLTZMANN_VALIDATED_BOUNDS_NM
        assert rec.diagnostic_coverage_nm == AR_BOLTZMANN_VALIDATED_BOUNDS_NM


@pytest.mark.parametrize(
    ("lo_nm", "hi_nm"),
    [
        (1200.0, 1300.0),
        (1000.0, 1300.0),
        (80.0, 110.0),
        (1100.0, 1150.0),
        (190.0, 200.0),
    ],
)
def test_c01_ar_boltzmann_out_of_executable_window_rejected_preflight(
    lo_nm: float, hi_nm: float
) -> None:
    spec = _with_window(build_preset_scientific_spec("ar_i"), lo_nm, hi_nm)
    compat = evaluate_scientific_compatibility(spec)
    assert not compat.compatible
    assert compat.effective_wavelength_domain_nm is None
    assert compat.stage_domains_nm["model_catalog_coverage_nm"] == AR_FULL_VACUUM_CATALOG_BOUNDS_NM
    assert (
        compat.stage_domains_nm["model_executable_coverage_nm"]
        == AR_BOLTZMANN_EXECUTABLE_BOUNDS_NM
    )

    client = TestClient(app)
    resp_compat = client.post(
        "/api/scene-lab/virtual/spec/check-compatibility",
        json={"scientific_spec": spec.model_dump(mode="json"), "instrument_enabled": False},
    )
    assert resp_compat.status_code == 200
    assert resp_compat.json()["compatible"] is False

    resp_synth = client.post(
        "/api/scene-lab/virtual/spec/synthesize",
        json={"scientific_spec": spec.model_dump(mode="json")},
    )
    assert resp_synth.status_code == 422


def test_c01_air_medium_out_of_peck_reeder_rejected_preflight() -> None:
    spec_low = _with_window(
        build_preset_scientific_spec("n2_sps"), 170.0, 350.0, medium=WavelengthMedium.AIR
    )
    compat_low = evaluate_scientific_compatibility(spec_low)
    assert not compat_low.compatible
    assert any("Peck–Reeder" in reason for reason in compat_low.rejection_reasons)

    spec_high = _with_window(
        build_preset_scientific_spec("n2_sps"), 350.0, 1800.0, medium=WavelengthMedium.AIR
    )
    compat_high = evaluate_scientific_compatibility(spec_high)
    assert not compat_high.compatible
    assert any("Peck–Reeder" in reason for reason in compat_high.rejection_reasons)


def test_c01_edge_executable_window_warns_outside_validated_domain() -> None:
    spec = _with_window(build_preset_scientific_spec("ar_i"), 195.0, 250.0)
    compat = evaluate_scientific_compatibility(spec)
    assert compat.compatible is True
    assert compat.effective_wavelength_domain_nm == (195.0, 250.0)
    assert any("核验区间" in w for w in compat.warnings)


def test_c01_capabilities_endpoint_exposes_four_tiers_and_consumption_matrix() -> None:
    client = TestClient(app)
    resp = client.get("/api/scene-lab/virtual/capabilities")
    assert resp.status_code == 200
    payload = resp.json()
    ar_cap = next(c for c in payload["capabilities"] if c["preset_id"] == "ar_i")
    assert ar_cap["catalog_coverage_nm"] == [45.0, 7000.0]
    assert ar_cap["executable_coverage_nm"] == [190.0, 1150.0]
    assert ar_cap["validated_coverage_nm"] == [200.0, 1100.0]
    assert ar_cap["diagnostic_coverage_nm"] == [200.0, 1100.0]

    op_keys = {entry["operator_key"] for entry in payload["operator_parameter_consumption"]}
    assert op_keys == set(ALL_OPERATOR_KEYS)


# ---------------------------------------------------------------------------
# C02: Operator parameter consumption matrix & pre-flight enforcement
# ---------------------------------------------------------------------------


def test_c02_consumption_matrix_covers_all_seven_operators() -> None:
    assert len(OPERATOR_PARAMETER_CONSUMPTION_MATRIX) == len(ALL_OPERATOR_KEYS)
    assert set(OPERATOR_CONSUMPTION_BY_KEY.keys()) == set(ALL_OPERATOR_KEYS)
    for key in ALL_OPERATOR_KEYS:
        profile = OPERATOR_CONSUMPTION_BY_KEY[key]
        assert len(profile.entries) >= 15


def test_c02_unconsumed_parameters_rejected_preflight() -> None:
    ar_base = build_preset_scientific_spec("ar_i")

    # 1. Ar Boltzmann manual mode must reject gas_temperature_K
    ar_manual_bad = ar_base.model_copy(
        update={
            "radiation_structure": ar_base.radiation_structure.model_copy(
                update={
                    "broadening_mode": "manual",
                    "gas_temperature_K": 600.0,
                    "gaussian_sigma_m": 20.0e-12,
                }
            )
        }
    )
    assert not evaluate_scientific_compatibility(ar_manual_bad).compatible

    # 2. Ar Boltzmann doppler mode must reject manual gaussian_sigma_m
    ar_doppler_bad = ar_base.model_copy(
        update={
            "radiation_structure": ar_base.radiation_structure.model_copy(
                update={"gaussian_sigma_m": 20.0e-12}
            )
        }
    )
    assert not evaluate_scientific_compatibility(ar_doppler_bad).compatible

    # 3. Ar Boltzmann with include_continuum=False must reject modified continuum_gaunt_ff
    ar_cont_bad = ar_base.model_copy(
        update={
            "radiation_structure": ar_base.radiation_structure.model_copy(
                update={"continuum_gaunt_ff": 2.0}
            )
        }
    )
    assert not evaluate_scientific_compatibility(ar_cont_bad).compatible

    # 4. Ar Boltzmann upper_column optically_thin no continuum must reject transfer.line_of_sight_m
    ar_los_bad = build_preset_scientific_spec("ar_i").model_copy(
        update={
            "transfer_model": build_preset_scientific_spec("ar_i").transfer_model.model_copy(
                update={"line_of_sight_m": 0.1}
            )
        }
    )
    assert not evaluate_scientific_compatibility(ar_los_bad).compatible

    # 5. Ar Boltzmann must reject numerical_options.source_grid_points
    compat_grid_bad = evaluate_scientific_compatibility(
        build_preset_scientific_spec("ar_i"),
        numerical_options=NumericalSynthesisOptions(source_grid_points=500),
    )
    assert not compat_grid_bad.compatible

    # 6. N2 SPS must reject hc_over_tabulated_wavelength and doppler_gas_temperature
    n2_base = build_preset_scientific_spec("n2_sps")
    n2_photon_bad = n2_base.model_copy(
        update={
            "radiation_structure": n2_base.radiation_structure.model_copy(
                update={"photon_energy_convention": "hc_over_tabulated_wavelength"}
            )
        }
    )
    assert not evaluate_scientific_compatibility(n2_photon_bad).compatible

    n2_doppler_bad = n2_base.model_copy(
        update={
            "radiation_structure": n2_base.radiation_structure.model_copy(
                update={
                    "broadening_mode": "doppler_gas_temperature",
                    "gas_temperature_K": 650.0,
                    "gaussian_sigma_m": None,
                }
            )
        }
    )
    assert not evaluate_scientific_compatibility(n2_doppler_bad).compatible

    # 7. Steady M2 CR must reject non-default transient_rtol
    compat_rtol_bad = evaluate_scientific_compatibility(
        build_preset_scientific_spec("m2_cr"),
        numerical_options=NumericalSynthesisOptions(transient_rtol=1.0e-5),
    )
    assert not compat_rtol_bad.compatible

    # 8. Transient CR must reject n2_band_ids
    tr_base = build_preset_scientific_spec("transient_ar_i")
    tr_n2_bad = tr_base.model_copy(
        update={
            "radiation_structure": tr_base.radiation_structure.model_copy(
                update={"n2_band_ids": ("n2-sps-0-0",)}
            )
        }
    )
    assert not evaluate_scientific_compatibility(tr_n2_bad).compatible


def test_c02_forwarded_ar_n2_lorentz_and_max_j_affect_spectrum(tmp_path: Path) -> None:
    svc = VirtualLabService(PROJECT_ROOT, tmp_path / "runs")
    base = build_preset_scientific_spec("ar_n2")
    res_base = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=base))

    with_lorentz = base.model_copy(
        update={
            "radiation_structure": base.radiation_structure.model_copy(
                update={"lorentz_hwhm_m": 0.04e-9}
            )
        }
    )
    res_lorentz = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=with_lorentz))
    assert res_lorentz.spectrum_sha256 != res_base.spectrum_sha256

    # Too-small max_rotational_quantum proves the parameter reaches the N2 tail-truncation guard
    with_too_low_j = base.model_copy(
        update={
            "radiation_structure": base.radiation_structure.model_copy(
                update={"max_rotational_quantum": 10}
            )
        }
    )
    with pytest.raises(SimulatorInvalidRequestError, match="tail fraction"):
        svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=with_too_low_j))

    # Valid distinct cutoffs produce distinct normalized spectra
    with_j_35 = base.model_copy(
        update={
            "radiation_structure": base.radiation_structure.model_copy(
                update={"max_rotational_quantum": 35}
            )
        }
    )
    with_j_90 = base.model_copy(
        update={
            "radiation_structure": base.radiation_structure.model_copy(
                update={"max_rotational_quantum": 90}
            )
        }
    )
    res_j35 = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=with_j_35))
    res_j90 = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=with_j_90))
    assert res_j35.spectrum_sha256 != res_j90.spectrum_sha256


@pytest.mark.local_raw_data
def test_c02_forwarded_m2_and_transient_parameters_actually_consumed(tmp_path: Path) -> None:
    svc = VirtualLabService(PROJECT_ROOT, tmp_path / "runs")
    if svc._m2_repo.missing_paths():
        pytest.skip("local M2 public database files not present")

    # M2 Maxwellian: wavelength_medium, photon_energy_convention, source_grid_points
    m2_vac = build_preset_scientific_spec("m2_cr")
    res_vac = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=m2_vac))

    m2_air = m2_vac.model_copy(
        update={
            "spectral_representation": m2_vac.spectral_representation.model_copy(
                update={"wavelength_medium": WavelengthMedium.AIR}
            )
        }
    )
    res_air = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=m2_air))
    assert res_air.wavelength_medium == "air"
    assert res_air.spectrum_sha256 != res_vac.spectrum_sha256

    m2_lvl = m2_vac.model_copy(
        update={
            "radiation_structure": m2_vac.radiation_structure.model_copy(
                update={"photon_energy_convention": "level_energy_difference"}
            )
        }
    )
    res_lvl = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=m2_lvl))
    assert res_lvl.photon_energy_convention == "level_energy_difference"
    assert res_lvl.spectrum_sha256 != res_vac.spectrum_sha256

    res_coarse = svc.synthesize_spec(
        ScientificSynthesisRequest(
            scientific_spec=m2_vac,
            numerical_options=NumericalSynthesisOptions(source_grid_points=500),
        )
    )
    res_fine = svc.synthesize_spec(
        ScientificSynthesisRequest(
            scientific_spec=m2_vac,
            numerical_options=NumericalSynthesisOptions(source_grid_points=4000),
        )
    )
    assert res_fine.spectrum.full_point_count > res_coarse.spectrum.full_point_count

    # Transient CR: photon_energy_convention is no longer hardcoded to legacy
    tr_legacy = build_preset_scientific_spec("transient_ar_i")
    res_tr_legacy = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=tr_legacy))
    assert res_tr_legacy.photon_energy_convention == "hc_over_tabulated_wavelength"

    tr_lvl = tr_legacy.model_copy(
        update={
            "radiation_structure": tr_legacy.radiation_structure.model_copy(
                update={"photon_energy_convention": "level_energy_difference"}
            )
        }
    )
    res_tr_lvl = svc.synthesize_spec(ScientificSynthesisRequest(scientific_spec=tr_lvl))
    assert res_tr_lvl.photon_energy_convention == "level_energy_difference"
    assert res_tr_lvl.spectrum_sha256 != res_tr_legacy.spectrum_sha256


# ---------------------------------------------------------------------------
# C04: Parent run lineage cryptographic & semantic verification
# ---------------------------------------------------------------------------


def _n2_array_instrument():
    base = next(
        p for p in builtin_virtual_instrument_presets() if p.kind == "array_spectrometer"
    )
    return base.model_copy(
        update={
            "wavelength_medium": WavelengthMedium.VACUUM,
            "band_min_nm": 334.0,
            "band_max_nm": 380.0,
            "n_channels": 128,
        }
    )


def test_c04_parent_run_lineage_verification(tmp_path: Path) -> None:
    svc = VirtualLabService(PROJECT_ROOT, tmp_path / "runs")
    spec_a = build_preset_scientific_spec("n2_sps")
    inst = _n2_array_instrument()

    # 1. Valid source run -> observation binds parent_run_id cleanly
    src_a = svc.synthesize_spec(
        ScientificSynthesisRequest(
            scientific_spec=spec_a,
            persistence_options=PersistenceOptions(save_artifacts=True),
        )
    )
    assert src_a.run_id is not None

    obs_ok = svc.observe_spec(
        ScientificObservationRequest(
            physics_cache_id=src_a.physics_cache_id,
            require_cached=True,
            instrument_enabled=True,
            instrument=inst,
            parent_run_id=src_a.run_id,
            persistence_options=PersistenceOptions(save_artifacts=True),
        )
    )
    assert obs_ok.run_id is not None
    assert obs_ok.parent_run_id == src_a.run_id
    obs_manifest = json.loads(svc.artifact(obs_ok.run_id, "manifest.json").read_bytes())
    assert obs_manifest["parent_run_id"] == src_a.run_id

    # 2. Nonexistent parent_run_id is rejected even when save_artifacts=False
    with pytest.raises(SimulatorInvalidRequestError, match="不存在"):
        svc.observe_spec(
            ScientificObservationRequest(
                physics_cache_id=src_a.physics_cache_id,
                require_cached=True,
                instrument_enabled=True,
                instrument=inst,
                parent_run_id="deadbeef0000",
                persistence_options=PersistenceOptions(save_artifacts=False),
            )
        )

    # 3. Observation run used as parent_run_id is rejected (not a pure physical source run)
    with pytest.raises(SimulatorInvalidRequestError, match="不是纯物理源谱运行"):
        svc.observe_spec(
            ScientificObservationRequest(
                physics_cache_id=src_a.physics_cache_id,
                require_cached=True,
                instrument_enabled=True,
                instrument=inst,
                parent_run_id=obs_ok.run_id,
                persistence_options=PersistenceOptions(save_artifacts=False),
            )
        )

    # 4. Different physical source run (T_rot=900 K) cannot claim T_rot=650 K source as parent
    spec_b = spec_a.model_copy(
        update={
            "population_model": spec_a.population_model.model_copy(
                update={"rotational_temperature_K": 900.0}
            )
        }
    )
    src_b = svc.synthesize_spec(
        ScientificSynthesisRequest(
            scientific_spec=spec_b,
            persistence_options=PersistenceOptions(save_artifacts=True),
        )
    )
    assert src_b.run_id is not None
    with pytest.raises(SimulatorInvalidRequestError, match="源谱哈希"):
        svc.observe_spec(
            ScientificObservationRequest(
                physics_cache_id=src_b.physics_cache_id,
                require_cached=True,
                instrument_enabled=True,
                instrument=inst,
                parent_run_id=src_a.run_id,
                persistence_options=PersistenceOptions(save_artifacts=True),
            )
        )

    # 5. Tampered parent archive on disk is rejected by SHA-256 verification
    result_file = svc.archive_root / src_a.run_id / "output" / "result.json"
    original_bytes = result_file.read_bytes()
    result_file.write_bytes(original_bytes + b" ")
    with pytest.raises(SimulatorUnavailableError, match="摘要不符"):
        svc.observe_spec(
            ScientificObservationRequest(
                physics_cache_id=src_a.physics_cache_id,
                require_cached=True,
                instrument_enabled=True,
                instrument=inst,
                parent_run_id=src_a.run_id,
                persistence_options=PersistenceOptions(save_artifacts=False),
            )
        )
