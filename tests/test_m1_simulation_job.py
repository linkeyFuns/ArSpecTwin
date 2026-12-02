"""Durable job contracts; mocked backend fixtures are not physical validation."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
import yaml
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.simulate import m1_simulation_job as jobs
from arspectwin.simulate.m1_operating_sweep import BuiltM1OperatingSweep


def _request(tmp_path: Path) -> Path:
    parent = tmp_path / "software-fixture-parent"
    parent.mkdir()
    marker = parent / "software-fixture.txt"
    marker.write_text("structural fixture, not atomic or experimental data\n", encoding="utf-8")
    (parent / "m1-simulation-demo.manifest.json").write_text(
        json.dumps(
            {
                "source_records": [
                    {
                        "role": "software_fixture",
                        "path": str(marker),
                        "sha256": file_sha256(marker),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    request = tmp_path / "request.yaml"
    request.write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.0.0",
                "job_id": "software-contract-test",
                "backend": "m1_operating_sweep_cpu",
                "operating_sweep": {
                    "schema_version": "1.0.0",
                    "sweep_id": "software-contract-test",
                    "source_demo_directory": parent.name,
                    "source_case_id": "control",
                    "random_seed": 123,
                    "noisy_replicates": 1,
                    "grid_relative_tolerance": 1e-3,
                    "plot_wavelength_bounds_m": [650e-9, 950e-9],
                    "focus_wavelength_bounds_m": [749.5e-9, 752.5e-9],
                    "scenarios": [{"scenario_id": "reference", "group": "reference"}],
                },
            }
        ),
        encoding="utf-8",
    )
    return request


def _backend(monkeypatch: pytest.MonkeyPatch, *, qc_status: str = "ready") -> None:
    def build(path: Path) -> BuiltM1OperatingSweep:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        return BuiltM1OperatingSweep(
            {
                "config": config,
                "source_records": [
                    {
                        "role": "operating_config",
                        "path": str(path),
                        "sha256": file_sha256(path),
                    }
                ],
                "case_records": [{"status": qc_status}],
                "sample_records": [
                    {"status": "source_failed" if qc_status != "ready" else "sampled"},
                    {"status": "source_failed" if qc_status != "ready" else "sampled"},
                ],
                "sample_count": 2,
                "new_noise_draw_count": 1 if qc_status == "ready" else 0,
            },
            {},
        )

    def write(built: BuiltM1OperatingSweep, directory: Path) -> Path:
        directory.mkdir()
        (directory / jobs.SWEEP_MANIFEST).write_text(json.dumps(built.payload), encoding="utf-8")
        return directory

    monkeypatch.setattr(jobs, "build_m1_operating_sweep", build)
    monkeypatch.setattr(jobs, "write_m1_operating_sweep", write)
    monkeypatch.setattr(jobs, "validate_m1_operating_sweep", lambda root: None)


def test_submit_freezes_request_without_simulation_and_refuses_overwrite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = _request(tmp_path)
    monkeypatch.setattr(
        jobs, "build_m1_operating_sweep", lambda path: pytest.fail("submit ran CPU")
    )
    root = jobs.submit_m1_simulation_job(request, tmp_path / "job")
    state = jobs.inspect_m1_simulation_job(root)
    assert state["status"] == "queued"
    assert state["artifacts"] == [] and state["result"] is None
    frozen = (root / "request.yaml").read_bytes()
    request.write_text("user subsequently changed the request\n", encoding="utf-8")
    assert (root / "request.yaml").read_bytes() == frozen
    jobs.validate_m1_simulation_job(root)
    with pytest.raises(FileExistsError, match="overwrite"):
        jobs.submit_m1_simulation_job(root / "request.yaml", root)


def test_one_execution_records_lifecycle_and_rejects_rerun(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _backend(monkeypatch)
    root = jobs.submit_m1_simulation_job(_request(tmp_path), tmp_path / "job")
    state = jobs.run_m1_simulation_job(root)
    assert state["status"] == "completed"
    assert [event["status"] for event in state["history"]] == ["queued", "running", "completed"]
    assert state["result"]["case_count"] == 1
    assert state["result"]["all_cases_ready"] is True
    assert state["result"]["sample_count"] == 2
    assert state["artifacts"][0]["path"] == f"outputs/{jobs.SWEEP_MANIFEST}"
    jobs.validate_m1_simulation_job(root)
    before = (root / jobs.STATE_NAME).read_bytes()
    with pytest.raises(ValueError, match="queued"):
        jobs.run_m1_simulation_job(root)
    assert (root / jobs.STATE_NAME).read_bytes() == before


def test_completed_job_does_not_hide_failed_physical_slots(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _backend(monkeypatch, qc_status="model_failed")
    root = jobs.submit_m1_simulation_job(_request(tmp_path), tmp_path / "job")
    state = jobs.run_m1_simulation_job(root)
    assert state["status"] == "completed"  # Workflow completion, not physics success.
    assert state["result"]["all_cases_ready"] is False
    assert state["result"]["case_status_counts"] == {"model_failed": 1}
    assert state["result"]["sample_status_counts"] == {"source_failed": 2}
    jobs.validate_m1_simulation_job(root)


def test_failure_keeps_partial_files_and_explicit_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _backend(monkeypatch)

    def fail_write(built: object, directory: Path) -> Path:
        directory.mkdir()
        (directory / "partial-software-fixture.txt").write_text(
            "not physical data", encoding="utf-8"
        )
        raise OSError("injected structural writer failure")

    monkeypatch.setattr(jobs, "write_m1_operating_sweep", fail_write)
    root = jobs.submit_m1_simulation_job(_request(tmp_path), tmp_path / "job")
    state = jobs.run_m1_simulation_job(root)
    assert state["status"] == "failed"
    assert state["error"]["type"] == "OSError"
    assert "structural writer failure" in state["error"]["message"]
    assert state["artifacts"][0]["path"] == "outputs/partial-software-fixture.txt"
    jobs.validate_m1_simulation_job(root)


def test_source_drift_is_failed_job_not_silent_rebinding(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = _request(tmp_path)
    root = jobs.submit_m1_simulation_job(request, tmp_path / "job")
    (tmp_path / "software-fixture-parent/software-fixture.txt").write_text(
        "changed", encoding="utf-8"
    )
    monkeypatch.setattr(jobs, "build_m1_operating_sweep", lambda path: pytest.fail("stale CPU run"))
    state = jobs.run_m1_simulation_job(root)
    assert state["status"] == "failed"
    assert "source hash mismatch" in state["error"]["message"]
    assert state["artifacts"] == []
    jobs.validate_m1_simulation_job(root)  # An honestly recorded drift failure remains inspectable.


def test_existing_claim_cannot_be_stolen(tmp_path: Path) -> None:
    root = jobs.submit_m1_simulation_job(_request(tmp_path), tmp_path / "job")
    (root / jobs.CLAIM_NAME).write_text("structural race marker", encoding="utf-8")
    before = (root / jobs.STATE_NAME).read_bytes()
    with pytest.raises(FileExistsError, match="claim"):
        jobs.run_m1_simulation_job(root)
    assert (root / jobs.STATE_NAME).read_bytes() == before


def test_two_workers_can_claim_only_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _backend(monkeypatch)
    root = jobs.submit_m1_simulation_job(_request(tmp_path), tmp_path / "job")
    original = jobs.inspect_m1_simulation_job
    barrier = Barrier(2)

    def read_before_race(path: Path) -> dict:
        state = original(path)
        barrier.wait(timeout=10)
        return state

    def attempt() -> str:
        try:
            return jobs.run_m1_simulation_job(root)["status"]
        except FileExistsError:
            return "claim_blocked"

    monkeypatch.setattr(jobs, "inspect_m1_simulation_job", read_before_race)
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: attempt(), range(2)))
    assert sorted(outcomes) == ["claim_blocked", "completed"]
    monkeypatch.setattr(jobs, "inspect_m1_simulation_job", original)
    jobs.validate_m1_simulation_job(root)


def test_existing_outputs_are_retained_not_overwritten(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _backend(monkeypatch)
    root = jobs.submit_m1_simulation_job(_request(tmp_path), tmp_path / "job")
    (root / "outputs").write_text("pre-existing software marker", encoding="utf-8")
    state = jobs.run_m1_simulation_job(root)
    assert state["status"] == "failed"
    assert "refusing to overwrite" in state["error"]["message"]
    assert state["artifacts"][0]["path"] == "outputs"
    assert (root / "outputs").read_text(encoding="utf-8") == "pre-existing software marker"
    jobs.validate_m1_simulation_job(root)


def test_request_snapshot_drift_during_cpu_cannot_claim_completion(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _backend(monkeypatch)
    original_build = jobs.build_m1_operating_sweep

    def change_request(path: Path) -> BuiltM1OperatingSweep:
        built = original_build(path)
        (path.parent / "request.yaml").write_text("changed software marker", encoding="utf-8")
        return built

    monkeypatch.setattr(jobs, "build_m1_operating_sweep", change_request)
    root = jobs.submit_m1_simulation_job(_request(tmp_path), tmp_path / "job")
    state = jobs.run_m1_simulation_job(root)
    assert state["status"] == "failed" and "snapshot hash" in state["error"]["message"]
    assert not (root / "outputs").exists()


def test_keyboard_interrupt_is_preserved_then_propagated(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = jobs.submit_m1_simulation_job(_request(tmp_path), tmp_path / "job")

    def interrupt(path: Path) -> BuiltM1OperatingSweep:
        raise KeyboardInterrupt("software interrupt fixture")

    monkeypatch.setattr(jobs, "build_m1_operating_sweep", interrupt)
    with pytest.raises(KeyboardInterrupt):
        jobs.run_m1_simulation_job(root)
    state = jobs.inspect_m1_simulation_job(root)
    assert state["status"] == "failed" and state["error"]["type"] == "KeyboardInterrupt"


def test_inventory_and_rehashed_result_corruption_are_detected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _backend(monkeypatch)
    root = jobs.submit_m1_simulation_job(_request(tmp_path), tmp_path / "job")
    jobs.run_m1_simulation_job(root)
    path = root / jobs.STATE_NAME
    state = json.loads(path.read_text(encoding="utf-8"))
    state["result"]["case_count"] = 999
    jobs._write_state(root, state)
    with pytest.raises(ValueError, match="result replay"):
        jobs.validate_m1_simulation_job(root)
    state["result"]["case_count"] = 1
    jobs._write_state(root, state)
    (root / "outputs/unindexed.txt").write_text("software marker", encoding="utf-8")
    with pytest.raises(ValueError, match="artifact inventory"):
        jobs.inspect_m1_simulation_job(root)


def test_snapshot_tamper_and_invalid_request_do_not_start_cpu(tmp_path: Path) -> None:
    request = _request(tmp_path)
    root = jobs.submit_m1_simulation_job(request, tmp_path / "job")
    (root / "operating.config.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="snapshot hash"):
        jobs.run_m1_simulation_job(root)
    raw = yaml.safe_load(request.read_text(encoding="utf-8"))
    raw["job_id"] = "../unsafe"
    request.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ValueError):
        jobs.submit_m1_simulation_job(request, tmp_path / "not-created")
    assert not (tmp_path / "not-created").exists()


def test_cli_submit_inspect_run_validate_and_failed_exit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _backend(monkeypatch)
    request = _request(tmp_path)
    root = tmp_path / "cli-job"
    runner = CliRunner()
    submit = runner.invoke(app, ["simulate", "submit-m1-job", str(request), str(root)])
    assert submit.exit_code == 0, submit.output
    status = runner.invoke(app, ["simulate", "inspect-m1-job", str(root)])
    assert status.exit_code == 0 and json.loads(status.output)["status"] == "queued"
    run = runner.invoke(app, ["simulate", "run-m1-job", str(root)])
    assert run.exit_code == 0 and "completed" in run.output
    valid = runner.invoke(app, ["simulate", "validate-m1-job", str(root)])
    assert valid.exit_code == 0, valid.output
    failed_root = jobs.submit_m1_simulation_job(request, tmp_path / "cli-failed-job")
    monkeypatch.setattr(
        jobs,
        "build_m1_operating_sweep",
        lambda path: (_ for _ in ()).throw(
            ValueError("injected software failure"),
        ),
    )
    failed = runner.invoke(app, ["simulate", "run-m1-job", str(failed_root)])
    assert failed.exit_code == 1 and "failed" in failed.output
    assert (
        jobs.inspect_m1_simulation_job(failed_root)["error"]["message"]
        == "injected software failure"
    )
