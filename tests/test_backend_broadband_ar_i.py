"""Contract, physics, quadrature, and tamper-detection tests for the broadband Ar I simulator."""

from __future__ import annotations

import csv
import io
import json
import math
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from scipy.constants import atomic_mass
from scipy.constants import c as speed_of_light
from scipy.constants import k as boltzmann_k

from arspectwin.atomic import file_sha256
from arspectwin.atomic.nist import snapshot_from_nist_asd_tsv
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.simulate.broadband_forward import BroadbandForwardInput, BroadbandForwardParameters
from arspectwin.simulate.forward import execute_forward, population_states
from backend import broadband_ar_i
from backend.broadband_ar_i import (
    ARGON_ATOMIC_MASS_U,
    BroadbandArISimulatorService,
    doppler_gaussian_sigma_m,
)
from backend.m1_simulator import SimulatorUnavailableError
from backend.main import create_app
from backend.runs import PROJECT_ROOT
from scripts import run_ar_discharge

SYNTHETIC_NIST_TSV = "\n".join(
    [
        "\t".join(
            [
                "obs_wl_air(nm)",
                "ritz_wl_air(nm)",
                "unc_ritz_wl",
                "intens",
                "Aki(s^-1)",
                "Acc",
                "Ei(eV)",
                "Ek(eV)",
                "conf_i",
                "term_i",
                "J_i",
                "conf_k",
                "term_k",
                "J_k",
                "g_i",
                "g_k",
                "Type",
                "tp_ref",
                "line_ref",
            ]
        ),
        # 5p -> 4s blue-violet observed line (415.859 nm)
        "\t".join(
            [
                '"415.8590"',
                '"415.859070"',
                '""',
                '"400"',
                '"1.40e+06"',
                "B",
                '"11.54835442"',
                '"14.52891349"',
                '"3s2.3p5.(2P*<3/2>).4s"',
                '"2[3/2]*"',
                '"2"',
                '"3s2.3p5.(2P*<3/2>).5p"',
                '"2[3/2]"',
                '"2"',
                "5",
                "5",
                "",
                '"T5223"',
                '"L2634"',
            ]
        ),
        # 6p -> 4s near-UV Ritz-only line (363.268 nm)
        "\t".join(
            [
                '""',
                '"363.26829"',
                '""',
                '""',
                '"6.6e+04"',
                "D",
                '"11.62359272"',
                '"15.0356402"',
                '"3s2.3p5.(2P*<3/2>).4s"',
                '"2[3/2]*"',
                '"1"',
                '"3s2.3p5.(2P*<3/2>).6p"',
                '"2[3/2]"',
                '"2"',
                "3",
                "5",
                "",
                '"T1086n"',
                '""',
            ]
        ),
        # 4p -> 4s red-NIR observed line (811.5311 nm)
        "\t".join(
            [
                '"811.5311"',
                '"811.53108"',
                '""',
                '"1000"',
                '"3.31e+07"',
                "B+",
                '"11.54835442"',
                '"13.0757156"',
                '"3s2.3p5.(2P*<3/2>).4s"',
                '"2[3/2]*"',
                '"2"',
                '"3s2.3p5.(2P*<3/2>).4p"',
                '"2[5/2]"',
                '"3"',
                "5",
                "7",
                "",
                '"T5223"',
                '"L2634"',
            ]
        ),
        # 4d -> 4p visible observed line (675.2834 nm)
        "\t".join(
            [
                '"675.2834"',
                '"675.28335"',
                '""',
                '"150"',
                '"1.93e+06"',
                "C+",
                '"12.90701530"',
                '"14.7425420"',
                '"3s2.3p5.(2P*<3/2>).4p"',
                '"2[1/2]"',
                '"1"',
                '"3s2.3p5.(2P*<3/2>).4d"',
                '"2[3/2]*"',
                '"2"',
                "3",
                "5",
                "",
                '"T1618n"',
                '"L2634"',
            ]
        ),
    ]
)


def _client_with_service(
    monkeypatch: pytest.MonkeyPatch, service: BroadbandArISimulatorService
) -> TestClient:
    monkeypatch.setattr(broadband_ar_i, "service", service)
    from backend.routers import broadband_ar_i as router_mod

    monkeypatch.setattr(router_mod, "service", service)
    return TestClient(create_app())


def test_broadband_status_blocked_when_nist_missing_sanitizes_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing_raw = tmp_path / "missing_nist_ar_i.txt"
    svc = BroadbandArISimulatorService(
        nist_raw_path=missing_raw,
        nist_manifest_path=tmp_path / "missing_manifest.yaml",
        runs_root=tmp_path / "runs",
    )
    client = _client_with_service(monkeypatch, svc)

    st = client.get("/api/broadband/ar-i/status")
    assert st.status_code == 200
    payload = st.json()
    assert payload["available"] is False
    assert payload["missing"]
    assert str(PROJECT_ROOT) not in payload["message"]
    assert ":\\" not in payload["message"]

    assert client.get("/api/broadband/ar-i/catalog").status_code == 409
    assert client.post("/api/broadband/ar-i/run", json={}).status_code == 409


def test_broadband_status_blocked_on_sha256_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = tmp_path / "nist_ar_i.txt"
    raw.write_text(SYNTHETIC_NIST_TSV + "\n", encoding="utf-8", newline="\n")
    svc = BroadbandArISimulatorService(
        nist_raw_path=raw,
        nist_manifest_path=tmp_path / "none.yaml",
        runs_root=tmp_path / "runs",
        expected_raw_sha256="0" * 64,
    )
    client = _client_with_service(monkeypatch, svc)

    st = client.get("/api/broadband/ar-i/status")
    assert st.status_code == 200
    assert st.json()["available"] is False
    assert client.get("/api/broadband/ar-i/catalog").status_code == 409


def test_broadband_physics_doppler_partition_validate_and_tamper_detection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = tmp_path / "nist_ar_i.txt"
    raw.write_text(SYNTHETIC_NIST_TSV + "\n", encoding="utf-8", newline="\n")
    raw_sha = file_sha256(raw)

    svc = BroadbandArISimulatorService(
        nist_raw_path=raw,
        nist_manifest_path=tmp_path / "none.yaml",
        runs_root=tmp_path / "runs",
        expected_raw_sha256=raw_sha,
    )
    client = _client_with_service(monkeypatch, svc)

    st = client.get("/api/broadband/ar-i/status")
    assert st.status_code == 200
    assert st.json()["available"] is True
    assert st.json()["total_transition_count_200_1100"] == 4
    assert st.json()["observed_transition_count_200_1100"] == 3

    cat = client.get("/api/broadband/ar-i/catalog")
    assert cat.status_code == 200
    cat_body = cat.json()
    assert cat_body["total_transition_count"] == 4
    assert cat_body["observed_transition_count"] == 3
    assert cat_body["ritz_only_transition_count"] == 1
    assert cat_body["default_preset"] == "generic_silicon_oes_v1"

    run_res = client.post(
        "/api/broadband/ar-i/run",
        json={
            "population_mode": "boltzmann_neutral_gas",
            "excitation_temperature_eV": 0.9,
            "neutral_argon_density_m3": 1.0e20,
            "line_of_sight_m": 0.05,
            "broadening_mode": "doppler_gas_temperature",
            "gas_temperature_K": 600.0,
            "intrinsic_lorentz_hwhm_pm": 0.0,
            "wavelength_min_nm": 200.0,
            "wavelength_max_nm": 1100.0,
            "instrument_preset": "generic_silicon_oes_v1",
        },
    )
    assert run_res.status_code == 200
    body = run_res.json()
    assert body["status"] == "validated"
    assert body["simulation_assumption_only"] is True
    assert body["experimental_validation"] is False
    assert body["total_line_count"] == 4
    assert body["source_quadrature_relative_error"] < 1.0e-3
    assert body["truncated_partition_function"] > 1.0
    assert body["equivalent_ideal_gas_pressure_Pa"] == pytest.approx(
        1.0e20 * float(boltzmann_k) * 600.0, rel=1e-12
    )

    # Verify Doppler thermal width formula on 811.5311 nm line.
    line_811 = next(row for row in body["lines"] if abs(row["wavelength_nm"] - 811.5311) < 1e-3)
    ar_mass_kg = ARGON_ATOMIC_MASS_U * float(atomic_mass)
    expected_sigma_pm = (
        811.5311e-9
        * math.sqrt(float(boltzmann_k) * 600.0 / (ar_mass_kg * float(speed_of_light) ** 2))
        * 1.0e12
    )
    assert line_811["gaussian_sigma_pm"] == pytest.approx(expected_sigma_pm, rel=1e-9)
    assert doppler_gaussian_sigma_m(np.array([811.5311e-9]), 600.0)[0] * 1e12 == pytest.approx(
        expected_sigma_pm, rel=1e-12
    )

    # Verify downloadable CSV artifacts and independent validation.
    run_id = body["run_id"]
    pix_csv = client.get(f"/api/broadband/ar-i/runs/{run_id}/artifacts/pixel-spectrum.csv")
    assert pix_csv.status_code == 200
    pix_rows = list(csv.DictReader(io.StringIO(pix_csv.text)))
    assert len(pix_rows) == body["pixel_count"]

    led_csv = client.get(f"/api/broadband/ar-i/runs/{run_id}/artifacts/line-ledger.csv")
    assert led_csv.status_code == 200
    led_rows = list(csv.DictReader(io.StringIO(led_csv.text)))
    assert len(led_rows) == 4

    val_res = client.post(f"/api/broadband/ar-i/runs/{run_id}/validate")
    assert val_res.status_code == 200
    assert val_res.json()["status"] == "validated"

    # Tampering with persisted pixel CSV must fail independent SHA-256 validation with 409.
    tamper_target = tmp_path / "runs" / run_id / "output" / "pixel-spectrum.csv"
    tamper_target.write_text(
        tamper_target.read_text(encoding="utf-8") + "#tampered\n", encoding="utf-8"
    )
    tampered_val = client.post(f"/api/broadband/ar-i/runs/{run_id}/validate")
    assert tampered_val.status_code == 409


def test_broadband_lorentz_wings_noise_reproducibility_and_rejections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = tmp_path / "nist_ar_i.txt"
    raw.write_text(SYNTHETIC_NIST_TSV + "\n", encoding="utf-8", newline="\n")
    svc = BroadbandArISimulatorService(
        nist_raw_path=raw,
        nist_manifest_path=tmp_path / "none.yaml",
        runs_root=tmp_path / "runs",
        expected_raw_sha256=file_sha256(raw),
    )
    client = _client_with_service(monkeypatch, svc)

    req_base = {
        "population_mode": "boltzmann_upper_column",
        "excitation_temperature_eV": 1.2,
        "total_upper_column_density_m2": 1.0e12,
        "broadening_mode": "manual",
        "intrinsic_gaussian_sigma_pm": 10.0,
        "intrinsic_lorentz_hwhm_pm": 15.0,
        "require_observed_wavelength": True,
        "include_detector_noise": True,
        "random_seed": 42,
        "wavelength_min_nm": 200.0,
        "wavelength_max_nm": 1100.0,
    }
    r1 = client.post("/api/broadband/ar-i/run", json=req_base)
    r2 = client.post("/api/broadband/ar-i/run", json=req_base)
    r3 = client.post("/api/broadband/ar-i/run", json={**req_base, "random_seed": 99})
    assert r1.status_code == 200 and r2.status_code == 200 and r3.status_code == 200
    assert r1.json()["total_line_count"] == 3
    assert r1.json()["source_quadrature_relative_error"] < 2.0e-2
    assert r1.json()["detector_counts"] == r2.json()["detector_counts"]
    assert r1.json()["detector_counts"] != r3.json()["detector_counts"]

    # Invalid requests must return 422 / 404 cleanly.
    assert (
        client.post(
            "/api/broadband/ar-i/run",
            json={"wavelength_min_nm": 800.0, "wavelength_max_nm": 700.0},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/broadband/ar-i/run",
            json={
                "broadening_mode": "manual",
                "intrinsic_gaussian_sigma_pm": 0.0,
                "intrinsic_lorentz_hwhm_pm": 0.0,
            },
        ).status_code
        == 422
    )
    assert client.post("/api/broadband/ar-i/runs/..bad/validate").status_code == 422
    assert (
        client.get(
            f"/api/broadband/ar-i/runs/{r1.json()['run_id']}/artifacts/not-allowed.txt"
        ).status_code
        == 404
    )


@pytest.mark.local_raw_data
def test_broadband_real_nist_200_1100_332_lines_and_blue_subband(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = BroadbandArISimulatorService(runs_root=tmp_path / "runs")
    client = _client_with_service(monkeypatch, svc)

    st = client.get("/api/broadband/ar-i/status")
    assert st.status_code == 200
    st_body = st.json()
    assert st_body["available"] is True
    assert st_body["total_transition_count_200_1100"] == 332
    assert st_body["observed_transition_count_200_1100"] == 134
    assert st_body["level_count_200_1100"] == 123

    full_res = client.post(
        "/api/broadband/ar-i/run",
        json={
            "population_mode": "boltzmann_neutral_gas",
            "excitation_temperature_eV": 0.70,
            "neutral_argon_density_m3": 1.0e20,
            "line_of_sight_m": 0.05,
            "broadening_mode": "doppler_gas_temperature",
            "gas_temperature_K": 400.0,
            "wavelength_min_nm": 200.0,
            "wavelength_max_nm": 1100.0,
        },
    )
    assert full_res.status_code == 200
    full_body = full_res.json()
    assert full_body["total_line_count"] == 332
    assert full_body["observed_line_count"] == 134
    assert full_body["source_quadrature_relative_error"] < 1.0e-3
    family_names = {f["family"] for f in full_body["families"]}
    assert {"4p -> 4s", "5p -> 4s", "np(n>=6) -> 4s", "nd -> 4p", "ns -> 4p"}.issubset(family_names)
    assert (
        client.post(f"/api/broadband/ar-i/runs/{full_body['run_id']}/validate").status_code == 200
    )

    blue_res = client.post(
        "/api/broadband/ar-i/run",
        json={
            "population_mode": "boltzmann_upper_column",
            "excitation_temperature_eV": 1.2,
            "total_upper_column_density_m2": 1.0e12,
            "broadening_mode": "doppler_gas_temperature",
            "gas_temperature_K": 400.0,
            "wavelength_min_nm": 340.0,
            "wavelength_max_nm": 480.0,
            "require_observed_wavelength": True,
        },
    )
    assert blue_res.status_code == 200
    blue_body = blue_res.json()
    assert blue_body["total_line_count"] > 0
    assert all(340.0 <= row["wavelength_nm"] <= 480.0 for row in blue_body["lines"])
    assert all(row["wavelength_kind"] == "observed" for row in blue_body["lines"])


SYNTHETIC_AR_II_TSV = "\n".join(
    [
        "\t".join(
            [
                "obs_wl_air(nm)",
                "ritz_wl_air(nm)",
                "Aki(s^-1)",
                "Ei(eV)",
                "Ek(eV)",
                "conf_i",
                "term_i",
                "J_i",
                "conf_k",
                "term_k",
                "J_k",
                "g_i",
                "g_k",
            ]
        ),
        "\t".join(
            [
                "434.80635",
                "434.80639",
                "1.171e+08",
                "16.64385439",
                "19.49453389",
                "3s2.3p4.(3P).4s",
                "4P",
                "5/2",
                "3s2.3p4.(3P).4p",
                "4D*",
                "7/2",
                "6",
                "8",
            ]
        ),
    ]
)


def test_discharge_entry_requires_both_sources_and_records_validated_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_i = tmp_path / "ar-i.tsv"
    raw_ii = tmp_path / "ar-ii.tsv"
    raw_i.write_text(SYNTHETIC_NIST_TSV, encoding="utf-8")
    output = tmp_path / "discharge"

    def local_service(*, runs_root: Path) -> BroadbandArISimulatorService:
        return BroadbandArISimulatorService(
            nist_raw_path=raw_i,
            nist_manifest_path=tmp_path / "ar-i.yaml",
            ar_ii_raw_path=raw_ii,
            ar_ii_manifest_path=tmp_path / "ar-ii.yaml",
            runs_root=runs_root,
        )

    monkeypatch.setattr(run_ar_discharge, "BroadbandArISimulatorService", local_service)
    catalog = local_service(runs_root=output).catalog()
    assert [preset.preset_id for preset in catalog.discharge_presets if preset.requires_ar_ii] == [
        "dcms_typical", "hipims_peak",
    ]
    with pytest.raises(SimulatorUnavailableError, match="Ar II"):
        run_ar_discharge.run_discharge("dcms_typical", output)
    assert not output.exists()

    raw_ii.write_text(SYNTHETIC_AR_II_TSV, encoding="utf-8")
    run_ar_discharge.run_discharge("dcms_typical", output, exposure_s=0.001)
    summary_path = output / "argon-discharge.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["artifact_validation"] == "validated"
    assert summary["line_counts"]["Ar I"] > 0
    assert summary["line_counts"]["Ar II"] == 1
    assert summary["experimental_validation"] is False
    request_path = output / summary["artifacts"]["request.json"]
    request = json.loads(request_path.read_text(encoding="utf-8"))
    assert request["include_ar_ii"] is True
    assert request["electron_density_m3"] == 5.0e16
    assert request["instrument_overrides"]["exposure_s"] == 0.001
    original_summary = summary_path.read_bytes()
    with pytest.raises(FileExistsError):
        run_ar_discharge.run_discharge("hipims_peak", output)
    assert summary_path.read_bytes() == original_summary


def test_broadband_stage_a_magnetron_layer2_synthetic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw_i = tmp_path / "nist_ar_i.txt"
    raw_i.write_text(SYNTHETIC_NIST_TSV + "\n", encoding="utf-8", newline="\n")
    raw_ii = tmp_path / "nist_ar_ii.txt"
    raw_ii.write_text(SYNTHETIC_AR_II_TSV + "\n", encoding="utf-8", newline="\n")

    svc = BroadbandArISimulatorService(
        nist_raw_path=raw_i,
        nist_manifest_path=tmp_path / "none_i.yaml",
        ar_ii_raw_path=raw_ii,
        ar_ii_manifest_path=tmp_path / "none_ii.yaml",
        runs_root=tmp_path / "runs",
        expected_raw_sha256=file_sha256(raw_i),
        expected_ar_ii_sha256=file_sha256(raw_ii),
    )
    client = _client_with_service(monkeypatch, svc)

    st = client.get("/api/broadband/ar-i/status")
    assert st.status_code == 200
    assert st.json()["ar_ii_available"] is True
    assert st.json()["ar_ii_transition_count_200_1100"] == 1

    run_res = client.post(
        "/api/broadband/ar-i/run",
        json={
            "population_mode": "boltzmann_neutral_gas",
            "excitation_temperature_eV": 1.35,
            "neutral_argon_density_m3": 5.0e19,
            "line_of_sight_m": 0.05,
            "broadening_mode": "physical_plasma",
            "gas_temperature_K": 700.0,
            "electron_density_m3": 1.5e19,
            "electron_temperature_eV": 3.5,
            "self_absorption_mode": "explicit_4s_metastable_override",
            "metastable_4s_density_m3": 1.5e17,
            "include_ar_ii": True,
            "ar_ii_ion_fraction": 0.10,
            "ar_ii_excitation_temperature_eV": 2.2,
            "include_continuum": True,
            "wavelength_min_nm": 200.0,
            "wavelength_max_nm": 1100.0,
        },
    )
    assert run_res.status_code == 200
    body = run_res.json()
    assert body["species"] == "Ar I + Ar II"
    assert body["ar_i_line_count"] == 4
    assert body["ar_ii_line_count"] == 1
    assert body["total_line_count"] == 5
    assert body["stark_model_tag"] == "semi_empirical_scaling"
    assert body["natural_hwhm_max_pm"] > 0.0
    assert body["vdw_hwhm_max_pm"] > 0.0
    assert body["stark_hwhm_max_pm"] > 0.0
    assert body["max_line_center_optical_depth"] > 0.5
    assert body["self_absorption_transmission_ratio"] < 1.0
    assert body["continuum_integrated_radiance_W_m2_sr"] > 0.0
    assert body["ar_ii_integrated_radiance_W_m2_sr"] > 0.0
    assert (
        client.post(f"/api/broadband/ar-i/runs/{body['run_id']}/validate").status_code == 200
    )


def test_forward_population_views_distinguish_emission_and_4s_absorption(tmp_path: Path) -> None:
    raw = tmp_path / "nist_ar_i.txt"
    raw.write_text(SYNTHETIC_NIST_TSV + "\n", encoding="utf-8")
    snapshot = snapshot_from_nist_asd_tsv(
        raw, wavelength_min_nm=200.0, wavelength_max_nm=1100.0, access_date=date(2026, 12, 10)
    )
    instrument = load_general_spectrometer_config(
        PROJECT_ROOT / "configs" / "instruments" / "generic_silicon_oes_v1.yaml"
    ).model
    result = execute_forward(BroadbandForwardInput(
        BroadbandForwardParameters(
            population_mode="boltzmann_upper_column",
            total_upper_column_density_m2=2e12,
            self_absorption_mode="explicit_4s_metastable_override",
            metastable_4s_density_m3=3e16,
        ),
        snapshot,
        instrument,
    ))
    emission, absorption = population_states(result)
    assert emission.species == absorption.species == "Ar I"
    assert emission.role == "emission"
    assert emission.scope == "selected_upper_levels"
    assert emission.quantity == "relative_fraction"
    assert emission.selected_upper_column_density_m2 == 2e12
    assert sum(emission.values) == pytest.approx(1.0)
    assert absorption.role == "absorption"
    assert absorption.scope == "explicit_4s_only"
    assert absorption.quantity == "number_density_m3"
    assert absorption.selected_upper_column_density_m2 is None
    assert len(absorption.level_ids) == len(absorption.values) == 2
    assert sum(absorption.values) == pytest.approx(3e16)
    assert not set(absorption.level_ids) & set(emission.level_ids)
    assert emission.state_space_id == absorption.state_space_id == snapshot.snapshot_id
    assert emission.model == "boltzmann_upper_column"
    assert absorption.model == "explicit_4s_metastable_override"
    assert sum(emission.column_populations_m2().values()) == pytest.approx(2e12)
    assert absorption.line_of_sight_m is not None
    assert sum(absorption.column_populations_m2().values()) == pytest.approx(
        3e16 * absorption.line_of_sight_m
    )


def test_broadband_ar_ii_missing_returns_409_without_faking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw_i = tmp_path / "nist_ar_i.txt"
    raw_i.write_text(SYNTHETIC_NIST_TSV + "\n", encoding="utf-8", newline="\n")
    svc = BroadbandArISimulatorService(
        nist_raw_path=raw_i,
        nist_manifest_path=tmp_path / "none_i.yaml",
        ar_ii_raw_path=tmp_path / "missing_ar_ii.txt",
        ar_ii_manifest_path=tmp_path / "none_ii.yaml",
        runs_root=tmp_path / "runs",
        expected_raw_sha256=file_sha256(raw_i),
    )
    client = _client_with_service(monkeypatch, svc)

    st = client.get("/api/broadband/ar-i/status")
    assert st.status_code == 200
    assert st.json()["available"] is True
    assert st.json()["ar_ii_available"] is False

    res = client.post(
        "/api/broadband/ar-i/run",
        json={"include_ar_ii": True},
    )
    assert res.status_code == 409


@pytest.mark.local_raw_data
def test_broadband_real_magnetron_hipims_ar_i_and_ar_ii(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = BroadbandArISimulatorService(runs_root=tmp_path / "runs")
    client = _client_with_service(monkeypatch, svc)

    st = client.get("/api/broadband/ar-i/status").json()
    assert st["available"] is True
    assert st["ar_ii_available"] is True
    assert st["ar_ii_transition_count_200_1100"] == 296

    res = client.post(
        "/api/broadband/ar-i/run",
        json={
            "population_mode": "boltzmann_neutral_gas",
            "excitation_temperature_eV": 1.35,
            "neutral_argon_density_m3": 5.0e19,
            "line_of_sight_m": 0.05,
            "broadening_mode": "physical_plasma",
            "gas_temperature_K": 700.0,
            "electron_density_m3": 1.5e19,
            "electron_temperature_eV": 3.5,
            "self_absorption_mode": "explicit_4s_metastable_override",
            "metastable_4s_density_m3": 1.5e17,
            "include_ar_ii": True,
            "ar_ii_ion_fraction": 0.10,
            "ar_ii_excitation_temperature_eV": 2.2,
            "include_continuum": True,
            "wavelength_min_nm": 200.0,
            "wavelength_max_nm": 1100.0,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ar_i_line_count"] == 332
    assert body["ar_ii_line_count"] == 296
    assert body["total_line_count"] == 628
    assert body["max_line_center_optical_depth"] > 1.0
    assert body["self_absorption_transmission_ratio"] < 1.0
    assert body["continuum_integrated_radiance_W_m2_sr"] > 0.0
    assert any(
        r["species"] == "Ar II" and abs(r["wavelength_nm"] - 434.80635) < 1e-3
        for r in body["lines"]
    )
    assert client.post(f"/api/broadband/ar-i/runs/{body['run_id']}/validate").status_code == 200
