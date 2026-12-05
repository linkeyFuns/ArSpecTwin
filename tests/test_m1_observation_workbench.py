"""Local task UI integration, using the existing nonphysical software fixture."""

import http.client
import json
import threading

import numpy as np
import pytest
from test_m1_observation_task import _prepare

from arspectwin.infer import m1_observation_task as task
from arspectwin.infer import m1_observation_workbench as web

pytestmark = pytest.mark.local_processed_data


def _app(tmp_path, monkeypatch):
    request, packet, _ = _prepare(tmp_path, monkeypatch)
    config = tmp_path / "web.json"
    config.write_text(
        json.dumps(
            dict(
                schema_version="1.0.0",
                host="127.0.0.1",
                port=8772,
                workspace_directory=str(tmp_path / "workspace"),
                packets=[dict(alias="fixture", directory=str(packet))],
                request_presets=[dict(alias="declared", path=str(request))],
                existing_tasks=[],
                max_tasks=4,
            )
        ),
        encoding="utf-8",
    )
    return web.ObservationWorkbench(config), packet


def test_registration_submission_are_truth_free_and_calculation_free(tmp_path, monkeypatch):
    app, packet = _app(tmp_path, monkeypatch)
    monkeypatch.setattr(task, "_build_backend", lambda *a, **k: pytest.fail("unexpected CPU"))
    assert not app.workspace.exists()
    with pytest.raises(web.WorkbenchError, match="registered"):
        app.submit(dict(packet_alias="fixture", preset_alias="declared"))
    original = {p.name: p.read_bytes() for p in packet.iterdir()}
    app.register(dict(packet_alias="fixture"))
    job = app.submit(dict(packet_alias="fixture", preset_alias="declared"))
    assert job["status"] == "submitted"
    assert job["optimizer_attempt_count"] == job["new_cpu_propagation_count"] == 0
    assert len(app.jobs()) == 1
    assert original == {p.name: p.read_bytes() for p in packet.iterdir()}
    for extra in (dict(targets_SI=[1] * 6), dict(output_directory="../escape")):
        with pytest.raises(ValueError):
            app.submit(dict(packet_alias="fixture", preset_alias="declared", **extra))
    reopened = web.ObservationWorkbench(app.config_path)
    assert reopened.metadata()["packets"][0]["registered"]
    assert reopened.jobs()[0]["task_id"] == job["task_id"]


def test_run_once_results_preserve_failures_and_native_objectives(tmp_path, monkeypatch):
    app, _ = _app(tmp_path, monkeypatch)
    app.register(dict(packet_alias="fixture"))
    job = app.submit(dict(packet_alias="fixture", preset_alias="declared"))
    started = app.start(job["task_id"], {})
    assert started["accepted"]
    app.worker.join(timeout=30)
    assert not app.worker.is_alive()
    status = app.status(job["task_id"])
    assert status["status"] == "completed_with_failures" and status["runner_error"] is None
    result = app.results(job["task_id"])
    assert len(result["sample_records"]) == 6
    assert "targets_SI" not in result
    good = app.spectrum(job["task_id"], 0)
    assert set(good["arms"]) == {"joint_shapes", "fixed_shapes"}
    for record in good["arms"].values():
        assert np.isclose(
            record["displayed_data_chi_square"],
            record["record"]["data_chi_square"],
            rtol=1e-10,
            atol=1e-8,
        )
    failed = app.spectrum(job["task_id"], 2)
    assert all(v is None for v in failed["arms"]["joint_shapes"]["predicted_counts"])
    assert failed["arms"]["joint_shapes"]["record"]["status"] == "sample_failed"
    with pytest.raises(web.WorkbenchError, match="once"):
        app.start(job["task_id"], {})
    root = app.job_root(job["task_id"])
    body, _ = app.download(job["task_id"], "fit-results-SI.csv")
    assert body == (root / "fit-results-SI.csv").read_bytes()
    for name in ("../request.json", "runner.claim.json", "unknown.csv"):
        with pytest.raises(web.WorkbenchError):
            app.download(job["task_id"], name)


def test_shared_worker_lease_blocks_parallel_start_and_restart_retry(tmp_path, monkeypatch):
    app, _ = _app(tmp_path, monkeypatch)
    app.register(dict(packet_alias="fixture"))
    jobs = [app.submit(dict(packet_alias="fixture", preset_alias="declared")) for _ in range(2)]
    entered, release = threading.Event(), threading.Event()

    def pending(root):
        entered.set()
        assert release.wait(timeout=10)

    monkeypatch.setattr(task, "run_observation_task", pending)
    app.start(jobs[0]["task_id"], {})
    assert entered.wait(timeout=3)
    reopened = web.ObservationWorkbench(app.config_path)
    with pytest.raises(web.WorkbenchError, match="busy"):
        reopened.start(jobs[1]["task_id"], {})
    release.set()
    app.worker.join(timeout=3)
    with pytest.raises(web.WorkbenchError, match="once"):
        reopened.start(jobs[0]["task_id"], {})


def test_worker_error_is_persisted_outside_frozen_task(tmp_path, monkeypatch):
    app, _ = _app(tmp_path, monkeypatch)
    app.register(dict(packet_alias="fixture"))
    job = app.submit(dict(packet_alias="fixture", preset_alias="declared"))
    monkeypatch.setattr(
        task,
        "run_observation_task",
        lambda root: (_ for _ in ()).throw(RuntimeError("fixture worker failure")),
    )
    app.start(job["task_id"], {})
    app.worker.join(timeout=5)
    state = app.status(job["task_id"])
    assert state["runner_error"]["error_type"] == "RuntimeError"
    assert state["runner_error"]["message"] == "fixture worker failure"
    assert task.inspect_observation_task(app.job_root(job["task_id"]))["status"] == "submitted"


def test_binding_drift_paths_and_capacity_are_rejected(tmp_path, monkeypatch):
    app, _ = _app(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        app.register(dict(packet_alias="../../elsewhere"))
    app.register(dict(packet_alias="fixture"))
    for _ in range(4):
        app.submit(dict(packet_alias="fixture", preset_alias="declared"))
    with pytest.raises(web.WorkbenchError, match="capacity"):
        app.submit(dict(packet_alias="fixture", preset_alias="declared"))
    app.config_path.write_text(app.config_path.read_text() + "\n", encoding="utf-8")
    with pytest.raises(web.WorkbenchError, match="binding"):
        app.metadata()


def test_http_same_origin_framing_and_allowlists(tmp_path, monkeypatch):
    app, _ = _app(tmp_path, monkeypatch)
    server = web.create_observation_workbench_server(app, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]

    def request(method, route, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request(method, route, body=body, headers=headers or {})
        response = conn.getresponse()
        output = response.status, response.read(), dict(response.getheaders())
        conn.close()
        return output

    try:
        code, body, headers = request("GET", "/index.zh.html")
        assert code == 200 and app.token.encode() in body
        # Frame embedding is limited to 'self' plus loopback (unified workbench); every other
        # directive stays as restrictive as before.
        policy = headers["Content-Security-Policy"]
        assert "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*" in policy
        assert "default-src 'self'" in policy and "object-src 'none'" in policy
        assert request("GET", "/api/meta", headers={"Host": "evil.example"})[0] == 403
        assert request("GET", "/api/meta", headers={"Origin": "https://evil.example"})[0] == 403
        assert request("GET", "/api/meta?path=../")[0] == 404
        payload = json.dumps(dict(packet_alias="fixture"))
        valid = {
            "Content-Type": "application/json",
            "Origin": f"http://127.0.0.1:{port}",
            "X-ArSpec-Token": app.token,
        }
        assert (
            request("POST", "/api/register", payload, {"Content-Type": "application/json"})[0]
            == 403
        )
        assert request("POST", "/api/register", payload, valid)[0] == 200
        assert (
            request(
                "POST",
                "/api/tasks",
                '{"packet_alias":"fixture","preset_alias":"declared","targets_SI":[1]}',
                valid,
            )[0]
            == 422
        )
        assert (
            request(
                "POST",
                "/api/tasks",
                '{"packet_alias":"fixture","packet_alias":"other","preset_alias":"declared"}',
                valid,
            )[0]
            == 422
        )
        assert request("POST", "/api/register", '{"packet_alias":NaN}', valid)[0] == 422
        assert request("GET", "/downloads/unknown/../../AGENTS.md")[0] == 404
        assert request("DELETE", "/api/tasks")[0] == 405
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_existing_results_are_read_only_and_sources_remain_frozen(tmp_path, monkeypatch):
    app, _ = _app(tmp_path, monkeypatch)
    app.register(dict(packet_alias="fixture"))
    job = app.submit(dict(packet_alias="fixture", preset_alias="declared"))
    task.run_observation_task(app.job_root(job["task_id"]))
    saved = app.job_root(job["task_id"])
    config = json.loads(app.config_path.read_bytes())
    config["workspace_directory"] = str(tmp_path / "separate-workspace")
    config["existing_tasks"] = [dict(alias="saved", directory=str(saved))]
    other_config = tmp_path / "readonly.json"
    other_config.write_text(json.dumps(config), encoding="utf-8")
    before = {p.name: p.read_bytes() for p in saved.iterdir()}
    monkeypatch.setattr(task, "run_observation_task", lambda *a: pytest.fail("read-only ran CPU"))
    other = web.ObservationWorkbench(other_config)
    assert other.status("saved")["read_only"]
    assert len(other.results("saved")["sample_records"]) == 6
    with pytest.raises(web.WorkbenchError, match="read-only"):
        other.start("saved", {})
    assert before == {p.name: p.read_bytes() for p in saved.iterdir()}


def test_workspace_cannot_overlap_inputs_or_resume_retained_lease(tmp_path, monkeypatch):
    app, packet = _app(tmp_path, monkeypatch)
    bad = json.loads(app.config_path.read_bytes())
    bad["workspace_directory"] = str(packet / "output")
    path = tmp_path / "overlap.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="outside"):
        web.ObservationWorkbench(path)
    app.register(dict(packet_alias="fixture"))
    job = app.submit(dict(packet_alias="fixture", preset_alias="declared"))
    lease = app.workspace / "runner.lease.json"
    lease.write_text('{"job_id":"interrupted","status":"retained"}', encoding="utf-8")
    restarted = web.ObservationWorkbench(app.config_path)
    with pytest.raises(web.WorkbenchError, match="interrupted lease"):
        restarted.start(job["task_id"], {})
    assert json.loads(lease.read_bytes())["job_id"] == "interrupted"
    assert restarted.status(job["task_id"])["status"] == "submitted"
