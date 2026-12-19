"""Active instrument evidence and explicitly historical calibration records."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from arspectwin.instrument.virtual_twin import TrackedParameter, VirtualInstrumentConfig
from backend.main import app
from backend.runs import PROJECT_ROOT
from backend.virtual_lab import ScientificObservationRequest, VirtualLabService


def test_active_parameter_serialization_does_not_backfill_history() -> None:
    active = TrackedParameter(value=0.12, unit="nm", source="preset")
    assert "previous_evidence" not in active.model_dump(mode="json")
    assert "previous_evidence" not in active.model_dump_json()
    with pytest.raises(ValidationError, match="requires a reference"):
        TrackedParameter(value=0.12, unit="nm", source="literature")
    cited = TrackedParameter(
        value=0.12, unit="nm", source="literature", source_ref="software fixture reference",
    )
    assert cited.source == "literature"


def test_old_calibration_domain_and_review_stay_in_previous_evidence() -> None:
    calibrated = TrackedParameter(
        value=0.12, unit="nm", source="calibrated", source_ref="software fixture",
        uncertainty=0.001, valid_wavelength_nm=(400.0, 420.0),
        is_assumption=False, reviewed=True,
    )
    override = TrackedParameter.model_validate({
        "value": 0.3,
        "unit": "nm",
        "source": "user_defined",
        "previous_evidence": calibrated.model_dump(),
    })
    assert override.is_assumption and not override.reviewed
    assert override.source_ref == ""
    assert override.valid_wavelength_nm is None and override.uncertainty is None
    restored = TrackedParameter.model_validate_json(override.model_dump_json())
    assert restored == override
    history = restored.previous_evidence
    assert history is not None and history.reviewed and history.value == 0.12
    with pytest.raises(ValidationError, match="mode='calibrated' requires"):
        VirtualInstrumentConfig.model_validate({
            "config_id": "test-evidence",
            "label": "Software fixture",
            "mode": "calibrated",
            "kind": "array_spectrometer",
            "band_min_nm": 400.0,
            "band_max_nm": 420.0,
            "n_channels": 128,
            "ilsf_fwhm_nm": override,
            "wavelength_offset_nm": TrackedParameter(
                value=0.0, unit="nm", source="calibrated", reviewed=True, is_assumption=False,
            ),
        })


def test_sweep_preflight_checks_numerical_options_for_the_actual_operator() -> None:
    client = TestClient(app)
    endpoint = "/api/scene-lab/virtual"
    presets = client.get(f"{endpoint}/presets").json()
    template = next(p for p in presets["preset_templates"] if p["preset_id"] == "n2_sps")
    response = client.get(f"{endpoint}/preset-spec/{template['template_id']}")
    assert response.status_code == 200
    spec = response.json()
    options = client.post(f"{endpoint}/spec/sweep-axes", json=spec)
    assert options.status_code == 200
    (axis,) = options.json()
    assert axis["parameter"] == "n2_rotational_temperature_K"
    assert axis["field_path"] == "population_model.rotational_temperature_K"
    assert axis["minimum"] == 150.0 and axis["maximum"] == 3000.0
    config = next(p for p in presets["builtin_presets"] if p["config_id"] == "array-standard-v08")
    config.update(band_min_nm=335.0, band_max_nm=378.0)
    blocked = client.post(f"{endpoint}/sweep", json={
        "scientific_spec": spec,
        "numerical_options": {"source_grid_points": 256},
        "parameter": "n2_rotational_temperature_K",
        "values": [650.0, 750.0],
        "instruments": [config],
    })
    assert blocked.status_code == 422
    assert "numerical_options.source_grid_points" in blocked.json()["detail"]

    invalid = client.post(f"{endpoint}/sweep", json={
        "scientific_spec": spec,
        "parameter": axis["parameter"],
        "values": [650.0, axis["maximum"] + 1.0],
        "instruments": [config],
    })
    assert invalid.status_code == 422
    assert "rotational_temperature_K" in invalid.text

    wrong_model = client.post(f"{endpoint}/sweep", json={
        "scientific_spec": spec,
        "parameter": "excitation_temperature_eV",
        "values": [1.0, 2.0],
        "instruments": [config],
    })
    assert wrong_model.status_code == 422
    assert "unsupported sweep parameter" in wrong_model.text


def test_sweep_axes_follow_continuum_and_stark_electron_consumption() -> None:
    client = TestClient(app)
    endpoint = "/api/scene-lab/virtual"
    response = client.get(f"{endpoint}/preset-spec/ar_discharge_dcms")
    assert response.status_code == 200
    spec = response.json()
    radiation = spec["radiation_structure"]
    electron_axes = {"electron_density_m3", "electron_temperature_eV"}

    def axis_names() -> set[str]:
        response = client.post(f"{endpoint}/spec/sweep-axes", json=spec)
        assert response.status_code == 200, response.text
        return {axis["parameter"] for axis in response.json()}

    assert electron_axes <= axis_names()
    radiation.update(
        include_stark_broadening=False, include_continuum=False,
        electron_density_m3=None, electron_temperature_eV=None,
    )
    assert electron_axes.isdisjoint(axis_names())
    radiation.update(
        broadening_mode="doppler_gas_temperature", include_stark_broadening=True,
        include_continuum=True, electron_density_m3=5.0e16, electron_temperature_eV=2.0,
    )
    assert electron_axes <= axis_names()
    radiation.update(include_free_free=False, include_free_bound=False)
    assert electron_axes.isdisjoint(axis_names())
    check = client.post(f"{endpoint}/spec/check-compatibility", json={"scientific_spec": spec})
    assert check.status_code == 200 and check.json()["compatible"] is False
    assert any("至少一个" in reason for reason in check.json()["rejection_reasons"])


def test_vacuum_continuum_density_boundary_matches_axes_preflight_and_execution() -> None:
    client = TestClient(app)
    endpoint = "/api/scene-lab/virtual"
    spec = client.get(f"{endpoint}/preset-spec/ar_discharge_dcms").json()
    spec["transfer_model"] = {"mode": "optically_thin", "self_absorption_mode": "none"}
    rep = spec["spectral_representation"]
    rep.update(wavelength_medium="vacuum", source_min_nm=690.0, source_max_nm=850.0)
    rad = spec["radiation_structure"]
    rad["electron_density_m3"] = 0.0
    reason = "requested vacuum continuum requires positive electron density"

    axes = client.post(f"{endpoint}/spec/sweep-axes", json=spec)
    (density_axis,) = axes.json()
    assert axes.status_code == 200 and density_axis["parameter"] == "electron_density_m3"
    assert density_axis["minimum"] == 0.0 and density_axis["exclusive_minimum"]
    body = {"scientific_spec": spec}
    preflight = client.post(f"{endpoint}/spec/check-compatibility", json=body).json()
    assert not preflight["compatible"] and reason in preflight["rejection_reasons"]
    synthesis = client.post(f"{endpoint}/spec/synthesize", json=body)
    assert synthesis.status_code == 422 and reason in synthesis.json()["detail"]
    presets = client.get(f"{endpoint}/presets").json()["builtin_presets"]
    config = next(p for p in presets if p["config_id"] == "array-standard-v08")
    config.update(band_min_nm=700.0, band_max_nm=840.0)
    sweep = client.post(f"{endpoint}/sweep", json={
        **body, "parameter": "electron_density_m3", "values": [5e16, 0.0],
        "instruments": [config],
    })
    assert sweep.status_code == 422 and reason in sweep.json()["detail"]

    rad["electron_density_m3"] = 5e16
    assert client.post(f"{endpoint}/spec/check-compatibility", json=body).json()["compatible"]
    vacuum_axes = client.post(f"{endpoint}/spec/sweep-axes", json=spec).json()
    assert len(vacuum_axes) > 1
    vacuum_density = next(a for a in vacuum_axes if a["parameter"] == "electron_density_m3")
    assert vacuum_density["exclusive_minimum"]
    rad["photon_energy_convention"] = "hc_over_tabulated_wavelength"
    wrong_convention = client.post(f"{endpoint}/spec/check-compatibility", json=body).json()
    assert not wrong_convention["compatible"]
    assert "native vacuum plasma forward requires the level-energy convention" in (
        wrong_convention["rejection_reasons"]
    )

    rep["wavelength_medium"] = "air"
    rad["electron_density_m3"] = 0.0
    assert client.post(f"{endpoint}/spec/check-compatibility", json=body).json()["compatible"]
    air_axes = client.post(f"{endpoint}/spec/sweep-axes", json=spec).json()
    air_density = next(a for a in air_axes if a["parameter"] == "electron_density_m3")
    assert air_density["minimum"] == 0.0 and not air_density["exclusive_minimum"]


def test_unsupported_molecular_broadening_advertises_no_sweep_axis() -> None:
    client = TestClient(app)
    endpoint = "/api/scene-lab/virtual"
    spec = client.get(f"{endpoint}/preset-spec/n2_sps").json()
    spec["radiation_structure"].update(
        broadening_mode="doppler_gas_temperature", gas_temperature_K=650.0, gaussian_sigma_m=None,
    )
    axes = client.post(f"{endpoint}/spec/sweep-axes", json=spec)
    assert axes.status_code == 200 and axes.json() == []
    body = {"scientific_spec": spec}
    preflight = client.post(f"{endpoint}/spec/check-compatibility", json=body).json()
    assert not preflight["compatible"]
    assert any("broadening_mode" in reason for reason in preflight["rejection_reasons"])
    synthesis = client.post(f"{endpoint}/spec/synthesize", json=body)
    assert synthesis.status_code == 422 and "broadening_mode" in synthesis.json()["detail"]
    presets = client.get(f"{endpoint}/presets").json()["builtin_presets"]
    config = next(p for p in presets if p["config_id"] == "array-standard-v08")
    config.update(band_min_nm=335.0, band_max_nm=378.0)
    sweep = client.post(f"{endpoint}/sweep", json={
        **body, "parameter": "gas_temperature_K", "values": [600.0, 700.0],
        "instruments": [config],
    })
    assert sweep.status_code == 422 and "broadening_mode" in sweep.json()["detail"]


def test_cached_observation_checks_explicit_numerical_options_and_restores_the_used_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    lab = VirtualLabService(PROJECT_ROOT, tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", lab)
    client = TestClient(app)
    endpoint = "/api/scene-lab/virtual"
    spec = client.get(f"{endpoint}/preset-spec/n2_sps").json()
    synthesis = client.post(f"{endpoint}/spec/synthesize", json={
        "scientific_spec": spec,
        "numerical_options": {"source_sampling_fwhm_nm": 0.14},
        "persistence_options": {"save_artifacts": True},
    })
    assert synthesis.status_code == 200, synthesis.text
    result = synthesis.json()
    cached = {"physics_cache_id": result["physics_cache_id"], "require_cached": True}
    observation = client.post(f"{endpoint}/spec/observe", json=cached)
    assert observation.status_code == 200 and not observation.json()["kinetics_recomputed"]
    mismatch = client.post(f"{endpoint}/spec/observe", json={
        **cached, "numerical_options": {"source_grid_points": 501},
    })
    assert mismatch.status_code == 422 and "数值选项与缓存不一致" in mismatch.json()["detail"]
    matching = client.post(f"{endpoint}/spec/observe", json={
        **cached, "numerical_options": {"source_sampling_fwhm_nm": 0.14},
    })
    assert matching.status_code == 200 and not matching.json()["kinetics_recomputed"]
    restored = client.get(f"{endpoint}/runs/{result['run_id']}/configuration")
    assert restored.status_code == 200, restored.text
    payload = restored.json()
    assert payload["numerical_options"]["source_sampling_fwhm_nm"] == 0.14
    assert payload["scientific_spec"]["spectral_representation"]["source_sampling_fwhm_nm"] == 0.14


def test_source_derived_bandpass_is_rejected_at_a_different_reference_wavelength() -> None:
    client = TestClient(app)
    endpoint = "/api/scene-lab/virtual"
    presets = client.get(f"{endpoint}/presets").json()
    config = next(p for p in presets["builtin_presets"] if p["config_id"] == "array-standard-v08")
    derived = client.post(f"{endpoint}/derive-optics-for-source", json={
        "source_min_nm": 333.0, "source_max_nm": 381.0,
        "geometry": {
            **presets["grating_defaults"], "source_ref": "workbench_source_window_grating",
        },
    })
    assert derived.status_code == 200, derived.text
    optics = derived.json()
    config.update(
        band_min_nm=335.0, band_max_nm=378.0,
        optics_geometry=optics["evaluated_geometry"], ilsf_fwhm_nm=optics["slit_bandpass_nm"],
    )
    spec = client.get(f"{endpoint}/preset-spec/n2_sps").json()
    window = spec["spectral_representation"]
    body = {"scientific_spec": spec, "instrument": config}
    window.update(source_min_nm=333.0, source_max_nm=381.0)
    assert client.post(f"{endpoint}/spec/check-compatibility", json=body).json()["compatible"]
    window["source_max_nm"] = 385.0
    preflight = client.post(f"{endpoint}/spec/check-compatibility", json=body).json()
    assert not preflight["compatible"]
    assert any("参考波长" in reason for reason in preflight["rejection_reasons"])
    observe = client.post(f"{endpoint}/spec/observe", json=body)
    assert observe.status_code == 422 and "参考波长" in observe.json()["detail"]


def test_unreferenced_legacy_bandpass_is_archived_but_blocked_for_new_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    lab = VirtualLabService(PROJECT_ROOT, tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", lab)
    client = TestClient(app)
    endpoint = "/api/scene-lab/virtual"
    presets = client.get(f"{endpoint}/presets").json()
    config = next(p for p in presets["builtin_presets"] if p["config_id"] == "array-standard-v08")
    config.update(band_min_nm=335.0, band_max_nm=378.0, optics_geometry=None)
    config["ilsf_fwhm_nm"].update(value=0.082, source="physics_estimated", source_ref="")
    spec = client.get(f"{endpoint}/preset-spec/n2_sps").json()
    body = {"scientific_spec": spec, "instrument": config}

    preflight = client.post(f"{endpoint}/spec/check-compatibility", json=body)
    assert preflight.status_code == 200 and not preflight.json()["compatible"]
    assert any("缺少来源和参考波长" in item for item in preflight.json()["rejection_reasons"])
    response = client.post(f"{endpoint}/spec/observe", json=body)
    assert response.status_code == 422
    sweep = client.post(f"{endpoint}/sweep", json={
        "scientific_spec": spec, "parameter": "n2_rotational_temperature_K",
        "values": [650.0, 750.0], "instruments": [config],
    })
    assert sweep.status_code == 422 and "缺少来源和参考波长" in sweep.json()["detail"]

    # Construct a historical archive with the pre-V0.9.3 acceptance behavior.
    saved = lab.observe_spec(ScientificObservationRequest.model_validate({
        **body, "persistence_options": {"save_artifacts": True},
    }), replaying_archive=True)
    restored = client.get(f"{endpoint}/runs/{saved.run_id}/configuration")
    assert restored.status_code == 200
    fwhm = restored.json()["instrument"]["ilsf_fwhm_nm"]
    assert fwhm["value"] == 0.082 and fwhm["source"] == "physics_estimated"
    replayed = client.post(f"{endpoint}/runs/{saved.run_id}/replay")
    assert replayed.status_code == 200 and replayed.json()["replay_matched"]
