"""Backend HTTP tests for V08-D unified virtual instrument lab (/api/scene-lab/virtual/*)."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.virtual_lab import VirtualLabService


def test_workbench_presets_reference_registered_capabilities() -> None:
    client = TestClient(app)
    url = "/api/scene-lab/virtual"
    response = client.get(f"{url}/presets")
    assert response.status_code == 200
    data = response.json()
    candidates = {entry["preset_id"]: entry for entry in data["workbench_presets"]}
    registry = client.get(f"{url}/capabilities").json()["capabilities"]
    configs = {entry["config_id"]: entry for entry in data["builtin_presets"]}

    assert set(candidates) == {entry["preset_id"] for entry in data["scientific_presets"]}
    assert set(candidates) == {entry["preset_id"] for entry in registry}
    assert data["default_source_preset_id"] == "n2_sps"
    transient = candidates["transient_ar_i"]
    gated = configs[transient["default_instrument_id"]]
    assert transient["instrument_window_nm"] == [gated["band_min_nm"], gated["band_max_nm"]]
    for entry in registry:
        preset = candidates[entry["preset_id"]]
        low, high = entry["wavelength_valid_nm"]
        start, stop = preset["source_window_nm"]
        instrument_start, instrument_stop = preset["instrument_window_nm"]
        assert low <= start < instrument_start < instrument_stop < stop <= high
        assert configs[preset["default_instrument_id"]]["kind"] in (
            entry["supported_instrument_kinds"]
        )


@pytest.mark.parametrize("triplet", [False, True])
def test_prescribed_ar_n2_components_and_instrument_reuse(
    triplet: bool, tmp_path: Path, monkeypatch,
) -> None:
    svc = VirtualLabService(Path(__file__).resolve().parents[1], tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)
    url = "/api/scene-lab/virtual"
    physics = {
        "species_mode": "ar_n2", "source_min_nm": 352.0, "source_max_nm": 365.0,
        "ar_n2": {"n2_use_triplet_reference": triplet},
    }
    synthesized = client.post(f"{url}/synthesize", json=physics)
    assert synthesized.status_code == 200, synthesized.text
    source = synthesized.json()
    parts = source["spectrum"]["species_W_m2_sr_nm"]
    assert max(parts["Ar I"]) > 0.0 and max(parts["N₂ SPS"]) > 0.0
    np.testing.assert_allclose(
        source["spectrum"]["emergent_W_m2_sr_nm"],
        np.asarray(parts["Ar I"]) + parts["N₂ SPS"], rtol=5e-16, atol=0.0,
    )
    assert set(source["source_sha256_by_role"]) == {"ar_i_snapshot", "n2_sps_catalog"}
    assert source["coupling_regime"] == "independent_prescribed_populations_superposition"
    assert source["n2_coupling_model"] == (
        "exact_3pi_intermediate_coupling_matrix" if triplet else "hund_case_b_spin_summed"
    )
    assert "ar_metastable_to_n2_c3piu_excitation_transfer" in source["missing_physics"]
    presets = client.get(f"{url}/presets").json()["builtin_presets"]
    for preset_id in ("array-standard-v08", "scanning-sr430-parametric-v08"):
        preset = next(p for p in presets if p["config_id"] == preset_id)
        observed = client.post(f"{url}/observe", json={
            "physics_cache_id": source["physics_cache_id"], "require_cached": True,
            "physics": physics,
            "instrument": {**preset, "band_min_nm": 354.0, "band_max_nm": 363.0},
        })
        assert observed.status_code == 200, observed.text
        data = observed.json()
        assert data["kinetics_recomputed"] is False
        assert data["spectrum_sha256"] == source["spectrum_sha256"]
        assert data["n2_coupling_model"] == source["n2_coupling_model"]
        assert bool(data["applicability_notes"]) is not triplet


_TRANSIENT_PHYSICS = {
    "species_mode": "transient_ar_i", "source_min_nm": 744.0, "source_max_nm": 756.0,
    "transient": {"drive": {
        "time_s": [0.0, 10e-6, 18e-6, 35e-6, 80e-6],
        "electron_temperature_eV": [1.0, 1.0, 3.8, 1.0, 1.0],
        "electron_density_m3": [1e14, 1e14, 5e17, 5e14, 1e14],
        "neutral_argon_density_m3": 1e21, "line_of_sight_m": 0.05,
    }},
}


@pytest.mark.local_reports
@pytest.mark.local_raw_data
def test_transient_source_reuse_preserves_native_detector_axes(tmp_path: Path, monkeypatch) -> None:
    svc = VirtualLabService(Path(__file__).resolve().parents[1], tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)
    url = "/api/scene-lab/virtual"
    presets = client.get(f"{url}/presets").json()
    if not presets["m2_available"]:
        pytest.skip("local M2 source tables unavailable")
    synthesized = client.post(f"{url}/synthesize", json=_TRANSIENT_PHYSICS)
    assert synthesized.status_code == 200, synthesized.text
    source = synthesized.json()
    trajectory = source["transient_source"]
    assert trajectory["spectrum_time_s"] == 18e-6
    assert len(trajectory["population_by_state_m3"]) == 15
    assert len(trajectory["time_s"]) == 121
    np.testing.assert_allclose(sum(map(np.asarray, trajectory["population_by_state_m3"].values())),
                               1e21, rtol=1e-7)
    assert source["source_sha256_by_role"]
    assert max(source["spectrum"]["emergent_W_m2_sr_nm"]) > 0.0

    cache_request = {
        "physics_cache_id": source["physics_cache_id"], "require_cached": True,
        "physics": _TRANSIENT_PHYSICS, "random_seed": 42,
    }
    configs = {p["config_id"]: p for p in presets["builtin_presets"]}

    def observe(config: dict) -> dict:
        response = client.post(f"{url}/observe", json={**cache_request, "instrument": config})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["kinetics_recomputed"] is False
        assert data["transient_source"]["trajectory_sha256"] == trajectory["trajectory_sha256"]
        assert data["spectrum_sha256"] == source["spectrum_sha256"]
        return data

    iccd = observe(configs["iccd-gated-v08"])
    assert iccd["time_resolved_counts"] is None
    assert iccd["gate_mean_spectrum"]["convolved_W_m2_sr_nm"]
    assert max(iccd["expected_observation"]) > 0.0
    saturated = observe({**configs["iccd-gated-v08"], "full_well_counts": {
        "unit": "counts", "source": "user_defined", "value": 1.0,
    }})
    assert "linear" in saturated["observation_unit"]
    assert "ADC-quantized" in saturated["sampled_observation_unit"]
    readout = saturated["iccd_readout"]
    assert readout["expected_full_well_mask"] == [
        count >= 1.0 for count in saturated["expected_observation"]
    ]
    assert any(readout["sampled_saturated_mask"])
    assert max(saturated["sampled_observation"]) <= 1.0
    pmt = observe(configs["pmt-mcs-transient-v08"])
    edge_pmt = {**configs["pmt-mcs-transient-v08"], "band_min_nm": 744.01}
    preflight = client.post(f"{url}/check-compatibility", json={
        "physics": _TRANSIENT_PHYSICS, "instrument": edge_pmt,
    })
    assert preflight.status_code == 200, preflight.text
    check = preflight.json()
    assert check["stage_domains_nm"]["instrument_observation_band_nm"][0] < 744.0
    assert check["compatible"] is False
    rejected = client.post(f"{url}/observe", json={**cache_request, "instrument": edge_pmt})
    assert rejected.status_code == 422, rejected.text
    assert "requested_source_window_nm" in rejected.text
    nominal_pmt = configs["pmt-mcs-transient-v08"]
    restricted_pmt = {**nominal_pmt, "ilsf_fwhm_nm": {
        **nominal_pmt["ilsf_fwhm_nm"], "valid_wavelength_nm": [748.0, 754.0],
    }}
    preflight = client.post(f"{url}/check-compatibility", json={
        "physics": _TRANSIENT_PHYSICS, "instrument": restricted_pmt,
    })
    assert preflight.status_code == 200, preflight.text
    assert preflight.json()["compatible"] is False
    rejected = client.post(f"{url}/observe", json={**cache_request, "instrument": restricted_pmt})
    assert rejected.status_code == 422, rejected.text
    assert "ilsf_fwhm_nm.valid_wavelength_nm" in preflight.text
    assert "ilsf_fwhm_nm.valid_wavelength_nm" in rejected.text
    assert pmt["gate_mean_spectrum"] is None
    native = pmt["time_resolved_counts"]
    assert len(native["time_bin_edges_s"]) == 9
    assert np.asarray(native["expected_counts_by_wavelength_and_bin"]).shape == (17, 8)
    assert np.asarray(native["bin_live_time_s"]).shape == (17, 8)
    assert np.asarray(native["peak_instantaneous_rate_counts_s"]).shape == (17, 8)
    np.testing.assert_allclose(
        pmt["expected_observation"],
        np.sum(native["expected_counts_by_wavelength_and_bin"], axis=1),
    )
    np.testing.assert_array_equal(
        pmt["sampled_observation"], np.sum(native["sampled_counts_by_wavelength_and_bin"], axis=1),
    )
    np.testing.assert_allclose(
        native["time_bin_centers_s"], 8e-6 + (np.arange(8) + 0.5) * 6e-6,
    )

    ideal = client.post(f"{url}/observe", json={**cache_request, "instrument_enabled": False})
    assert ideal.status_code == 200, ideal.text
    assert ideal.json()["time_resolved_counts"] is None
    bad_kind = client.post(f"{url}/observe", json={
        **cache_request, "instrument": configs["array-standard-v08"],
    })
    assert bad_kind.status_code == 422
    stale = client.post(f"{url}/observe", json={**cache_request, "physics": {
        **_TRANSIENT_PHYSICS, "transient": {**_TRANSIENT_PHYSICS["transient"], "method": "BDF"},
    }})
    assert stale.status_code == 422
    assert "物理输入与缓存不一致" in stale.json()["detail"]

    archived = client.post(f"{url}/observe", json={
        **cache_request, "instrument": configs["pmt-mcs-transient-v08"], "save_artifacts": True,
    })
    assert archived.status_code == 200, archived.text
    artifacts = archived.json()["artifacts"]
    artifact = client.get(artifacts["transient-spectra.npz"])
    assert artifact.status_code == 200
    record = client.get(artifacts["result.json"]).json()
    assert record["observation"]["observation_unit"] == (
        "counts_per_gate_bin (2D: setpoints x time_bins)"
    )
    assert record["observation"]["sampled_unit"] == record["observation"]["observation_unit"]
    assert np.asarray(record["observation"]["arrays"]["sampled_observation"]).shape == (17, 8)
    snapshot = record["spectra"]["intrinsic"]
    with np.load(BytesIO(artifact.content), allow_pickle=False) as spectra:
        times = spectra["time_s"]
        wave = spectra["wavelength_m"]
        cube = spectra["intrinsic_and_emergent_density_W_m2_sr_m"]
        assert cube.shape == (len(times), len(wave))
        np.testing.assert_array_equal(wave, snapshot["wavelength_m"])
        row = np.flatnonzero(times == trajectory["spectrum_time_s"]).item()
        np.testing.assert_allclose(cube[row], snapshot["spectral_density"], rtol=5e-13, atol=1e-250)
        assert np.max(cube[0]) == 0.0
    np.testing.assert_allclose(record["observation"]["arrays"]["expected_counts_per_bin"],
                               native["expected_counts_by_wavelength_and_bin"])


def test_virtual_archives_bind_identity_and_replay_without_cache(
    tmp_path: Path, monkeypatch,
) -> None:
    root = Path(__file__).resolve().parents[1]
    runs = tmp_path / "runs"
    svc = VirtualLabService(root, runs)
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)
    url = "/api/scene-lab/virtual"
    physics = {"species_mode": "n2_sps", "source_min_nm": 330.0, "source_max_nm": 342.0}
    presets = client.get(f"{url}/presets").json()["builtin_presets"]
    array = next(p for p in presets if p["config_id"] == "array-standard-v08")
    instrument = {**array, "band_min_nm": 332.0, "band_max_nm": 340.0}

    def send(path: str, payload: dict) -> dict:
        response = client.post(f"{url}/{path}", json=payload)
        assert response.status_code == 200, response.text
        return response.json()

    source = send("synthesize", physics)
    state = source["source_identity"]
    assert source["source_sha256_by_role"]["n2_sps_catalog"].startswith("sha256:")
    refined = send("synthesize", {**physics, "source_sampling_fwhm_nm": 0.01})["source_identity"]
    assert state["physical_state_sha256"] == refined["physical_state_sha256"]
    assert state["spectral_representation_sha256"] != refined["spectral_representation_sha256"]
    heated = send("synthesize", {**physics, "n2_rotational_temperature_K": 700.0})
    assert state["physical_state_sha256"] != heated["source_identity"]["physical_state_sha256"]

    observed = send("observe", {
        "physics_cache_id": source["physics_cache_id"], "require_cached": True,
        "instrument": instrument, "random_seed": 12, "save_artifacts": True,
    })
    assert observed["source_identity"] == state
    artifacts = observed["artifacts"]
    assert set(artifacts) == {"request.json", "result.json", "manifest.json", "receipt.json"}
    downloaded = {name: client.get(uri) for name, uri in artifacts.items()}
    assert all(item.status_code == 200 for item in downloaded.values())
    request = downloaded["request.json"].json()
    manifest = downloaded["manifest.json"].json()
    result = downloaded["result.json"].json()
    assert manifest["identities"]["observation_sha256"] == observed["observation_sha256"]
    assert manifest["code"]["source_tree_sha256"] == state["code_sha256"]
    assert downloaded["receipt.json"].json()["status"] == "completed"
    intrinsic = result["spectra"]["intrinsic"]
    assert len(intrinsic["wavelength_m"]) == observed["spectrum"]["full_point_count"]
    assert len(observed["spectrum"]["wavelength_nm"]) < len(intrinsic["wavelength_m"])
    arrays = result["observation"]["arrays"]
    assert len(arrays["convolved_density_W_m2_sr_m"]) == len(intrinsic["wavelength_m"])
    assert arrays["sampled_observation"] == observed["sampled_observation"]

    monkeypatch.setattr(
        "backend.routers.scene_lab.virtual_lab_service", VirtualLabService(root, runs),
    )
    replay = send("observe", request)
    assert replay["kinetics_recomputed"] is True
    assert replay["observation_sha256"] == observed["observation_sha256"]
    assert replay["sampled_observation"] == arrays["sampled_observation"]
    reseeded = send("observe", {**request, "random_seed": 13})
    assert reseeded["source_identity"] == state
    assert reseeded["observation_sha256"] != observed["observation_sha256"]

    ideal_cfg = next(p for p in presets if p["config_id"] == "ideal-physical-off")
    ideal = send("observe", {
        "physics": physics, "instrument_enabled": True, "save_artifacts": True,
        "instrument": {**ideal_cfg, "config_id": "ideal-window",
                       "band_min_nm": 334.0, "band_max_nm": 338.0},
    })
    ideal_request = client.get(ideal["artifacts"]["request.json"]).json()
    replay_ideal = send("observe", ideal_request)
    assert replay_ideal["config_id"] == "ideal-window"
    assert replay_ideal["observation_sha256"] == ideal["observation_sha256"]

    result_path = runs / "virtual_lab" / observed["run_id"] / "output" / "result.json"
    result_path.write_text("{}", encoding="utf-8")
    assert client.get(artifacts["result.json"]).status_code == 409


@pytest.mark.local_reports
@pytest.mark.local_raw_data
@pytest.mark.parametrize("mode", ["m2_cr", "m2_eedf"])
def test_cr_source_reused_by_array_and_scanner(mode: str, tmp_path: Path, monkeypatch) -> None:
    svc = VirtualLabService(Path(__file__).resolve().parents[1], tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)
    presets = client.get("/api/scene-lab/virtual/presets").json()
    if not presets["m2_eedf_available" if mode == "m2_eedf" else "m2_available"]:
        pytest.skip("local M2 source tables unavailable")
    conditions = {
        "electron_density_m3": 1e16, "neutral_argon_density_m3": 1e21,
        "beta_1s4": 0.01, "beta_1s2": 0.1,
    }
    physics = {"species_mode": mode, "source_min_nm": 744.0, "source_max_nm": 756.0}
    if mode == "m2_eedf":
        physics["eedf"] = {
            **conditions, "energy_gap_convention": "atomic_gap", "energy_eV": [0.0, 20.0, 40.0],
            "probability_per_eV": [0.0, 0.05, 0.0], "omitted_probability": 0.0,
            "description": "synthetic triangular distribution for the integration test",
        }
    else:
        physics["maxwellian"] = conditions
    synthesized = client.post("/api/scene-lab/virtual/synthesize", json=physics)
    assert synthesized.status_code == 200, synthesized.text
    source = synthesized.json()
    assert source["review_status"] == (
        "unreviewed" if mode == "m2_eedf" else "simulation_assumption_only"
    )
    assert source["source_sha256_by_role"]
    assert max(source["spectrum"]["emergent_W_m2_sr_nm"]) > 0
    for preset_id in ("array-standard-v08", "scanning-sr430-parametric-v08"):
        preset = next(p for p in presets["builtin_presets"] if p["config_id"] == preset_id)
        response = client.post("/api/scene-lab/virtual/observe", json={
            "physics_cache_id": source["physics_cache_id"], "physics": physics,
            "require_cached": True,
            "instrument": {**preset, "band_min_nm": 747.0, "band_max_nm": 753.0},
        })
        assert response.status_code == 200, response.text
        observed = response.json()
        assert observed["spectrum_sha256"] == source["spectrum_sha256"]
        assert observed["review_status"] == source["review_status"]
        assert observed["source_sha256_by_role"] == source["source_sha256_by_role"]
        assert observed["kinetics_recomputed"] is False
        assert max(observed["expected_observation"]) > 0


def test_virtual_lab_presets_synthesize_cached_observe_derive_and_config_replay(
    tmp_path: Path, monkeypatch
) -> None:
    svc = VirtualLabService(
        source_root=Path(__file__).resolve().parents[1],
        runs_root=tmp_path / "runs",
    )
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)

    # 1. Presets include ideal, array, scanning SR430, and optional SR-500i profile
    r_pre = client.get("/api/scene-lab/virtual/presets")
    assert r_pre.status_code == 200
    pre = r_pre.json()
    assert pre["n2_sps_available"] is True
    assert pre["hardware_profile_available"] is True
    preset_ids = {p["config_id"] for p in pre["builtin_presets"]}
    assert "ideal-physical-off" in preset_ids
    assert "array-standard-v08" in preset_ids
    assert "scanning-sr430-parametric-v08" in preset_ids

    # 2. Instrument-free physical synthesis (N2 SPS works with zero local raw NIST data)
    r_syn = client.post(
        "/api/scene-lab/virtual/synthesize",
        json={
            "species_mode": "n2_sps",
            "source_min_nm": 333.0,
            "source_max_nm": 382.0,
            "source_sampling_fwhm_nm": 0.08,
            "n2_rotational_temperature_K": 650.0,
            "n2_upper_v0_column_density_m2": 2.0e14,
        },
    )
    assert r_syn.status_code == 200, r_syn.text
    syn = r_syn.json()
    cache_id = syn["physics_cache_id"]
    spec_sha = syn["spectrum_sha256"]
    assert len(cache_id) == 12
    assert syn["experimental_validation"] is False

    # 3. Observe with instrument OFF (reusing cache -> kinetics_recomputed=False)
    r_off = client.post(
        "/api/scene-lab/virtual/observe",
        json={"physics_cache_id": cache_id, "instrument_enabled": False},
    )
    assert r_off.status_code == 200, r_off.text
    off_data = r_off.json()
    assert off_data["kinetics_recomputed"] is False
    assert off_data["spectrum_sha256"] == spec_sha
    assert off_data["capability_level"] == "ideal_physical_only"
    assert off_data["instrument_enabled"] is False

    # 4. Switch to parametric array instrument (reusing exact same cached spectrum!)
    arr_preset = next(
        p for p in pre["builtin_presets"] if p["config_id"] == "array-standard-v08"
    )
    arr_cfg = {**arr_preset, "band_min_nm": 334.0, "band_max_nm": 381.0, "n_channels": 120}
    r_arr = client.post(
        "/api/scene-lab/virtual/observe",
        json={
            "physics_cache_id": cache_id,
            "instrument_enabled": True,
            "instrument": arr_cfg,
            "random_seed": 123,
        },
    )
    assert r_arr.status_code == 200, r_arr.text
    arr_data = r_arr.json()
    assert arr_data["kinetics_recomputed"] is False
    assert arr_data["spectrum_sha256"] == spec_sha
    assert arr_data["capability_level"] == "synthetic_absolute_counts"
    assert arr_data["sampled_observation"] is not None
    assert arr_data["spectrum"]["convolved_W_m2_sr_nm"] is not None
    assert arr_data["parameter_roles"]["entrance_slit_um"] == "identity_only"
    assert any("小于 0.25 nm" in note for note in arr_data["applicability_notes"])

    # Strongly resolved N2 source uses the existing independent triplet solver.
    r_triplet = client.post("/api/scene-lab/virtual/observe", json={
        "physics": {
            "species_mode": "n2_triplet",
            "source_min_nm": 333.0,
            "source_max_nm": 382.0,
            "n2_rotational_temperature_K": 650.0,
        },
        "instrument_enabled": True,
        "instrument": arr_cfg,
    })
    assert r_triplet.status_code == 200, r_triplet.text
    triplet = r_triplet.json()
    assert triplet["species_mode"] == "n2_triplet"
    assert triplet["spectrum_sha256"] != spec_sha
    assert triplet["line_counts"]["N2 SPS triplet (v'=0)"] > 0
    assert triplet["applicability_notes"] == []
    assert triplet["experimental_validation"] is False

    changed = client.post("/api/scene-lab/virtual/observe", json={
        "physics_cache_id": cache_id,
        "physics": {
            "species_mode": "n2_sps", "source_min_nm": 333.0, "source_max_nm": 382.0,
            "source_sampling_fwhm_nm": 0.08, "n2_rotational_temperature_K": 700.0,
        },
        "instrument_enabled": False,
    })
    assert changed.status_code == 422
    assert "物理输入与缓存不一致" in changed.json()["detail"]

    # 5. Path B optics derivation endpoint
    r_opt = client.post(
        "/api/scene-lab/virtual/derive-optics",
        json={
            "groove_density_lines_per_mm": 1200.0,
            "diffraction_order": 1,
            "focal_length_m": 0.4965,
            "f_number": 6.5,
            "reference_wavelength_nm": 357.0,
            "entrance_slit_um": 50.0,
        },
    )
    assert r_opt.status_code == 200, r_opt.text
    opt = r_opt.json()
    assert opt["estimated_fwhm_nm"]["source"] == "physics_estimated"
    assert opt["geometric_etendue_m2_sr"]["source"] == "unknown"
    source_optics = client.post("/api/scene-lab/virtual/derive-optics-for-source", json={
        "source_min_nm": 332.0,
        "source_max_nm": 382.0,
        "geometry": pre["grating_defaults"],
    })
    assert source_optics.status_code == 200, source_optics.text
    source_result = source_optics.json()
    assert source_result.pop("evaluated_geometry") == {
        **pre["grating_defaults"], "reference_wavelength_nm": 357.0,
    }
    assert source_result == opt

    # 6. Save & reload custom instrument config + reject invalid ID
    r_save = client.post(
        "/api/scene-lab/virtual/configs",
        json={"config_id": "my-n2-array", "config": arr_cfg},
    )
    assert r_save.status_code == 200, r_save.text
    saved = r_save.json()
    assert saved["config"]["config_id"] == saved["config_id"] == "my-n2-array"
    r_load = client.get("/api/scene-lab/virtual/configs/my-n2-array")
    assert r_load.status_code == 200
    assert r_load.json()["config_sha256"] == saved["config_sha256"]
    assert r_load.json()["config"] == saved["config"]

    r_bad = client.get("/api/scene-lab/virtual/configs/..evil")
    assert r_bad.status_code == 422


def test_virtual_lab_security_and_error_guards(tmp_path: Path, monkeypatch) -> None:
    svc = VirtualLabService(
        source_root=Path(__file__).resolve().parents[1],
        runs_root=tmp_path / "runs",
    )
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    client = TestClient(app)

    # 1. GET missing config returns 404 and does NOT create configs_root directory (R6)
    r_miss = client.get("/api/scene-lab/virtual/configs/does-not-exist")
    assert r_miss.status_code == 404
    assert not svc.configs_root.exists()

    # 2. Unknown physics_cache_id without inline physics -> 404 (R8)
    r_404 = client.post(
        "/api/scene-lab/virtual/observe",
        json={"physics_cache_id": "a" * 12, "instrument_enabled": False},
    )
    assert r_404.status_code == 404

    cache_miss = {
        "physics_cache_id": "a" * 12,
        "physics": {"species_mode": "n2_sps", "source_min_nm": 333.0, "source_max_nm": 382.0},
        "instrument_enabled": False,
    }
    strict = client.post(
        "/api/scene-lab/virtual/observe", json={**cache_miss, "require_cached": True},
    )
    assert strict.status_code == 404
    fallback = client.post("/api/scene-lab/virtual/observe", json=cache_miss)
    assert fallback.status_code == 200, fallback.text
    assert fallback.json()["kinetics_recomputed"] is True

    # 3. Bool coercion rejected on numeric physics & random_seed fields (R5)
    r_bool_phys = client.post(
        "/api/scene-lab/virtual/synthesize",
        json={"species_mode": "n2_sps", "n2_rotational_temperature_K": True},
    )
    assert r_bool_phys.status_code == 422

    r_bool_seed = client.post(
        "/api/scene-lab/virtual/observe",
        json={
            "physics": {
                "species_mode": "n2_sps",
                "source_min_nm": 333.0,
                "source_max_nm": 382.0,
            },
            "instrument_enabled": False,
            "random_seed": True,
        },
    )
    assert r_bool_seed.status_code == 422

    # 4. Transient instrument rejected on steady /observe -> 422 (R8)
    r_tr = client.post(
        "/api/scene-lab/virtual/observe",
        json={
            "physics": {
                "species_mode": "n2_sps",
                "source_min_nm": 333.0,
                "source_max_nm": 382.0,
            },
            "instrument_enabled": True,
            "instrument": {
                "config_id": "tr-bad",
                "label": "Transient ICCD",
                "mode": "parametric",
                "kind": "gated_intensified_array",
                "band_min_nm": 334.0,
                "band_max_nm": 380.0,
                "requires_transient_source": True,
                "gate_width_s": {"value": 1e-5, "unit": "s", "source": "user_defined"},
                "intensifier_gain": {
                    "value": 10.0,
                    "unit": "counts/photoelectron",
                    "source": "user_defined",
                },
            },
        },
    )
    assert r_tr.status_code == 422

    # 5. POST /configs invalid config_id rejected -> 422 (R8)
    r_bad_post = client.post(
        "/api/scene-lab/virtual/configs",
        json={
            "config_id": "../escape",
            "config": {
                "config_id": "ok-id",
                "label": "Ideal",
                "mode": "ideal",
                "kind": "ideal_spectrum",
                "band_min_nm": 334.0,
                "band_max_nm": 380.0,
            },
        },
    )
    assert r_bad_post.status_code == 422

    # 6. Symlink check on configs_root rejects save/load cleanly with 422 (R6)
    def _raise_symlink(_path: Path) -> None:
        raise ValueError("symlink rejected")

    monkeypatch.setattr("backend.virtual_lab.reject_linked_path", _raise_symlink)
    r_sym = client.get("/api/scene-lab/virtual/configs/valid-name")
    assert r_sym.status_code == 422
    assert str(tmp_path) not in r_sym.text

