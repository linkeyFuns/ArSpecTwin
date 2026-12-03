"""M2 queue behavior without launching expensive physics in unit tests."""

import json
from threading import Event

import pytest

from arspectwin.learn.m1_frozen_predictor import digest, pin
from arspectwin.platform import m2_simulation_jobs
from arspectwin.platform.m2_simulation_jobs import M2SimulationJobs


def reference(tmp_path):
    root = tmp_path / "reference"
    root.mkdir()
    config = dict(
        schema_version="1.0.0",
        temperature_eV=3.0,
        electron_density_m3=1e16,
        beta_1s4=0.01,
        beta_1s2=0.1,
        onset_policy="clipped_table",
        exposures_s=[0.1],
        noise_seed=20261025,
    )
    (root / "request.snapshot.json").write_text(
        json.dumps(dict(demo_config=config)), encoding="utf-8"
    )
    manifest = dict(
        status="completed",
        source_bindings=[],
        output_hashes={"request.snapshot.json": pin(root / "request.snapshot.json")["sha256"]},
    )
    manifest["content_sha256"] = digest(manifest)
    (root / "demo.manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root, config


def test_reports_root_rebases_simulation_reference(tmp_path, monkeypatch):
    base, config = reference(tmp_path)
    monkeypatch.setattr(m2_simulation_jobs, "DEFAULT_REFERENCE_RELATIVE", base.name)
    app = M2SimulationJobs(
        tmp_path / "jobs", reports_root=tmp_path, runner=lambda *args: None
    )
    try:
        assert app.catalog()["defaults"] == config
    finally:
        app.close()


def test_reports_root_missing_simulation_reference_is_explicit(tmp_path):
    with pytest.raises(ValueError, match="reports_root missing required simulation reference"):
        M2SimulationJobs(tmp_path / "jobs", reports_root=tmp_path / "missing-reports")


def test_catalog_does_not_execute_and_invalid_request_creates_no_job(tmp_path):
    base, config = reference(tmp_path)
    calls = []
    app = M2SimulationJobs(
        tmp_path / "jobs", reference=base, runner=lambda *args: calls.append(args)
    )
    try:
        assert app.catalog()["defaults"] == config
        assert app.catalog()["runs"] == [] and calls == []
        with pytest.raises(ValueError):
            app.submit(dict(config, temperature_eV=2.5))
        assert app.catalog()["runs"] == []
    finally:
        app.close()


def test_busy_job_and_failure_are_retained_without_retry(tmp_path):
    base, config = reference(tmp_path)
    entered, release = Event(), Event()
    calls = []

    def fail(*args):
        calls.append(args)
        entered.set()
        assert release.wait(5)
        raise RuntimeError("controlled simulation failure")

    app = M2SimulationJobs(tmp_path / "jobs", reference=base, runner=fail)
    try:
        job = app.submit(config)
        assert entered.wait(5) and app.busy
        with pytest.raises(ValueError, match="busy"):
            app.submit(config)
        release.set()
        app.future.result(timeout=5)
        state = app.view(job["job_id"])
        assert state["status"] == "failed" and "controlled" in state["error"]["message"]
        assert not app.busy and len(calls) == 1
        assert state["artifacts"] == []
    finally:
        release.set()
        app.close()


def test_source_drift_and_traversal_are_explicit_failures(tmp_path):
    base, config = reference(tmp_path)
    app = M2SimulationJobs(tmp_path / "jobs", reference=base, runner=lambda *args: None)
    try:
        with pytest.raises(ValueError):
            app.view("../outside")
        (base / "request.snapshot.json").write_text("{}", encoding="utf-8")
        with pytest.raises(ValueError):
            app.submit(config)
        assert not app.busy
    finally:
        app.close()


def result_fixture(config_path, directory):
    from arspectwin.platform.m2_simulation_jobs import ARTIFACTS

    directory.mkdir()
    for name in ARTIFACTS:
        if name != "demo.manifest.json":
            (directory / name).write_text("software fixture", encoding="utf-8")
    (directory / "request.snapshot.json").write_text(
        json.dumps(dict(demo_config=json.loads(config_path.read_text(encoding="utf-8")))),
        encoding="utf-8",
    )
    (directory / "frames.csv").write_text(
        "frame_index,exposure_s,expected_peak_counts,nominal_saturated_pixels\n0,0.1,10,0\n",
        encoding="utf-8",
    )
    manifest = dict(
        status="completed",
        source_bindings=[],
        output_hashes={p.name: pin(p)["sha256"] for p in directory.iterdir()},
    )
    manifest["content_sha256"] = digest(manifest)
    (directory / "demo.manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_completed_result_download_checks_identity_and_allowlist(tmp_path):
    base, config = reference(tmp_path)
    app = M2SimulationJobs(tmp_path / "jobs", reference=base, runner=result_fixture)
    try:
        job = app.submit(config)
        app.future.result(timeout=5)
        view = app.view(job["job_id"])
        assert view["status"] == "completed" and len(view["frames"]) == 1
        assert app.artifact(job["job_id"], "spectra.npz").read_text() == "software fixture"
        with pytest.raises(ValueError):
            app.artifact(job["job_id"], "../config.json")
        app.artifact(job["job_id"], "spectra.npz").write_text("changed")
        with pytest.raises(ValueError, match="output changed"):
            app.view(job["job_id"])
    finally:
        app.close()
