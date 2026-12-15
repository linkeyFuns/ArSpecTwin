"""R8 regressions for applicability, state identity, and the abundance display."""

from __future__ import annotations

from math import nextafter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from arspectwin.instrument.virtual_twin import (
    TrackedParameter,
    VirtualInstrumentConfig,
    builtin_virtual_instrument_presets,
)
from arspectwin.simulate.capability_registry import resolve_capability_record
from arspectwin.simulate.scientific_spec import ScientificModelSpec
from backend.main import app
from backend.virtual_lab import VirtualLabService, VirtualPhysicsRequest, _entry_identity
from scripts.audit_package_imports import cyclic_import_edges

ROOT = Path(__file__).resolve().parents[1]
URL = "/api/scene-lab/virtual"


@pytest.mark.parametrize(
    ("kind", "value", "expected"),
    [
        ("density_ratio", 0.0, 0.0), ("density_ratio", 1e-12, 1e-12 / (1 + 1e-12)),
        ("density_ratio", 0.5, 1 / 3), ("density_ratio", 1.0, 0.5),
        ("density_ratio", 10.0, 10 / 11), ("ionization_fraction", 0.99, 99.0),
        ("ionization_fraction", nextafter(1.0, 0.0), float(2**53 - 1)),
    ],
)
def test_abundance_conversion_round_trip(kind: str, value: float, expected: float) -> None:
    client = TestClient(app)
    endpoint = f"{URL}/convert-ar-ii-abundance"
    response = client.post(endpoint, json={"kind": kind, "value": value})
    assert response.status_code == 200, response.text
    converted = response.json()
    assert converted["kind"] != kind
    assert converted["value"] == pytest.approx(expected, rel=2e-15, abs=0.0)
    inverse = client.post(endpoint, json=converted)
    assert inverse.status_code == 200, inverse.text
    assert inverse.json()["kind"] == kind
    assert inverse.json()["value"] == pytest.approx(value, rel=2e-15, abs=0.0)


@pytest.mark.parametrize("value", [-0.1, 1.0, True])
def test_abundance_conversion_rejects_invalid_fraction(value: object) -> None:
    response = TestClient(app).post(
        f"{URL}/convert-ar-ii-abundance", json={"kind": "ionization_fraction", "value": value},
    )
    assert response.status_code == 422


@pytest.mark.parametrize("ratio", [1e12, float(2**53 + 2), 1e16])
def test_abundance_conversion_rejects_ratio_without_faithful_round_trip(ratio: float) -> None:
    response = TestClient(app).post(
        f"{URL}/convert-ar-ii-abundance", json={"kind": "density_ratio", "value": ratio},
    )
    assert response.status_code == 422
    assert "cannot be faithfully represented" in response.text


def test_observe_rejects_partially_outside_n2_valid_domain(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "backend.routers.scene_lab.virtual_lab_service", VirtualLabService(ROOT, tmp_path)
    )
    client = TestClient(app)
    physics = {"species_mode": "n2_sps", "source_min_nm": 300.0, "source_max_nm": 450.0}
    instrument = VirtualInstrumentConfig(
        config_id="edge", label="Edge array", kind="array_spectrometer",
        mode="parametric", band_min_nm=410.0, band_max_nm=430.0,
    ).model_dump(mode="json")
    request = {"physics": physics, "instrument": instrument}
    preflight = client.post(f"{URL}/check-compatibility", json=request)
    assert preflight.status_code == 200, preflight.text
    checked = preflight.json()
    assert checked["compatible"] is False
    assert any("model_database_valid_nm" in reason for reason in checked["rejection_reasons"])
    observation = client.post(f"{URL}/observe", json=request)
    assert observation.status_code == 422, observation.text
    assert "model_database_valid_nm" in observation.text
    instrument["band_max_nm"] = 420.0
    in_domain = client.post(f"{URL}/check-compatibility", json=request).json()
    assert in_domain["compatible"] is True
    assert in_domain["effective_wavelength_domain_nm"] == [410.0, 420.0]


def test_pmt_preflight_covers_half_band_and_offset() -> None:
    client = TestClient(app)
    physics = {
        "species_mode": "transient_ar_i", "source_min_nm": 744.0, "source_max_nm": 756.0,
        "transient": {"drive": {
            "time_s": [0.0, 80e-6], "electron_temperature_eV": [2.0, 2.0],
            "electron_density_m3": [1e16, 1e16], "neutral_argon_density_m3": 1e21,
            "line_of_sight_m": 0.1,
        }},
    }
    pmt = next(
        config for config in builtin_virtual_instrument_presets()
        if config.kind == "pmt_mcs_time_resolved"
    )
    instrument = pmt.model_copy(update={
        "band_min_nm": 744.2,
        "wavelength_offset_nm": TrackedParameter(value=-0.15, unit="nm", source="user_defined"),
    }).model_dump(mode="json")
    request = {"physics": physics, "instrument": instrument}
    res = client.post(f"{URL}/check-compatibility", json=request)
    assert res.status_code == 200, res.text
    result = res.json()
    assert result["compatible"] is False
    actual_band_nm = result["stage_domains_nm"]["instrument_observation_band_nm"]
    assert actual_band_nm[0] == pytest.approx(743.95)
    instrument["band_min_nm"] = 744.25
    exact_edge = client.post(f"{URL}/check-compatibility", json=request)
    assert exact_edge.status_code == 200, exact_edge.text
    assert exact_edge.json()["compatible"] is True
    assert exact_edge.json()["effective_wavelength_domain_nm"][0] == 744.0

    instrument["ilsf_fwhm_nm"]["valid_wavelength_nm"] = [744.25, 754.0]
    narrowed = client.post(f"{URL}/check-compatibility", json=request)
    assert narrowed.status_code == 200, narrowed.text
    assert narrowed.json()["compatible"] is False
    assert "ilsf_fwhm_nm.valid_wavelength_nm" in narrowed.text
    instrument["ilsf_fwhm_nm"]["valid_wavelength_nm"] = None
    instrument["ilsf_fwhm_nm"]["valid_time_s"] = [8e-6, 56e-6]
    assert client.post(f"{URL}/check-compatibility", json=request).json()["compatible"] is True
    instrument["trigger_jitter_sigma_s"]["value"] = 1e-6
    delayed = client.post(f"{URL}/check-compatibility", json=request)
    assert delayed.status_code == 200, delayed.text
    assert delayed.json()["compatible"] is False
    assert "ilsf_fwhm_nm.valid_time_s" in delayed.text
    instrument["bin_width_s"]["value"] = 1e308
    overflow = client.post(f"{URL}/check-compatibility", json=request)
    assert overflow.status_code == 200, overflow.text
    assert overflow.json()["compatible"] is False
    assert "PMT gate interval must be finite" in overflow.text
    instrument["bin_width_s"]["value"] = 1e-21
    collapsed = client.post(f"{URL}/check-compatibility", json=request)
    assert collapsed.status_code == 200, collapsed.text
    assert collapsed.json()["compatible"] is False
    assert "strictly increasing" in collapsed.text


@pytest.mark.parametrize(
    ("mode", "false_preset"),
    [("ar_i", "ar_i_ar_ii"), ("n2_sps", "n2_triplet"), ("n2_triplet", "n2_sps")],
)
def test_preset_must_match_inferred_physics(mode: str, false_preset: str) -> None:
    req = VirtualPhysicsRequest.model_validate({"species_mode": mode})
    payload = req.resolve_scientific_spec().model_dump(mode="json")
    with pytest.raises(ValidationError, match="does not match science"):
        ScientificModelSpec.model_validate({**payload, "preset_id": false_preset})
    inferred = ScientificModelSpec.model_validate({**payload, "preset_id": None})
    assert resolve_capability_record(inferred).preset_id == mode


def test_explicit_doppler_temperature_cannot_fall_back() -> None:
    payload = VirtualPhysicsRequest(species_mode="ar_i").resolve_scientific_spec().model_dump(
        mode="json",
    )
    del payload["radiation_structure"]["gas_temperature_K"]
    res = TestClient(app).post(f"{URL}/synthesize", json={
        "species_mode": "ar_i", "scientific_spec": payload, "gas_temperature_K": 1200.0,
    })
    assert res.status_code == 422
    assert "requires explicit gas_temperature_K" in res.text


@pytest.mark.local_raw_data
def test_doppler_temperature_drives_identity_and_spectrum(tmp_path: Path) -> None:
    svc = VirtualLabService(ROOT, tmp_path)
    if not svc._species_available("Ar I"):
        pytest.skip("local NIST Ar I table unavailable")
    payload = VirtualPhysicsRequest(
        species_mode="ar_i", source_min_nm=744.0, source_max_nm=756.0,
    ).resolve_scientific_spec().model_dump(mode="json")

    def request(inner: float, outer: float) -> VirtualPhysicsRequest:
        payload["radiation_structure"]["gas_temperature_K"] = inner
        return VirtualPhysicsRequest(
            species_mode="ar_i", gas_temperature_K=outer,
            scientific_spec=ScientificModelSpec.model_validate(payload),
        )

    cold = svc._synthesize_entry(request(400, 1200))
    hot = svc._synthesize_entry(request(1200, 1200))
    outer_changed = svc._synthesize_entry(request(400, 2000))
    assert _entry_identity(cold).physical_state_sha256 != _entry_identity(hot).physical_state_sha256
    assert cold.spectrum_sha256 != hot.spectrum_sha256
    assert _entry_identity(cold) == _entry_identity(outer_changed)
    assert cold.spectrum_sha256 == outer_changed.spectrum_sha256


def test_scc_guard_rejects_replacement_and_expansion_but_accepts_shrinkage() -> None:
    allowed = cyclic_import_edges({"a": {"b"}, "b": {"a", "c"}, "c": {"b"}})
    assert not cyclic_import_edges({"a": {"b"}, "b": {"a"}, "c": set()}) - allowed
    assert cyclic_import_edges(
        {"a": {"b"}, "b": {"c"}, "c": {"d"}, "d": {"a"}},
    ) - allowed == {("c", "d"), ("d", "a")}
    assert cyclic_import_edges({"d": {"e"}, "e": {"d"}}) - allowed == {("d", "e"), ("e", "d")}
    assert cyclic_import_edges({"a": {"c"}, "b": set(), "c": {"a"}}) - allowed == {
        ("a", "c"), ("c", "a"),
    }
