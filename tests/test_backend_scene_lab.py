"""Backend tests for the Virtual Spectroscopy Lab (/api/scene-lab)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml
from fastapi.testclient import TestClient

from arspectwin.atomic.io import file_sha256
from backend.main import app
from backend.routers import scene_lab as scene_lab_router
from backend.scene_lab import SceneLabService

_VAC_HEADER = (
    "obs_wl_vac(nm)\tritz_wl_vac(nm)\tAki(s^-1)\tEi(eV)\tEk(eV)\t"
    "conf_i\tterm_i\tJ_i\tg_i\tconf_k\tterm_k\tJ_k\tg_k\n"
)
_AR_I_TSV = (
    _VAC_HEADER
    + "811.754\t811.754\t3.31e7\t11.548354\t13.075715\t"
    + "3p5.4s\t2[3/2]*\t2\t5\t3p5.4p\t2[5/2]\t3\t7\n"
    + "810.592\t810.592\t2.50e7\t11.623592\t13.153143\t"
    + "3p5.4s\t2[3/2]*\t1\t3\t3p5.4p\t2[3/2]\t1\t3\n"
)
_AR_II_TSV = (
    _VAC_HEADER
    + "812.050\t812.050\t1.20e7\t16.406\t17.933\t3p4.4s\t4P\t5/2\t6\t3p4.4p\t4D*\t7/2\t8\n"
)


def _write_fixture_source(root: Path, species: str, manifest_name: str, tsv_text: str) -> None:
    raw_dir = root / "data" / "raw"
    manifest_dir = root / "data" / "manifests"
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest_dir.mkdir(parents=True, exist_ok=True)
    slug = species.lower().replace(" ", "_")
    raw_path = raw_dir / f"fixture_{slug}_vac.tsv"
    raw_path.write_text(tsv_text, encoding="utf-8")
    payload = {
        "schema_version": "1.0.0",
        "manifest_id": f"fixture-{slug}-vac",
        "review_status": "machine_parsed_pending_human_review",
        "source": {
            "name": "NIST Atomic Spectra Database",
            "database_version": "5.12-fixture",
            "species": species,
            "access_date": "2026-12-12",
            "url": "https://physics.nist.gov/PhysRefData/ASD/lines_form.html",
            "rights_status": "review_required_before_redistribution_or_commercial_use",
        },
        "raw_artifact": {
            "path": f"data/raw/{raw_path.name}",
            "sha256": file_sha256(raw_path).removeprefix("sha256:"),
            "tracked_in_release": False,
        },
        "query_scope": {
            "wavelength_medium": "vacuum",
            "wavelength_unit": "nm",
            "wavelength_range_nm": None,
            "energy_unit": "eV",
            "line_selection": "all_listed_lines",
        },
    }
    (manifest_dir / manifest_name).write_text(
        yaml.safe_dump(payload, sort_keys=False), encoding="utf-8"
    )


@pytest.fixture()
def lab_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, Path]:
    _write_fixture_source(
        tmp_path, "Ar I", "ar_i_nist_asd_5.12_full_vacuum_20261211.yaml", _AR_I_TSV
    )
    _write_fixture_source(
        tmp_path, "Ar II", "ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml", _AR_II_TSV
    )
    runs_root = tmp_path / "runs" / "scene-lab"
    monkeypatch.setattr(scene_lab_router, "service", SceneLabService(tmp_path, runs_root))
    return TestClient(app), runs_root


def _base_plasma(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "population_mode": "boltzmann_neutral_gas",
        "excitation_temperature_eV": 0.8,
        "neutral_argon_density_m3": 1e18,
        "line_of_sight_m": 0.05,
        "gas_temperature_K": 400.0,
        "broadening_mode": "doppler_gas_temperature",
        "self_absorption_mode": "none",
        "include_ar_ii": False,
        "wavelength_min_nm": 808.0,
        "wavelength_max_nm": 816.0,
    }
    payload.update(overrides)
    return payload


def _base_request(instrument: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "wavelength_medium": "vacuum",
        "plasma": _base_plasma(),
        "source_domain": {"min_nm": 808.0, "max_nm": 816.0},
        "source_sampling_fwhm_nm": 0.06,
        "instrument": instrument,
    }
    payload.update(overrides)
    return payload


def test_scene_lab_status_reports_presets_and_handles_missing_sources(
    lab_client: tuple[TestClient, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = lab_client
    res = client.get("/api/scene-lab/status")
    assert res.status_code == 200
    body = res.json()
    assert body["available"] is True
    assert body["ar_ii_available"] is True
    assert body["supported_band_nm"] == [190.0, 1150.0]
    preset_ids = {item["preset_id"] for item in body["instrument_presets"]}
    expected_presets = {
        "array-standard",
        "array-fiber-broadband",
        "array-highres-ccd",
        "sr430-standard",
    }
    assert expected_presets <= preset_ids

    empty_root = tmp_path / "empty"
    monkeypatch.setattr(
        scene_lab_router, "service", SceneLabService(empty_root, empty_root / "runs")
    )
    missing_res = client.get("/api/scene-lab/status")
    assert missing_res.status_code == 200
    missing_body = missing_res.json()
    assert missing_body["available"] is False
    assert str(empty_root) not in (missing_body["reason"] or "")
    assert "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml" in (
        missing_body["reason"] or ""
    )

    run_res = client.post(
        "/api/scene-lab/run",
        json=_base_request({"kind": "array", "min_nm": 810.0, "max_nm": 814.0}),
    )
    assert run_res.status_code == 409


def test_scene_lab_shared_exit_spectrum_across_diverse_array_and_sr430_instruments(
    lab_client: tuple[TestClient, Path],
) -> None:
    client, runs_root = lab_client

    default_array = client.post(
        "/api/scene-lab/run",
        json=_base_request({"kind": "array", "min_nm": 810.0, "max_nm": 814.0, "pixels": 64}),
    )
    assert default_array.status_code == 200, default_array.text
    body_default = default_array.json()
    assert body_default["evidence"] == "simulation_assumption_only"
    assert body_default["line_counts"] == {"Ar I": 2, "Ar II": 0}
    assert body_default["observation"]["kind"] == "array"

    custom_array = client.post(
        "/api/scene-lab/run",
        json=_base_request(
            {
                "kind": "array",
                "instrument_label": "user-real-ccd-calib-v1",
                "min_nm": 810.0,
                "max_nm": 814.0,
                "pixels": 64,
                "exposure_s": 0.1,
                "fwhm_nm": 0.12,
                "fwhm_end_nm": 0.18,
                "ilsf_lorentz_fraction": 0.3,
                "response_start": 1.2,
                "response_end": 0.6,
                "conversion_counts_m2_sr_per_joule": 5e5,
                "dark_rate_counts_s": 50.0,
                "read_noise_std_counts": 5.0,
                "full_well_counts": 4.0,
                "adc_bits": 14,
                "nonlinearity_curvature": 0.03,
                "random_seed": 7,
            }
        ),
    )
    assert custom_array.status_code == 200, custom_array.text
    body_custom = custom_array.json()
    assert body_custom["spectrum_sha256"] == body_default["spectrum_sha256"]
    assert body_custom["instrument_sha256"] != body_default["instrument_sha256"]
    assert body_custom["observation"]["stochastic_sample"] is True
    assert any(body_custom["observation"]["saturated_mask"])
    assert not np.allclose(
        body_custom["observation"]["expected_linear_counts"],
        body_default["observation"]["expected_linear_counts"],
    )

    manifest_custom = json.loads(
        (runs_root / body_custom["run_id"] / "output" / "manifest.json").read_text(encoding="utf-8")
    )
    inst_cfg = manifest_custom["instrument_configuration"]["instrument"]
    assert inst_cfg["model_id"] == "user-real-ccd-calib-v1"
    assert inst_cfg["ilsf_fwhm_nm"] == [0.12, 0.18]
    assert inst_cfg["ilsf_lorentz_fraction"] == [0.3, 0.3]
    assert inst_cfg["relative_response"] == [1.2, 0.6]
    assert inst_cfg["adc_bits"] == 14

    sr430_base = client.post(
        "/api/scene-lab/run",
        json=_base_request(
            {
                "kind": "sr430",
                "min_nm": 810.0,
                "max_nm": 814.0,
                "setpoints": 21,
                "passband_nm": 0.15,
                "bin_width_s": 0.005,
                "bin_count": 20,
                "windows": 3,
                "synthetic_test_only": True,
            }
        ),
    )
    assert sr430_base.status_code == 200, sr430_base.text
    body_scan_base = sr430_base.json()
    assert body_scan_base["spectrum_sha256"] == body_default["spectrum_sha256"]
    assert body_scan_base["observation"]["kind"] == "sr430"
    assert body_scan_base["observation"]["sampled_raw_counts"] is None

    sr430_custom = client.post(
        "/api/scene-lab/run",
        json=_base_request(
            {
                "kind": "sr430",
                "instrument_label": "user-monochromator-pmt-v1",
                "grating": 1,
                "entrance_slit_um": 120.0,
                "exit_slit_um": 150.0,
                "min_nm": 810.0,
                "max_nm": 814.0,
                "setpoints": 21,
                "passband_nm": 0.25,
                "bin_width_s": 0.005,
                "bin_count": 20,
                "time_zero_s": 0.01,
                "windows": 5,
                "quantum_efficiency_start": 0.4,
                "quantum_efficiency_end": 0.2,
                "collection_etendue_m2_sr": 2e-15,
                "monochromator_transmission": 0.35,
                "wavelength_offset_pm": 20.0,
                "dark_rate_counts_s": 30.0,
                "maximum_linear_rate_counts_s": 1e7,
                "synthetic_test_only": True,
                "random_seed": 11,
            }
        ),
    )
    assert sr430_custom.status_code == 200, sr430_custom.text
    body_scan_custom = sr430_custom.json()
    assert body_scan_custom["spectrum_sha256"] == body_default["spectrum_sha256"]
    assert body_scan_custom["instrument_sha256"] != body_scan_base["instrument_sha256"]
    assert body_scan_custom["observation"]["sampled_raw_counts"] is not None
    assert body_scan_custom["observation"]["time_bin_edges_s"][0] == pytest.approx(0.01)
    assert not np.allclose(
        body_scan_custom["observation"]["expected_raw_counts"],
        body_scan_base["observation"]["expected_raw_counts"],
    )


def test_sr430_grating_and_slits_bind_identity_without_changing_the_passband(
    lab_client: tuple[TestClient, Path],
) -> None:
    client, _ = lab_client
    base = {"kind": "sr430", "min_nm": 810, "max_nm": 814, "setpoints": 7}
    original = client.post("/api/scene-lab/run", json=_base_request(base))
    relabelled = client.post("/api/scene-lab/run", json=_base_request({
        **base, "grating": 1, "entrance_slit_um": 400, "exit_slit_um": 600,
    }))
    assert original.status_code == relabelled.status_code == 200
    first, second = original.json(), relabelled.json()
    assert first["spectrum_sha256"] == second["spectrum_sha256"]
    assert first["instrument_sha256"] != second["instrument_sha256"]
    assert first["observation"] == second["observation"]


@pytest.mark.parametrize("center", [194.2, 1108.1])
def test_scene_can_select_lines_at_both_ends_of_the_model_band(
    lab_client: tuple[TestClient, Path], tmp_path: Path, center: float,
) -> None:
    client, _ = lab_client
    row = f"{center}\t{center}\t3.31e7\t0\t1\tground\tS\t0\t1\tupper\tP\t1\t3\n"
    _write_fixture_source(
        tmp_path, "Ar I", "ar_i_nist_asd_5.12_full_vacuum_20261211.yaml", _VAC_HEADER + row,
    )
    lo, hi = center - 0.4, center + 0.4
    response = client.post("/api/scene-lab/run", json=_base_request(
        {"kind": "array", "min_nm": lo, "max_nm": hi},
        plasma=_base_plasma(wavelength_min_nm=lo, wavelength_max_nm=hi),
        source_domain={"min_nm": lo, "max_nm": hi},
    ))
    assert response.status_code == 200, response.text
    assert response.json()["line_counts"]["Ar I"] == 1


def test_sr430_accepts_touching_passband_and_rejects_undefined_timing(
    lab_client: tuple[TestClient, Path],
) -> None:
    client, _ = lab_client
    scan = {
        "kind": "sr430", "min_nm": 808.01, "max_nm": 814, "setpoints": 7,
        "passband_nm": 0.04, "wavelength_offset_pm": 10,
    }
    response = client.post("/api/scene-lab/run", json=_base_request(scan))
    assert response.status_code == 200, response.text
    outside = client.post("/api/scene-lab/run", json=_base_request({
        **scan, "min_nm": 808.01 - 1e-8,
    }))
    assert outside.status_code == 422
    undefined_timing = client.post("/api/scene-lab/run", json=_base_request({
        **scan, "bin_width_s": 1e-20, "time_zero_s": 10,
    }))
    assert undefined_timing.status_code == 422
    assert "strictly increasing" in undefined_timing.json()["detail"]
    unnamed = client.post("/api/scene-lab/run", json=_base_request({
        **scan, "instrument_label": " ",
    }))
    assert unnamed.status_code == 422


def test_scene_lab_artifact_download_tamper_detection_and_rejections(
    lab_client: tuple[TestClient, Path],
) -> None:
    client, runs_root = lab_client

    res = client.post(
        "/api/scene-lab/run",
        json=_base_request(
            {"kind": "array", "min_nm": 810.0, "max_nm": 814.0, "pixels": 32},
            plasma=_base_plasma(include_ar_ii=True, self_absorption_mode="boltzmann_lower_levels"),
        ),
    )
    assert res.status_code == 200, res.text
    body = res.json()
    run_id = body["run_id"]
    assert body["line_counts"] == {"Ar I": 2, "Ar II": 1}

    for name in ("result.json", "manifest.json", "receipt.json"):
        dl = client.get(f"/api/scene-lab/runs/{run_id}/artifacts/{name}")
        assert dl.status_code == 200

    output = runs_root / run_id / "output"
    manifest_json = json.loads((output / "manifest.json").read_bytes())
    assert manifest_json["source_tree_sha256"].startswith("sha256:")

    receipt = output / "receipt.json"
    original_receipt = receipt.read_bytes()
    tampered_receipt = json.loads(original_receipt)
    tampered_receipt["started_at"] = "2020-01-01T00:00:00+00:00"
    receipt.write_text(json.dumps(tampered_receipt), encoding="utf-8")
    invalid_receipt = client.get(f"/api/scene-lab/runs/{run_id}/artifacts/receipt.json")
    assert invalid_receipt.status_code == 409
    receipt.write_bytes(original_receipt)

    request = runs_root / run_id / "request.json"
    original_request = request.read_bytes()
    request.write_bytes(original_request + b" ")
    invalid_request = client.get(f"/api/scene-lab/runs/{run_id}/artifacts/manifest.json")
    assert invalid_request.status_code == 409
    request.write_bytes(original_request)

    assert client.get(f"/api/scene-lab/runs/{run_id}/artifacts/unknown.json").status_code == 404
    assert client.get("/api/scene-lab/runs/bad-id/artifacts/result.json").status_code == 422

    # Tamper result.json and verify integrity check blocks download
    result_path = runs_root / run_id / "output" / "result.json"
    result_path.write_text(result_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    tampered = client.get(f"/api/scene-lab/runs/{run_id}/artifacts/result.json")
    assert tampered.status_code == 409

    # Reject air medium
    air_res = client.post(
        "/api/scene-lab/run",
        json=_base_request(
            {"kind": "array", "min_nm": 810.0, "max_nm": 814.0},
            wavelength_medium="air",
        ),
    )
    assert air_res.status_code == 422

    # Reject SR430 passband + wavelength offset exceeding source_domain
    offset_oob = client.post(
        "/api/scene-lab/run",
        json=_base_request(
            {
                "kind": "sr430",
                "min_nm": 808.1,
                "max_nm": 815.9,
                "passband_nm": 0.15,
                "wavelength_offset_pm": 100.0,
                "synthetic_test_only": True,
            }
        ),
    )
    assert offset_oob.status_code == 422

    # Reject non-synthetic SR430 claim
    nonsynthetic = client.post(
        "/api/scene-lab/run",
        json=_base_request(
            {
                "kind": "sr430",
                "min_nm": 810.0,
                "max_nm": 814.0,
                "synthetic_test_only": False,
            }
        ),
    )
    assert nonsynthetic.status_code == 422

    # Reject SR430 exceeding linear count rate ceiling
    rate_exceeded = client.post(
        "/api/scene-lab/run",
        json=_base_request(
            {
                "kind": "sr430",
                "min_nm": 810.0,
                "max_nm": 814.0,
                "setpoints": 11,
                "dark_rate_counts_s": 500.0,
                "maximum_linear_rate_counts_s": 100.0,
                "synthetic_test_only": True,
            }
        ),
    )
    assert rate_exceeded.status_code == 422


@pytest.mark.local_raw_data
def test_scene_lab_real_local_vacuum_catalogs_run_presets(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    monkeypatch.setattr(scene_lab_router, "service", SceneLabService(repo_root, tmp_path / "runs"))
    client = TestClient(app)

    status = client.get("/api/scene-lab/status")
    assert status.status_code == 200
    status_body = status.json()
    assert status_body["available"] is True
    assert status_body["ar_ii_available"] is True

    # Run a fiber-broadband preset and a highres SR430 preset on local NIST ASD 5.12 vacuum data
    presets = {item["preset_id"]: item for item in status_body["instrument_presets"]}
    fiber = presets["array-fiber-broadband"]
    res_fiber = client.post(
        "/api/scene-lab/run",
        json=_base_request(
            {"kind": "array", "min_nm": 810.0, "max_nm": 814.0, **fiber["parameters"]},
            source_sampling_fwhm_nm=fiber["sampling_fwhm_nm"],
        ),
    )
    assert res_fiber.status_code == 200, res_fiber.text
    assert res_fiber.json()["line_counts"]["Ar I"] > 0

    wide_scan = presets["sr430-wide-offset"]
    res_scan = client.post(
        "/api/scene-lab/run",
        json=_base_request(
            {
                "kind": "sr430",
                "min_nm": 810.0,
                "max_nm": 814.0,
                "synthetic_test_only": True,
                **wide_scan["parameters"],
            },
            source_sampling_fwhm_nm=wide_scan["sampling_fwhm_nm"],
        ),
    )
    assert res_scan.status_code == 200, res_scan.text
    assert res_scan.json()["observation"]["kind"] == "sr430"
