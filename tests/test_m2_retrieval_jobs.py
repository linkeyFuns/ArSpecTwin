"""Retrieval queue contracts; fixture runners perform no scientific calculations."""

from shutil import copytree
from threading import Event, RLock
from types import SimpleNamespace

import pytest

from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform import m2_retrieval_jobs
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m2_retrieval_jobs import ARTIFACTS, M2RetrievalJobs
from tests.test_m2_demo_observations import miniature_library
from tests.test_m2_simulation_jobs import reference


def seal(root, name, value):
    value = dict(value)
    value.pop("content_sha256", None)
    value["output_hashes"] = {
        p.name: pin(p)["sha256"]
        for p in root.iterdir()
        if p.name not in {name, "retrieval.state.json"}
    }
    value["content_sha256"] = digest(value)
    atomic_json(root / name, value)
    return value


@pytest.fixture
def inputs(tmp_path):
    inputs_root = tmp_path / "inputs"
    inputs_root.mkdir()
    source, _ = reference(inputs_root)
    contract = dict(basis="fixed", instrument=dict(exposure_s=0.1, pixel_count=3))
    snapshot = read_json(source / "request.snapshot.json")
    atomic_json(source / "request.snapshot.json", dict(snapshot, spectrum_request=contract))
    seal(source, "demo.manifest.json", read_json(source / "demo.manifest.json"))
    library, apertures = miniature_library(inputs_root)
    atomic_json(library / "request.snapshot.json", dict(spectrum_request=contract))
    seal(library, "full-library.manifest.json", read_json(library / "full-library.manifest.json"))
    return source, library, apertures


def result_fixture(source, output, library, apertures):
    output.mkdir()
    for name in ARTIFACTS:
        if name != "retrieval.manifest.json":
            (output / name).write_bytes(b"software fixture")
    value = dict(
        status="completed",
        source_job=str(source),
        candidate_library=str(library),
        job_content_sha256=read_json(source / "demo.manifest.json")["content_sha256"],
        library_content_sha256=read_json(library / "full-library.manifest.json")["content_sha256"],
        source_bindings=[pin(apertures)],
        selected=dict(
            candidate_id="a",
            temperature_eV="3",
            density_m3="1e16",
            beta_1s4="0.01",
            beta_1s2="1",
            brightness_scale=2,
            weighted_sse=5,
        ),
        temperature_ranking=[dict(temperature_eV="3", weighted_sse=5)],
        usable_measurements=6,
        unique_usable_pixels=3,
    )
    value = seal(output, "retrieval.manifest.json", value)
    atomic_json(
        output / "retrieval.state.json",
        dict(status="completed", content_sha256=value["content_sha256"]),
    )


def make_app(tmp_path, inputs, runner=result_fixture, simulations=None):
    source, library, apertures = inputs
    return M2RetrievalJobs(
        tmp_path / "jobs",
        simulations,
        saved=(source,),
        library=library,
        apertures=apertures,
        runner=runner,
    )


def test_reports_root_rebases_default_artifact_paths(tmp_path, inputs, monkeypatch):
    source, library, apertures = inputs
    monkeypatch.setattr(m2_retrieval_jobs, "SAVED_DEMO_RELATIVE", source.relative_to(tmp_path))
    monkeypatch.setattr(m2_retrieval_jobs, "LIBRARY_RELATIVE", library.relative_to(tmp_path))
    monkeypatch.setattr(m2_retrieval_jobs, "APERTURES_RELATIVE", apertures.relative_to(tmp_path))
    app = M2RetrievalJobs(tmp_path / "jobs", reports_root=tmp_path, runner=result_fixture)
    try:
        assert app.saved == {"saved-1": source.resolve()}
        assert app.library == library.resolve()
        assert app.apertures == apertures.resolve()
        job = app.submit(dict(source_id="saved-1"))
        app.future.result(timeout=5)
        assert app.view(job["job_id"])["status"] == "completed"
    finally:
        app.close()


def test_reports_root_missing_artifacts_has_explicit_reason(tmp_path):
    with pytest.raises(ValueError, match="reports_root missing required artifacts"):
        M2RetrievalJobs(tmp_path / "jobs", reports_root=tmp_path / "missing-reports")


def test_reports_root_rejects_symlink_or_junction(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "linked-reports"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("current account cannot create symbolic links")
    with pytest.raises(ValueError, match="symlink/junction"):
        M2RetrievalJobs(tmp_path / "jobs", reports_root=link)


@pytest.mark.parametrize(
    "values",
    [
        {"source_id": "../outside"},
        {"path": "outside"},
        {"source_id": "saved-1", "truth": 3},
        {"source_id": 1},
        [],
    ],
)
def test_catalog_never_computes_and_invalid_input_creates_no_job(tmp_path, inputs, values):
    calls = []
    app = make_app(tmp_path, inputs, runner=lambda *args: calls.append(args))
    try:
        catalog = app.catalog()
        assert catalog["sources"] == [dict(source_id="saved-1", status="completed")]
        assert "config" not in str(catalog) and calls == []
        with pytest.raises(ValueError):
            app.submit(values)
        assert app.catalog()["runs"] == [] and list(app.output.iterdir()) == []
    finally:
        app.close()


def test_busy_failure_durable_and_no_retry(tmp_path, inputs):
    entered, release = Event(), Event()
    calls = []

    def fail(*args):
        calls.append(args)
        entered.set()
        assert release.wait(5)
        raise RuntimeError("controlled retrieval failure")

    app = make_app(tmp_path, inputs, fail)
    try:
        job = app.submit(dict(source_id="saved-1"))
        assert entered.wait(5) and app.busy
        with pytest.raises(ValueError, match="busy"):
            app.submit(dict(source_id="saved-1"))
        release.set()
        app.future.result(timeout=5)
        view = app.view(job["job_id"])
        assert view["status"] == "failed" and view["artifacts"] == []
        assert "controlled" in view["error"]["message"] and len(calls) == 1
        assert read_json(app.output / job["job_id"] / "job.state.json")["status"] == "failed"
    finally:
        release.set()
        app.close()


def test_success_download_and_tampering_rejected(tmp_path, inputs):
    app = make_app(tmp_path, inputs)
    try:
        job = app.submit(dict(source_id="saved-1"))
        app.future.result(timeout=5)
        view = app.view(job["job_id"])
        assert view["status"] == "completed" and view["usable_measurements"] == 6
        assert view["selected"]["temperature_eV"] == "3"
        artifact = app.artifact(job["job_id"], "retrieval.npz")
        assert artifact.read_bytes() == b"software fixture"
        for name in ("../request.json", "run.log", "retrieval.state.json"):
            with pytest.raises(ValueError, match="allowlisted"):
                app.artifact(job["job_id"], name)
        with pytest.raises(ValueError):
            app.view("../outside")
        artifact.write_bytes(b"changed")
        with pytest.raises(ValueError, match="output/state changed"):
            app.view(job["job_id"])
    finally:
        app.close()


def test_valid_but_wrong_input_result_is_failed(tmp_path, inputs):
    def wrong(*args):
        result_fixture(*args)
        output = args[1]
        value = read_json(output / "retrieval.manifest.json")
        value["job_content_sha256"] = "sha256:" + "0" * 64
        value = seal(output, "retrieval.manifest.json", value)
        atomic_json(
            output / "retrieval.state.json",
            dict(status="completed", content_sha256=value["content_sha256"]),
        )

    app = make_app(tmp_path, inputs, wrong)
    try:
        job = app.submit(dict(source_id="saved-1"))
        app.future.result(timeout=5)
        state = app.view(job["job_id"])
        assert state["status"] == "failed" and "identity mismatch" in state["error"]["message"]
        assert state["artifacts"] == []
    finally:
        app.close()


def test_incompatible_contract_rejected_before_job(tmp_path, inputs):
    source = inputs[0]
    snapshot = read_json(source / "request.snapshot.json")
    snapshot["spectrum_request"]["basis"] = "different"
    atomic_json(source / "request.snapshot.json", snapshot)
    seal(source, "demo.manifest.json", read_json(source / "demo.manifest.json"))
    app = make_app(tmp_path, inputs)
    try:
        with pytest.raises(ValueError, match="spectrum contract"):
            app.submit(dict(source_id="saved-1"))
        assert not app.jobs
    finally:
        app.close()


def test_source_drift_and_incomplete_live_job_rejected(tmp_path, inputs):
    job_id = "job-" + "a" * 16
    simulation = SimpleNamespace(
        lock=RLock(),
        jobs={job_id: dict(status="running")},
        view=lambda _: dict(status="running"),
        output=tmp_path / "simulations",
    )
    app = make_app(tmp_path, inputs, simulations=simulation)
    try:
        assert app.catalog()["sources"][-1] == dict(source_id=job_id, status="running")
        with pytest.raises(ValueError, match="completed simulation"):
            app.submit(dict(source_id=job_id))
        (inputs[0] / "request.snapshot.json").write_bytes(b"drift")
        with pytest.raises(ValueError, match="source hash mismatch"):
            app.submit(dict(source_id="saved-1"))
        assert not app.jobs
    finally:
        app.close()


def test_completed_current_session_simulation_is_retrievable(tmp_path, inputs):
    job_id = "job-" + "b" * 16
    simulation_root = tmp_path / "simulations"
    copytree(inputs[0], simulation_root / job_id / "result")
    simulation = SimpleNamespace(
        lock=RLock(),
        jobs={job_id: dict(status="completed")},
        view=lambda _: dict(status="completed"),
        output=simulation_root,
    )
    app = make_app(tmp_path, inputs, simulations=simulation)
    try:
        job = app.submit(dict(source_id=job_id))
        app.future.result(timeout=5)
        assert app.view(job["job_id"])["status"] == "completed"
        assert read_json(app.output / job["job_id"] / "request.json")["source_job"] == str(
            simulation_root / job_id / "result"
        )
    finally:
        app.close()
