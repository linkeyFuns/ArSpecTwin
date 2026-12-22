"""ATM-01 Ar I/Ar II 23-state coupled theoretical model tests (synthetic E2/E3)."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from arspectwin.simulate.ar_coupled_theory import (
    ATM01_PRESET_ID,
    ATM01Assumptions,
    atm01_line_table,
    atm01_process_ids,
    atm01_radiative_ids,
    build_atm01_dataset,
    build_atm01_experiment_spec,
    compute_atm01_spectra,
    independent_dense_steady_solution,
    long_time_limit_check,
    select_atm01_channels,
    solve_atm01_steady,
    solve_atm01_truncation_loss,
    spectrum_integration_check,
)
from backend import workbench_cli
from backend.coupled_cr_workbench import CoupledCRWorkbenchService
from backend.main import app
from backend.routers import scene_lab


def test_atm01_dataset_topology_and_provenance() -> None:
    dataset = build_atm01_dataset()
    assert dataset.origin == "synthetic"
    assert len(dataset.snapshot.levels) == 23
    assert len(dataset.processes) >= 60
    assert len(dataset.snapshot.transitions) == 27
    level_by_id = {level.level_id: level for level in dataset.snapshot.levels}
    assert sum(level.species == "ArI" for level in dataset.snapshot.levels) == 15
    assert sum(level.species == "ArII" for level in dataset.snapshot.levels) == 8
    for transition in dataset.snapshot.transitions:
        assert (
            level_by_id[transition.upper_level_id].energy_eV
            > level_by_id[transition.lower_level_id].energy_eV
        )
        assert transition.einstein_a_s > 0.0
    source_ids = [process.source_id for process in dataset.processes]
    assert len(set(source_ids)) == len(source_ids)
    assert all("not measured argon collision data" in (p.applicability.note or "")
               for p in dataset.processes)


def test_atm01_steady_balance_reference_and_long_time_limit() -> None:
    dataset = build_atm01_dataset()
    steady = solve_atm01_steady(
        dataset, electron_temperature_eV=2.0, electron_density_m3=1.0e17,
    )
    assert steady.population_m3.shape == (23,)
    assert np.all(np.isfinite(steady.population_m3))
    assert np.all(steady.population_m3 >= 0.0)
    assert abs(float(steady.population_m3.sum()) - 1.0e18) / 1.0e18 < 1.0e-12
    assert steady.residual_relative < 1.0e-12
    assert steady.ar_i_fraction + steady.ar_ii_fraction == pytest.approx(1.0, rel=1e-12)
    assert 0.05 < steady.ar_ii_fraction < 0.25
    dense, residual = independent_dense_steady_solution(
        steady.network, total_argon_m3=1.0e18,
    )
    assert residual < 1.0e-10
    assert (
        np.linalg.norm(dense - steady.population_m3)
        / np.linalg.norm(steady.population_m3)
        < 1.0e-6
    )
    long_time = long_time_limit_check(
        dataset,
        electron_temperature_eV=2.0,
        electron_density_m3=1.0e17,
        duration_s=60.0,
        max_segment_s=0.03,
    )
    assert long_time["endpoint_nonnegative"] == 1.0
    assert long_time["endpoint_conservation_error"] < 1.0e-12
    assert long_time["endpoint_vs_steady_relative_l2"] < 1.0e-6


def test_atm01_spectra_additivity_units_and_integration_convergence() -> None:
    dataset = build_atm01_dataset()
    steady = solve_atm01_steady(
        dataset, electron_temperature_eV=2.0, electron_density_m3=1.0e17,
    )
    wavelength = np.linspace(300.0e-9, 1000.0e-9, 4001)
    spectra = compute_atm01_spectra(
        dataset, steady.state_ids, steady.population_m3, wavelength,
    )
    np.testing.assert_allclose(
        spectra.mixed.spectral_density_W_m2_sr_m,
        spectra.ar_i.spectral_density_W_m2_sr_m
        + spectra.ar_ii.spectral_density_W_m2_sr_m,
        rtol=1.0e-12, atol=1.0e-15,
    )
    lookup = {
        row["transition_id"]: float(row["integrated_line_radiance_W_m2_sr"])
        for row in atm01_line_table(
            dataset, steady.state_ids, steady.population_m3, line_of_sight_m=0.05,
        )
    }
    for transition_id, radiance in zip(
        spectra.mixed.transition_ids,
        spectra.mixed.integrated_line_radiance_W_m2_sr,
        strict=True,
    ):
        assert float(radiance) == pytest.approx(lookup[transition_id], rel=1.0e-12)
    convergence = spectrum_integration_check(
        dataset, steady.state_ids, steady.population_m3,
        sample_counts=(20001, 40001),
    )
    assert convergence[-1]["relative_error"] < 1.0e-8
    assert convergence[-1]["relative_error"] <= convergence[0]["relative_error"]


def test_atm01_rate_multipliers_and_ablation_are_controllable() -> None:
    baseline_assumptions = ATM01Assumptions()
    dataset = build_atm01_dataset()
    baseline = solve_atm01_steady(
        dataset, electron_temperature_eV=2.0, electron_density_m3=1.0e17,
    )
    ion_hi = solve_atm01_steady(
        build_atm01_dataset(
            dataclasses.replace(baseline_assumptions, ionization_scale=10.0)
        ),
        electron_temperature_eV=2.0, electron_density_m3=1.0e17,
    )
    assert ion_hi.ar_ii_fraction > baseline.ar_ii_fraction
    rr_hi = solve_atm01_steady(
        build_atm01_dataset(dataclasses.replace(baseline_assumptions, rr_scale=10.0)),
        electron_temperature_eV=2.0, electron_density_m3=1.0e17,
    )
    assert rr_hi.ar_ii_fraction < baseline.ar_ii_fraction
    process_ids, radiative_ids = select_atm01_channels(dataset, include_rr=False)
    assert len(process_ids) == len(atm01_process_ids(dataset)) - 2
    assert len(radiative_ids) == len(atm01_radiative_ids(dataset))
    no_rr = solve_atm01_steady(
        dataset,
        electron_temperature_eV=2.0,
        electron_density_m3=1.0e17,
        process_ids=process_ids,
        radiative_ids=radiative_ids,
    )
    assert no_rr.ar_ii_fraction > baseline.ar_ii_fraction
    assert no_rr.residual_relative < 1.0e-10
    truncation = solve_atm01_truncation_loss(
        dataset,
        electron_temperature_eV=2.0,
        electron_density_m3=1.0e17,
        ar_iii_rate_coefficient_m3_s=1.0e-17,
    )
    assert truncation["ar_ii_fraction_of_retained"] < baseline.ar_ii_fraction


def test_atm01_workbench_preset_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = CoupledCRWorkbenchService(tmp_path / "coupled_cr")
    monkeypatch.setattr(scene_lab, "coupled_cr_service", service)
    monkeypatch.setattr(workbench_cli, "coupled_cr_service", service)
    client = TestClient(app)
    status = client.get("/api/scene-lab/virtual/coupled-cr/status")
    assert status.status_code == 200
    assert ATM01_PRESET_ID in status.json()["capability"]["available_presets"]
    steady = client.post(
        "/api/scene-lab/virtual/coupled-cr/simulate",
        json={
            "preset": ATM01_PRESET_ID,
            "electron_temperature_eV": 2.0,
            "electron_density_m3": 1.0e17,
            "save_artifact": True,
        },
    )
    assert steady.status_code == 200, steady.text
    payload = steady.json()
    assert payload["preset"] == ATM01_PRESET_ID
    assert len(payload["state_ids"]) == 23
    assert len(payload["populations_m3"][0]) == 23
    assert len(payload["expected_counts"]) == 128
    assert max(payload["expected_counts"]) > 0.0
    assert payload["evidence_level"] == "E3"
    scan = client.post(
        "/api/scene-lab/virtual/coupled-cr/scan",
        json={
            "preset": ATM01_PRESET_ID,
            "mode": "steady",
            "axis": "electron_temperature_eV",
            "values": [1.5, 2.5],
        },
    )
    assert scan.status_code == 200, scan.text
    assert scan.json()["preset"] == ATM01_PRESET_ID
    assert scan.json()["success_mask"] == [True, True]
    sensitivity = client.post(
        "/api/scene-lab/virtual/coupled-cr/sensitivity",
        json={
            "preset": ATM01_PRESET_ID,
            "electron_temperature_eV": 2.2,
            "electron_density_m3": 1.0e17,
        },
    )
    assert sensitivity.status_code == 200, sensitivity.text
    assert sensitivity.json()["preset"] == ATM01_PRESET_ID
    out_of_domain = client.post(
        "/api/scene-lab/virtual/coupled-cr/simulate",
        json={
            "preset": ATM01_PRESET_ID,
            "electron_temperature_eV": 8.0,
            "electron_density_m3": 1.0e17,
        },
    )
    assert out_of_domain.status_code == 422
    spec = build_atm01_experiment_spec(
        experiment_id="atm01-test", mode="steady",
        electron_temperature_eV=2.0, electron_density_m3=1.0e17,
    )
    assert spec.process_ids == atm01_process_ids(spec.dataset)  # type: ignore[arg-type]
    manifest_dir = tmp_path / "coupled_cr" / str(payload["run_id"])
    manifest = json.loads((manifest_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["capability_id"] == ATM01_PRESET_ID
    assert manifest["preset"] == ATM01_PRESET_ID
