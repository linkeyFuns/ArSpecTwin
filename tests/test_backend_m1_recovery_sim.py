"""Tests for simulation-only M1 noisy recovery and Fisher identifiability backend."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import m1_recovery_sim
from backend.main import create_app
from backend.routers import m1_recovery_sim as m1_recovery_sim_router
from tests.test_backend_m1_simulator import _write_minimal_fixture


def _bind_service(
    monkeypatch: pytest.MonkeyPatch, svc: m1_recovery_sim.M1RecoverySimService
) -> TestClient:
    monkeypatch.setattr(m1_recovery_sim, "service", svc)
    monkeypatch.setattr(m1_recovery_sim_router, "service", svc)
    return TestClient(create_app())


def test_recovery_sim_blocked_when_atomic_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    missing = m1_recovery_sim.DEFAULT_ATOMIC_SNAPSHOT.parent / "absent-recovery-atomic.yaml"
    svc = m1_recovery_sim.M1RecoverySimService(atomic_snapshot=missing)
    client = _bind_service(monkeypatch, svc)

    status = client.get("/api/m1/recovery-sim/status")
    assert status.status_code == 200
    payload = status.json()
    assert payload["available"] is False
    assert payload["missing"] == ["data/processed/absent-recovery-atomic.yaml"]
    assert ":\\" not in (payload["message"] or "")
    assert client.post("/api/m1/recovery-sim/run", json={}).status_code == 409


def test_recovery_sim_end_to_end_with_fixture_and_fisher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot, selection = _write_minimal_fixture(tmp_path)
    svc = m1_recovery_sim.M1RecoverySimService(
        atomic_snapshot=snapshot,
        line_selection=selection,
    )
    client = _bind_service(monkeypatch, svc)

    assert client.get("/api/m1/recovery-sim/status").json()["available"] is True

    res = client.post(
        "/api/m1/recovery-sim/run",
        json={
            "instrument_preset": "generic_silicon_oes_v1",
            "instrument_overrides": {
                "wavelength_min_nm": 650.0,
                "wavelength_max_nm": 950.0,
                "pixel_count": 512,
                "ilsf_fwhm_nm": 0.25,
                "ilsf_lorentz_fraction": 0.0,
                "exposure_s": 0.2,
                "nonlinearity_curvature": 0.0,
            },
            "seed": 7,
            "true_excitation_temperature_eV": 1.5,
            "true_total_upper_column_density_m2": 5.0e10,
            "true_intrinsic_gaussian_sigma_pm": 25.0,
            "initial_excitation_temperature_eV": 1.3,
            "initial_total_upper_column_density_m2": 4.0e10,
            "initial_intrinsic_gaussian_sigma_pm": 30.0,
            "fix_intrinsic_width": True,
            "max_evaluations": 250,
            "plot_wavelength_min_nm": 680.0,
            "plot_wavelength_max_nm": 900.0,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["simulation_assumption_only"] is True
    assert body["experimental_validation"] is False
    assert body["fit_status"] == "fitted"
    assert len(body["parameters"]) == 2
    assert body["fisher"]["full_rank"] is True
    assert body["fisher"]["numerical_rank"] == 2
    assert body["fisher"]["sigma_ln_T_exc"] is not None
    assert len(body["wavelength_nm"]) == len(body["observed_counts"]) == len(body["fitted_counts"])


def test_recovery_sim_rejects_non_gaussian_ilsf_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot, selection = _write_minimal_fixture(tmp_path)
    svc = m1_recovery_sim.M1RecoverySimService(
        atomic_snapshot=snapshot,
        line_selection=selection,
    )
    client = _bind_service(monkeypatch, svc)

    res = client.post(
        "/api/m1/recovery-sim/run",
        json={
            "instrument_preset": "generic_silicon_oes_v1",
            "instrument_overrides": {"ilsf_lorentz_fraction": 0.25},
        },
    )
    assert res.status_code == 422


@pytest.mark.local_processed_data
def test_recovery_sim_runs_on_local_nist_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = m1_recovery_sim.M1RecoverySimService()
    client = _bind_service(monkeypatch, svc)

    res = client.post(
        "/api/m1/recovery-sim/run",
        json={
            "instrument_preset": "generic_silicon_oes_v1",
            "seed": 11,
            "true_excitation_temperature_eV": 1.5,
            "true_total_upper_column_density_m2": 5.0e10,
            "true_intrinsic_gaussian_sigma_pm": 20.0,
            "initial_excitation_temperature_eV": 1.3,
            "initial_total_upper_column_density_m2": 3.5e10,
            "initial_intrinsic_gaussian_sigma_pm": 25.0,
            "fix_intrinsic_width": False,
            "max_evaluations": 300,
            "plot_wavelength_min_nm": 650.0,
            "plot_wavelength_max_nm": 950.0,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["fit_status"] == "fitted"
    assert len(body["parameters"]) == 3
    assert body["fisher"]["numerical_rank"] == 3
    assert body["usable_pixel_count"] > 0
