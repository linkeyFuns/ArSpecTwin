"""P1 production preset integration tests (owner-approved local-source hybrid)."""

from __future__ import annotations

import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from arspectwin.simulate.ar_coupled_theory import (
    ATM01_MODEL_VERSION,
    ATM01_P1_MODEL_VERSION,
    ATM01_P1_PRESET_ID,
    ATM01_PRESET_ID,
    P1LxcatSourceUnavailableError,
    atm01_model_identity,
    build_atm01_dataset,
    build_atm01_experiment_spec,
)
from backend import workbench_cli
from backend.coupled_cr_workbench import CoupledCRWorkbenchService
from backend.main import app
from backend.routers import scene_lab

_ROOT = Path(__file__).resolve().parents[1]


def test_p1_preset_requires_local_sources(tmp_path: Path) -> None:
    baseline = build_atm01_dataset()
    # Baseline default stays the frozen synthetic 2.0.0 model.
    assert baseline.snapshot.snapshot_id == "atm01-ar-coupled-23state-aligned-v2"
    assert ATM01_MODEL_VERSION == "atm01-aligned-assumptions/2.0.0"
    assert len(baseline.processes) == 152
    assert len(baseline.snapshot.transitions) == 37
    with pytest.raises(P1LxcatSourceUnavailableError):
        build_atm01_dataset(ar_i_rate_source="lxcat_puech_ngfsrdw", project_root=tmp_path)


@pytest.mark.local_raw_data
@pytest.mark.local_reports
def test_p1_preset_builds_hybrid_dataset_and_preserves_baseline() -> None:
    baseline_before = build_atm01_dataset()
    baseline_identity = atm01_model_identity(baseline_before)
    p1 = build_atm01_dataset(
        ar_i_rate_source="lxcat_puech_ngfsrdw", onset_policy="zero_onset",
        project_root=_ROOT,
    )
    baseline_after = build_atm01_dataset()
    assert atm01_model_identity(baseline_after) == baseline_identity
    assert ATM01_P1_MODEL_VERSION == "atm01-aligned-assumptions/3.0.0"
    assert p1.origin == "synthetic"  # explicit hybrid dataset; not external admission
    assert p1.snapshot.snapshot_id == "atm01-ar-coupled-23state-aligned-v3-lxcat-p1"
    assert len(p1.snapshot.levels) == 23
    assert len(p1.snapshot.transitions) == 37
    assert len(p1.processes) == 152
    assert atm01_model_identity(p1) != baseline_identity
    base_proc = {process.process_id: process for process in baseline_before.processes}
    p1_proc = {process.process_id: process for process in p1.processes}
    p1_source_ids = {
        "lxcat-puech-ar-20260911",
        "lxcat-ngfsrdw-ar-stepwise-20261203",
        "lxcat-ngfsrdw-ar-mixing-20261203",
    }
    ar_i_updated = [
        process.process_id for process in p1.processes
        if process.process_id.startswith(("exc:I:", "deexc:I:"))
        and process.source_id in p1_source_ids
    ]
    assert len(ar_i_updated) == 108
    assert p1_proc["ion:I:g->ArII:g1"].source_id == base_proc["ion:I:g->ArII:g1"].source_id
    assert p1_proc["exc:II:g1->g2"].source_id == base_proc["exc:II:g1->g2"].source_id
    source_by_id = {source.source_id: source for source in p1.snapshot.sources}
    assert {source_by_id[sid].license_status.value for sid in p1_source_ids} == {"restricted"}
    # Changed Ar I rates must be positive and differ from the synthetic baseline.
    assert p1_proc["exc:I:ArI:g->ArI:4s1"].values[6] > 0.0
    assert (
        p1_proc["exc:I:ArI:g->ArI:4s1"].values[6]
        != base_proc["exc:I:ArI:g->ArI:4s1"].values[6]
    )
    # Detailed balance check at 2 eV on one sourced pair.
    exc = p1_proc["exc:I:ArI:4s1->ArI:4p1"].values[6]
    deexc = p1_proc["deexc:I:ArI:4p1->ArI:4s1"].values[6]
    levels = {level.level_id: level for level in p1.snapshot.levels}
    gap = levels["ArI:4p1"].energy_eV - levels["ArI:4s1"].energy_eV
    expected = (
        exc * levels["ArI:4s1"].degeneracy / levels["ArI:4p1"].degeneracy
        * math.exp(gap / 2.0)
    )
    assert deexc == pytest.approx(expected, rel=1e-10)
    spec = build_atm01_experiment_spec(
        experiment_id="p1-preset-test", mode="steady",
        electron_temperature_eV=2.0, electron_density_m3=1.0e17,
        ar_i_rate_source="lxcat_puech_ngfsrdw", project_root=_ROOT,
    )
    assert spec.dataset is not None
    assert spec.dataset.snapshot.snapshot_id == p1.snapshot.snapshot_id  # type: ignore[union-attr]


@pytest.mark.local_raw_data
@pytest.mark.local_reports
def test_workbench_exposes_p1_preset_when_local_sources_available(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = CoupledCRWorkbenchService(tmp_path / "coupled_cr")
    monkeypatch.setattr(scene_lab, "coupled_cr_service", service)
    monkeypatch.setattr(workbench_cli, "coupled_cr_service", service)
    client = TestClient(app)
    status = client.get("/api/scene-lab/virtual/coupled-cr/status")
    assert status.status_code == 200
    capability = status.json()["capability"]
    assert ATM01_P1_PRESET_ID in capability["available_presets"]
    assert capability["atm01_p1_preset_available"] is True
    assert any(
        option["id"] == ATM01_P1_PRESET_ID for option in capability["preset_options"]
    )
    p1 = client.post(
        "/api/scene-lab/virtual/coupled-cr/simulate",
        json={
            "preset": ATM01_P1_PRESET_ID,
            "electron_temperature_eV": 2.0,
            "electron_density_m3": 1.0e17,
        },
    )
    assert p1.status_code == 200, p1.text
    p1_payload = p1.json()
    assert p1_payload["preset"] == ATM01_P1_PRESET_ID
    assert len(p1_payload["state_ids"]) == 23
    assert len(p1_payload["populations_m3"][0]) == 23
    assert p1_payload["evidence_level"] == "E3"
    baseline = client.post(
        "/api/scene-lab/virtual/coupled-cr/simulate",
        json={
            "preset": ATM01_PRESET_ID,
            "electron_temperature_eV": 2.0,
            "electron_density_m3": 1.0e17,
        },
    )
    assert baseline.status_code == 200, baseline.text
    p1_pop = dict(zip(p1_payload["state_ids"], p1_payload["populations_m3"][0], strict=True))
    base_payload = baseline.json()
    base_pop = dict(zip(base_payload["state_ids"], base_payload["populations_m3"][0], strict=True))
    assert p1_pop["ArII:g1"] != pytest.approx(base_pop["ArII:g1"], rel=1e-3)
    assert p1_pop["ArI:4s1"] < base_pop["ArI:4s1"]
