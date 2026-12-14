"""Backend HTTP tests for V08-D unified virtual instrument lab (/api/scene-lab/virtual/*)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.virtual_lab import VirtualLabService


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

    # 6. Save & reload custom instrument config + reject invalid ID
    r_save = client.post(
        "/api/scene-lab/virtual/configs",
        json={"config_id": "my-n2-array", "config": arr_cfg},
    )
    assert r_save.status_code == 200, r_save.text
    saved = r_save.json()
    r_load = client.get("/api/scene-lab/virtual/configs/my-n2-array")
    assert r_load.status_code == 200
    assert r_load.json()["config_sha256"] == saved["config_sha256"]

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

