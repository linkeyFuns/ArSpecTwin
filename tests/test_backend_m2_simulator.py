"""Tests for the M2 reduced-CR (NIST + LXCat) + configurable-instrument simulator backend."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import yaml
from fastapi.testclient import TestClient
from scipy.constants import c, h

from arspectwin.atomic import file_sha256
from arspectwin.kinetics.electron_average import EnergyProbabilityDensity
from backend import m2_simulator
from backend.main import create_app
from backend.routers import m2_simulator as m2_simulator_router
from tests.test_eedf_rate_bundle import _quad_rate, _zero_onset_table

EEDF_ROUTE = "/api/m2/simulator/eedf-rates"
EEDF_REQUEST = {
    "energy_eV": [0.0, 20.0, 40.0],
    "probability_per_eV": [0.0, 0.05, 0.0],
    "omitted_probability": 0.0,
    "description": "synthetic triangular EEDF",
}


def _bind_service(
    monkeypatch: pytest.MonkeyPatch, svc: m2_simulator.M2SimulatorService
) -> TestClient:
    monkeypatch.setattr(m2_simulator, "service", svc)
    monkeypatch.setattr(m2_simulator_router, "service", svc)
    return TestClient(create_app())


def test_m2_simulator_blocked_when_public_db_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing_atomic = m2_simulator.PROJECT_ROOT / "reports" / "absent-m2-atomic.yaml"
    missing_puech = m2_simulator.PROJECT_ROOT / "data" / "raw" / "absent-puech.txt"
    svc = m2_simulator.M2SimulatorService(
        atomic_snapshot=missing_atomic,
        puech_raw=missing_puech,
        runs_root=tmp_path / "runs",
    )
    client = _bind_service(monkeypatch, svc)

    status = client.get("/api/m2/simulator/status")
    assert status.status_code == 200
    payload = status.json()
    assert payload["available"] is False
    assert payload["experimental_interface_preserved"] is True
    assert payload["experimental_intake_contract"] == "EXP-AR-v1.0.0"
    assert "reports/absent-m2-atomic.yaml" in payload["missing"]
    assert "data/raw/absent-puech.txt" in payload["missing"]
    message = payload["message"] or ""
    assert str(m2_simulator.PROJECT_ROOT) not in message
    assert ":\\" not in message
    assert ":/" not in message

    assert client.get("/api/m2/simulator/catalog").status_code == 409
    assert client.post("/api/m2/simulator/run", json={}).status_code == 409
    blocked = client.post(EEDF_ROUTE, json=EEDF_REQUEST)
    assert blocked.status_code == 409
    assert "reports/absent-m2-atomic.yaml" in blocked.json()["detail"]
    assert str(m2_simulator.PROJECT_ROOT) not in blocked.text


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"probability_per_eV": [0, 0.1, 0]}, "normalization"),
        ({"energy_eV": [0, 0, 40]}, "increasing"),
        ({"energy_eV": [0, 40]}, "increasing"),
        ({"description": "  "}, "description"),
        ({"probability_per_eV": [True, 0.05, 0]}, "float_type"),
        ({"probability_per_eV": [0, 0.0495, 0], "omitted_probability": 0.01}, "uncovered"),
    ],
)
def test_m2_eedf_rejects_invalid_distributions_before_loading_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: dict, message: str
) -> None:
    svc = m2_simulator.M2SimulatorService(atomic_snapshot=tmp_path / "missing.yaml")
    response = _bind_service(monkeypatch, svc).post(EEDF_ROUTE, json={**EEDF_REQUEST, **change})
    assert response.status_code == 422
    assert message in response.text


@pytest.mark.local_reports
@pytest.mark.local_raw_data
def test_m2_eedf_returns_all_forward_rates_and_matches_independent_integrals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs_root = tmp_path / "runs"
    svc = m2_simulator.M2SimulatorService(runs_root=runs_root)
    client = _bind_service(monkeypatch, svc)
    response = client.post(EEDF_ROUTE, json=EEDF_REQUEST)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["simulation_assumption_only"] is True
    assert result["experimental_validation"] is False
    assert result["reverse_rate_status"] == "not_computed"
    assert result["excited_onset_policy"] == "zero_onset"
    assert result["distribution"]["represented_probability"] == 1.0
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", result["distribution"]["sha256"])
    assert result["distribution"]["sha256"] == client.post(
        EEDF_ROUTE, json=EEDF_REQUEST
    ).json()["distribution"]["sha256"]
    assert {record["role"] for record in result["source_bindings"]} >= {
        "atomic_29line_snapshot", "lxcat_puech_ground", "lxcat_puech_ground_manifest",
        "lxcat_ngfsrdw_stepwise_raw", "lxcat_ngfsrdw_mixing_raw",
    }
    for record in result["source_bindings"]:
        assert record["sha256"] == file_sha256(m2_simulator.PROJECT_ROOT / record["path"])
    rows = result["rows"]
    assert Counter(row["family"] for row in rows) == {"ground": 14, "stepwise": 34, "mixing": 6}

    inputs = svc._load_public_inputs()
    expected = {
        ("ground", item.process_id): item for item in inputs.ground_mapped
    }
    excited = (("stepwise", inputs.stepwise_mapped), ("mixing", inputs.mixing_mapped))
    expected.update(
        ((family, item.process.process_id), _zero_onset_table(item.process))
        for family, items in excited
        for item in items
    )
    assert {(row["family"], row["process_id"]) for row in rows} == expected.keys()
    distribution = EnergyProbabilityDensity((0.0, 20.0, 40.0), (0.0, 0.05, 0.0), 0.0, "test")
    for row in rows:
        source = expected[row["family"], row["process_id"]]
        assert row["rate_coefficient_m3_s"] == pytest.approx(
            _quad_rate(source, distribution), rel=2e-10, abs=0.0
        )
        assert row["rate_coefficient_m3_s"] > 0
        assert row["integration_min_eV"] == source.threshold_eV
        assert row["integration_max_eV"] == 40.0
        assert row["uncovered_probability"] == 0.0
        assert row["tail_rate_error_bounded"] is False
    assert not runs_root.exists()

    # A covered distribution entirely below all thresholds has physical zero excitation rates.
    upper = min(row["threshold_eV"] for row in rows) / 2
    low_energy = {**EEDF_REQUEST, "energy_eV": [0, upper], "probability_per_eV": [1 / upper] * 2}
    low_response = client.post(EEDF_ROUTE, json=low_energy)
    assert low_response.status_code == 200, low_response.text
    low_result = low_response.json()
    assert low_result["distribution"]["sha256"] != result["distribution"]["sha256"]
    assert len(low_result["rows"]) == 54
    assert all(row["rate_coefficient_m3_s"] == 0 for row in low_result["rows"])

    # Normalized PDF with probability beyond at least one contributing cross-section grid.
    uncovered = client.post(EEDF_ROUTE, json={
        **EEDF_REQUEST, "energy_eV": [0, 2000, 4000], "probability_per_eV": [0, 0.0005, 0],
    })
    assert uncovered.status_code == 422
    assert "uncovered probability" in uncovered.text
    assert "rows" not in uncovered.json()


@pytest.mark.local_raw_data
@pytest.mark.local_reports
def test_m2_eedf_blocks_puech_source_drift(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    changed_source = tmp_path / m2_simulator.DEFAULT_PUECH_RAW.name
    changed_source.write_bytes(m2_simulator.DEFAULT_PUECH_RAW.read_bytes() + b"\n")
    svc = m2_simulator.M2SimulatorService(puech_raw=changed_source)
    response = _bind_service(monkeypatch, svc).post(EEDF_ROUTE, json=EEDF_REQUEST)
    assert response.status_code == 409
    assert "SHA-256 mismatch" in response.text
    assert str(tmp_path) not in response.text


def test_m2_simulator_rejects_invalid_run_id_and_unknown_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = m2_simulator.M2SimulatorService(runs_root=tmp_path / "runs")
    client = _bind_service(monkeypatch, svc)

    assert client.post("/api/m2/simulator/runs/not-valid-id/validate").status_code == 422
    assert (
        client.get(
            "/api/m2/simulator/runs/not-valid-id/artifacts/m2-cr-simulation.manifest.json"
        ).status_code
        == 422
    )
    assert client.post("/api/m2/simulator/runs/0123456789ab/validate").status_code == 404
    assert client.get("/api/m2/simulator/runs/0123456789ab/artifacts/secret.txt").status_code == 404


def test_m2_simulator_validate_detects_tampered_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs_root = tmp_path / "runs"
    run_id = "abcdef012345"
    run_dir = runs_root / run_id
    output_dir = run_dir / "output"
    output_dir.mkdir(parents=True)

    instrument_path = run_dir / "instrument-config.yaml"
    instrument_path.write_text("model_id: synthetic-check\n", encoding="utf-8")
    arrays_path = output_dir / "m2-cr-simulation.npz"
    np.savez_compressed(
        arrays_path,
        source_wavelength_m=np.linspace(700e-9, 800e-9, 11),
        intrinsic_spectral_density_W_m2_sr_m=np.ones(11),
        line_wavelength_m=np.array([750e-9, 811e-9]),
        integrated_line_radiance_W_m2_sr=np.array([1.0, 2.0]),
        state_population_m3=np.ones(15),
        pixel_centers_m=np.linspace(700e-9, 800e-9, 5),
        expected_linear_counts=np.ones(5),
        detector_counts=np.ones(5),
        saturated_mask=np.zeros(5, dtype=bool),
        bad_pixel_mask=np.zeros(5, dtype=bool),
        cosmic_ray_mask=np.zeros(5, dtype=bool),
    )
    manifest_path = output_dir / "m2-cr-simulation.manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": "1.0.0",
                "run_id": run_id,
                "status": "simulation_assumptions_only",
                "experimental_validation": False,
                "atomic_snapshot_file_sha256": "sha256:" + "a" * 64,
                "instrument_config_file_sha256": file_sha256(instrument_path),
                "arrays_file_sha256": file_sha256(arrays_path),
                "state_count": 15,
                "optical_line_count": 2,
                "pixel_count": 5,
                "solver": {"active_process_count": 139},
            }
        ),
        encoding="utf-8",
    )

    svc = m2_simulator.M2SimulatorService(runs_root=runs_root)
    client = _bind_service(monkeypatch, svc)

    ok = client.post(f"/api/m2/simulator/runs/{run_id}/validate")
    assert ok.status_code == 200
    assert ok.json()["status"] == "valid"
    assert ok.json()["active_process_count"] == 139

    arrays_path.write_bytes(arrays_path.read_bytes() + b"corrupt")
    tampered = client.post(f"/api/m2/simulator/runs/{run_id}/validate")
    assert tampered.status_code == 409


@pytest.mark.local_reports
@pytest.mark.local_raw_data
@pytest.mark.parametrize("onset_policy", ["zero_onset", "clipped_table"])
def test_m2_simulator_runs_on_local_public_nist_and_lxcat_databases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, onset_policy: str
) -> None:
    svc = m2_simulator.M2SimulatorService(runs_root=tmp_path / "runs")
    client = _bind_service(monkeypatch, svc)

    status = client.get("/api/m2/simulator/status")
    assert status.status_code == 200
    assert status.json()["available"] is True

    catalog = client.get("/api/m2/simulator/catalog")
    assert catalog.status_code == 200
    cat = catalog.json()
    assert cat["state_count"] == 15
    assert cat["optical_transition_count"] == 29
    assert cat["ground_channel_count"] == 14
    assert cat["stepwise_channel_count"] == 34
    assert cat["mixing_channel_count"] == 6
    assert cat["expected_active_process_count"] == 139

    run_res = client.post(
        "/api/m2/simulator/run",
        json={
            "instrument_preset": "generic_silicon_oes_v1",
            "instrument_overrides": {
                "model_id": "m2-local-check-array",
                "pixel_count": 1024,
                "ilsf_fwhm_nm": 0.25,
                "exposure_s": 0.1,
            },
            "electron_temperature_eV": 2.5,
            "electron_density_m3": 1.0e16,
            "neutral_argon_density_m3": 1.0e21,
            "line_of_sight_m": 0.05,
            "beta_1s4": 0.01,
            "beta_1s2": 0.1,
            "onset_policy": onset_policy,
            "intrinsic_gaussian_sigma_pm": 20.0,
            "intrinsic_lorentz_hwhm_pm": 0.0,
            "plot_wavelength_min_nm": 650.0,
            "plot_wavelength_max_nm": 950.0,
            "source_grid_points": 12001,
        },
    )
    assert run_res.status_code == 200, run_res.text
    body = run_res.json()
    run_id = body["run_id"]
    assert re.fullmatch(r"[0-9a-f]{12}", run_id)
    assert body["status"] == "validated"
    assert body["simulation_assumption_only"] is True
    assert body["experimental_validation"] is False
    assert body["solver"]["active_process_count"] == 139
    assert body["solver"]["disabled_process_count"] == 0
    assert body["solver"]["relative_residual"] < 1e-10
    assert len(body["states"]) == 15
    assert sum(st["density_m3"] for st in body["states"]) == pytest.approx(1.0e21, rel=1e-9)
    assert len(body["lines"]) == 29
    assert sum(line["relative_radiance_fraction"] for line in body["lines"]) == pytest.approx(1.0)
    # 1148.8109 nm lies outside the 200-1100 nm generic silicon detector range.
    out_of_band = [line for line in body["lines"] if not line["in_detector_band"]]
    assert len(out_of_band) == 1
    assert out_of_band[0]["wavelength_nm"] > 1100.0
    assert body["peak_detector_counts"] > 0.0

    # Artifact validation and downloads succeed.
    val_res = client.post(f"/api/m2/simulator/runs/{run_id}/validate")
    assert val_res.status_code == 200
    assert val_res.json()["status"] == "valid"

    inst_dl = client.get(f"/api/m2/simulator/runs/{run_id}/artifacts/instrument-config.yaml")
    assert inst_dl.status_code == 200
    assert yaml.safe_load(inst_dl.text)["simulation_assumption_only"] is True
    with np.load(svc.artifact(run_id, "m2-cr-simulation.npz"), allow_pickle=False) as arrays:
        np.testing.assert_array_equal(
            arrays["source_wavelength_m"], np.linspace(200.0 * 1e-9, 1100.0 * 1e-9, 12001)
        )

    # Out-of-instrument plot range is rejected with 422.
    bad_plot = client.post(
        "/api/m2/simulator/run",
        json={
            "instrument_preset": "generic_silicon_oes_v1",
            "plot_wavelength_min_nm": 150.0,
            "plot_wavelength_max_nm": 950.0,
        },
    )
    assert bad_plot.status_code == 422


def test_eedf_cr_rejects_missing_convention_and_missing_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = m2_simulator.M2SimulatorService(
        runs_root=tmp_path / "runs",
        puech_raw=tmp_path / "missing_puech.txt",
        stepwise_manifest=tmp_path / "missing_stepwise.yaml",
        mixing_manifest=tmp_path / "missing_mixing.yaml",
    )
    client = _bind_service(monkeypatch, svc)

    missing_conv = client.post(
        "/api/m2/simulator/eedf-cr",
        json={
            "energy_eV": [0.0, 20.0, 40.0],
            "probability_per_eV": [0.0, 0.05, 0.0],
            "omitted_probability": 0.0,
            "description": "triangle",
            "electron_density_m3": 1.0e16,
            "neutral_argon_density_m3": 1.0e21,
            "beta_1s4": 0.01,
            "beta_1s2": 0.1,
        },
    )
    assert missing_conv.status_code == 422

    missing_src = client.post(
        "/api/m2/simulator/eedf-cr",
        json={
            "energy_eV": [0.0, 20.0, 40.0],
            "probability_per_eV": [0.0, 0.05, 0.0],
            "omitted_probability": 0.0,
            "description": "triangle",
            "energy_gap_convention": "atomic_gap",
            "electron_density_m3": 1.0e16,
            "neutral_argon_density_m3": 1.0e21,
            "beta_1s4": 0.01,
            "beta_1s2": 0.1,
        },
    )
    assert missing_src.status_code == 409


@pytest.mark.local_raw_data
@pytest.mark.parametrize("convention", ["atomic_gap", "nominal_threshold"])
def test_eedf_cr_solves_15_state_139_process_on_public_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, convention: str
) -> None:
    svc = m2_simulator.M2SimulatorService(runs_root=tmp_path / "runs")
    client = _bind_service(monkeypatch, svc)

    res = client.post(
        "/api/m2/simulator/eedf-cr",
        json={
            "energy_eV": [0.0, 20.0, 40.0],
            "probability_per_eV": [0.0, 0.05, 0.0],
            "omitted_probability": 0.0,
            "description": "synthetic triangle",
            "energy_gap_convention": convention,
            "electron_density_m3": 1.0e16,
            "neutral_argon_density_m3": 1.0e21,
            "beta_1s4": 0.01,
            "beta_1s2": 0.1,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["simulation_assumption_only"] is True
    assert body["experimental_validation"] is False
    assert body["review_status"] == "unreviewed"
    assert body["energy_gap_convention"] == convention
    assert body["solver"]["state_count"] == 15
    assert body["solver"]["active_process_count"] == 139
    assert body["solver"]["col_conservation_error"] <= 1e-14
    assert body["solver"]["relative_residual"] <= 1e-10
    assert len(body["rows"]) == 54
    assert len(body["states"]) == 15
    assert sum(st["density_m3"] for st in body["states"]) == pytest.approx(1.0e21, rel=1e-9)


@pytest.mark.local_raw_data
def test_eedf_spectrum_matches_line_emission_and_changes_with_distribution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    svc = m2_simulator.M2SimulatorService(runs_root=tmp_path / "runs")
    client = _bind_service(monkeypatch, svc)
    request = {
        **EEDF_REQUEST,
        "energy_gap_convention": "atomic_gap",
        "electron_density_m3": 1.0e16,
        "neutral_argon_density_m3": 1.0e21,
        "beta_1s4": 0.01,
        "beta_1s2": 0.1,
        "line_of_sight_m": 0.05,
    }
    route = "/api/m2/simulator/eedf-spectrum"
    result = client.post(route, json=request)
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["cr"]["simulation_assumption_only"] is True
    assert body["cr"]["experimental_validation"] is False
    assert body["cr"]["review_status"] == "unreviewed"
    assert len(body["transition_ids"]) == 29
    assert np.all(np.asarray(body["expected_counts"]) >= 0)
    assert np.all(np.isfinite(body["expected_counts"]))
    assert len(body["expected_counts"]) == len(body["pixel_wavelength_nm"])
    assert len(body["saturated_mask"]) == len(body["expected_counts"])
    legacy = client.post(
        "/api/m2/simulator/eedf-cr",
        json={key: value for key, value in request.items() if key != "line_of_sight_m"},
    )
    assert legacy.status_code == 200, legacy.text
    assert body["cr"] == legacy.json()

    states = {row["state_id"]: row["density_m3"] for row in body["cr"]["states"]}
    atomic = svc._load_public_inputs().atomic_loaded.snapshot
    radiances = [
        states[line.upper_level_id] * 0.05 * line.einstein_a_s * h * c
        / (4 * np.pi * line.wavelength_nm * 1e-9)
        for line in atomic.transitions
    ]
    assert body["transition_ids"] == [line.transition_id for line in atomic.transitions]
    np.testing.assert_allclose(body["line_radiances_W_m2_sr"], radiances, rtol=1e-12, atol=0)

    other = client.post(route, json={
        **request, "energy_eV": [0.0, 10.0, 20.0, 40.0],
        "probability_per_eV": [0.0, 0.1, 0.0, 0.0],
    })
    assert other.status_code == 200, other.text
    lines = np.array(body["line_radiances_W_m2_sr"])
    changed = np.array(other.json()["line_radiances_W_m2_sr"])
    assert np.linalg.norm(lines / lines.sum() - changed / changed.sum()) > 0.01
    assert not (tmp_path / "runs").exists()

    # The caller's coarse mesh must not miss narrow EEDF-emission line cores.
    narrow_request = {
        **request, "intrinsic_gaussian_sigma_pm": 1.0, "source_grid_points": 2001,
    }
    coarse = client.post(route, json=narrow_request)
    fine = client.post(route, json={**narrow_request, "source_grid_points": 25001})
    reference = client.post(route, json={**narrow_request, "source_grid_points": 200001})
    assert coarse.status_code == fine.status_code == reference.status_code == 200
    coarse_counts = np.asarray(coarse.json()["expected_counts"])
    fine_counts = np.asarray(fine.json()["expected_counts"])
    reference_counts = np.asarray(reference.json()["expected_counts"])
    assert np.max(coarse_counts) > 100.0 * np.median(coarse_counts)
    assert coarse.json()["resolved_source_grid_points"] > 2001
    # The measured L1 errors for this 1 pm case are 0.1183% and 0.0724%.
    # Keep 0.2% as a fixture-specific regression bound, not a general accuracy claim.
    coarse_l1 = np.abs(coarse_counts - reference_counts).sum() / reference_counts.sum()
    fine_l1 = np.abs(fine_counts - reference_counts).sum() / reference_counts.sum()
    assert fine_l1 < coarse_l1 < 2e-3

    invalid = client.post(route, json={**request, "instrument_preset": "not-an-instrument"})
    assert invalid.status_code == 422
