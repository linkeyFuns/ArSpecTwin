"""Two-node orchestration regression; expensive numerical calls are replaced."""

from dataclasses import make_dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arspectwin.kinetics.temperature_rate_bundle import PairedRate
from arspectwin.learn.m1_frozen_predictor import pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json
from workflows import build_m2_local_nodes as workflow
from workflows.build_m2_ngfsrdw_comparison import _rows
from workflows.m2_local_nodes_recovery import load_recovery

ROOT = Path(__file__).resolve().parents[1]
FAILED = ROOT / "reports/m2_local_temperature_nodes_20261026_v0.1.0"


pytestmark = pytest.mark.local_reports


@pytest.mark.parametrize("recover", [False, True])
def test_two_nodes_save_diagnostics_and_complete_without_recreating_csv(
    tmp_path, monkeypatch, recover
):
    rates = [PairedRate.model_validate(r) for r in read_json(FAILED / "rates.json")["rate_records"]]
    saved = _rows(FAILED / "rate-diagnostics.csv")
    fields = [k for k in saved[0] if k not in ("temperature_eV", "family", "process_id")]
    diagnostic_type = make_dataclass("Diagnostic", fields)
    lookup = {(r.electron_temperature_eV, r.onset_policy, r.process_id): r for r in rates}
    monkeypatch.setattr(workflow, "load_recovery", lambda *args: (lookup, saved, []))

    def average(mapped, atomic, te, *, onset_policy):
        row = next(
            r
            for r in rates
            if (r.electron_temperature_eV, r.onset_policy, r.process_id)
            == (te, onset_policy, mapped.process.process_id)
        )
        diag = next(
            d
            for d in saved
            if (d["onset_policy"], d["process_id"]) == (onset_policy, row.process_id)
        )
        return row, diagnostic_type(**{k: diag[k] for k in fields})

    monkeypatch.setattr(workflow, "average_excited_rate", average)
    monkeypatch.setattr(workflow, "checked_parent", lambda *args: ({}, []))
    monkeypatch.setattr(workflow, "parallel_check", lambda bindings: None)
    monkeypatch.setattr(
        workflow,
        "solve_population",
        lambda *args: SimpleNamespace(population_m3=np.full(15, 1 / 15), condition_number=1.0),
    )
    monkeypatch.setattr(workflow, "population_diagnostics", lambda *args: {})
    monkeypatch.setattr(
        workflow,
        "simulate_population_spectrum",
        lambda **kwargs: SimpleNamespace(
            integrated_line_radiance_W_m2_sr=np.ones(29),
            source_wavelength_m=np.array([650e-9, 1100e-9]),
            source_spectral_density_W_m2_sr_m=np.ones(2),
            observation=SimpleNamespace(
                pixel_centers_m=np.linspace(650e-9, 1100e-9, 8192),
                expected_linear_counts=np.ones(8192),
            ),
            diagnostics={"max_relative_branch_integral_error": 0.0},
        ),
    )
    monkeypatch.setattr(workflow, "write_outputs", lambda *args: [])
    result = workflow.build(
        ROOT / "configs/m2_local_temperature_nodes_20261026.json",
        tmp_path / "new",
        recovery_checkpoint=tmp_path if recover else None,
    )
    assert result["status"] == "completed"
    assert result["new_rate_averages"] == (80 if recover else 160)
    assert result["reused_excited_coefficients"] == (80 if recover else 0)
    rows = _rows(tmp_path / "new/rate-diagnostics.csv")
    assert len(rows) == 160
    assert {float(r["temperature_eV"]) for r in rows} == {2.25, 2.75}
    for te in (2.25, 2.75):
        assert len(_rows(tmp_path / f"new/rate-diagnostics-{te:g}eV.csv")) == 80
    with np.load(tmp_path / "new/nodes.npz", allow_pickle=False) as z:
        assert z["expected_linear_counts"].shape == (2, 2, 8192)


@pytest.fixture
def recovery_fixture(tmp_path):
    checkpoint = tmp_path / "checkpoint"
    failed = tmp_path / "failed"
    checkpoint.mkdir()
    failed.mkdir()
    workflow_path = tmp_path / "workflow.py"
    workflow_path.write_text("new orchestration", encoding="utf-8")
    snapshot = checkpoint / "build_m2_local_nodes.snapshot.py"
    snapshot.write_text("old orchestration", encoding="utf-8")
    physics = tmp_path / "physics.py"
    physics.write_text("unchanged physics", encoding="utf-8")
    manifest = read_json(FAILED / "local-nodes.manifest.json")
    manifest["source_bindings"] = [dict(pin(snapshot), path=str(workflow_path)), pin(physics)]
    atomic_json(failed / "local-nodes.manifest.json", manifest)
    for name in ("rates.json", "rate-diagnostics.csv", "request.snapshot.json"):
        (failed / name).write_bytes((FAILED / name).read_bytes())
    cp = dict(
        status="failed_run_preserved_quota_stop",
        failed_directory=str(failed),
        protected_files=[pin(p) for p in failed.iterdir()],
        source_snapshot_sha256=pin(snapshot)["sha256"],
    )
    atomic_json(checkpoint / "checkpoint.json", cp)
    request = read_json(ROOT / "configs/m2_local_temperature_nodes_20261026.json")
    return checkpoint, workflow_path, request, physics


def test_recovery_uses_snapshot_and_preserves_failed_identity(recovery_fixture):
    checkpoint, workflow_path, request, _ = recovery_fixture
    rates, diagnostics, sources = load_recovery(checkpoint, workflow_path, request)
    assert len(rates) == 188 and len(diagnostics) == 80
    assert str(workflow_path) not in {r["path"] for r in sources}
    assert str(checkpoint / "build_m2_local_nodes.snapshot.py") in {r["path"] for r in sources}


@pytest.mark.parametrize("change", ["file", "physics", "snapshot", "request", "diagnostics"])
def test_recovery_rejects_changed_evidence(recovery_fixture, change):
    checkpoint, workflow_path, request, physics = recovery_fixture
    failed = Path(read_json(checkpoint / "checkpoint.json")["failed_directory"])
    if change == "request":
        request["beta_1s2"] = 0.2
    elif change == "diagnostics":
        # Even a freshly fingerprinted CSV cannot omit/duplicate an integration identity.
        rows = _rows(failed / "rate-diagnostics.csv")
        rows[-1] = rows[0]
        (failed / "rate-diagnostics.csv").unlink()
        workflow._csv(failed / "rate-diagnostics.csv", rows)
        cp = read_json(checkpoint / "checkpoint.json")
        cp["protected_files"] = [pin(p) for p in failed.iterdir()]
        atomic_json(checkpoint / "checkpoint.json", cp)
    else:
        target = {
            "file": failed / "rates.json",
            "physics": physics,
            "snapshot": checkpoint / "build_m2_local_nodes.snapshot.py",
        }[change]
        target.write_text("changed", encoding="utf-8")
    with pytest.raises((ValueError, RuntimeError)):
        load_recovery(checkpoint, workflow_path, request)
