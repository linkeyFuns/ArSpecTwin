"""Software-only fixtures for explicit native-job UI execution and retention."""

import json
from threading import Event, Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from arspectwin.learn.m1_frozen_predictor import canonical, pin
from arspectwin.platform.m1_native_jobs import NativeJobBrowser, NativeRunRequest, create_native_hub


@pytest.fixture
def browser(tmp_path, monkeypatch):
    import arspectwin.platform.m1_native_jobs as module

    jobs = tmp_path / "jobs"
    jobs.mkdir()
    job = jobs / "software-job"
    job.mkdir()
    state = dict(method=module.jobs.METHOD, job_id=job.name, status="completed")
    (job / "job.state.json").write_bytes(canonical(state))
    (job / "job.inputs.manifest.json").write_bytes(canonical(dict(software_only=True)))
    marker = tmp_path / "software.txt"
    marker.write_text("software-only provenance; not physical reference", encoding="utf-8")
    calls = []
    entered, release = Event(), Event()
    release.set()

    class Bridge:
        def __init__(self, path):
            self.sources = [pin(marker)]
            self.predictors = SimpleNamespace(arm_ids=["software-arm"], root=tmp_path / "training")

        def run(self, paths, output, model_ids):
            calls.append((paths, model_ids))
            entered.set()
            assert release.wait(5)
            output.mkdir()
            counts = dict(observation_count=1, prediction_evaluation_count=1)
            (output / "predictions.json").write_bytes(
                canonical(
                    dict(
                        records=[
                            dict(
                                observation_id="software:0",
                                model_id="software-arm",
                                status="predicted_with_warnings",
                                warnings=["features_outside_training_range"],
                                parameters=[dict(name="software_value", unit_SI="1", value_SI=-1)],
                            )
                        ]
                    )
                )
            )
            (output / "observation-index.json").write_bytes(
                canonical(
                    dict(
                        records=[dict(observation_id="software:0", projection_status="ready")],
                        jobs=[],
                    )
                )
            )
            (output / "predictions-SI.csv").write_text("software-only\n", encoding="utf-8")
            (output / "bridge.state.json").write_bytes(
                canonical(dict(status="completed", counts=counts))
            )
            manifest = dict(
                status="completed",
                counts=counts,
                source_bindings=[pin(marker)],
                output_hashes={p.name: pin(p)["sha256"] for p in output.iterdir()},
            )
            (output / "bridge.manifest.json").write_bytes(canonical(manifest))
            return dict(status="completed", counts=counts)

    monkeypatch.setattr(module, "NativeJobBridge", Bridge)
    cfg = tmp_path / "browser.json"
    cfg.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                browser_id="software-browser",
                bridge_config=str(marker),
                job_roots=[str(jobs)],
                max_jobs_per_request=4,
            )
        )
    )
    app = NativeJobBrowser(cfg)
    app.reserve(tmp_path / "session")
    yield app, job, calls, entered, release, marker
    release.set()
    for future in app.futures.values():
        future.result(timeout=5)
    app.close()


def request(app, key="software-key"):
    return NativeRunRequest(request_key=key, job_keys=[app.catalog()["jobs"][0]["job_key"]])


def finish(app, req):
    state = app.submit(req)
    app.futures[state["run_id"]].result(timeout=5)
    return app.state(state["run_id"])


def test_browse_only_no_bridge_execution_and_failure_rows_visible(browser):
    app, job, calls, *_ = browser
    (job.parent / "requests").mkdir()  # Workbench metadata, not a failed scientific job.
    bad = job.parent / "bad"
    bad.mkdir()
    (bad / "job.state.json").write_text("broken software state", encoding="utf-8")
    c = app.catalog()
    assert len(c["jobs"]) == 2 and not calls
    assert any(j["status"] == "failed_catalog" and not j["available"] for j in c["jobs"])
    assert c["model_ids"] == ["software-arm"]


def test_explicit_run_retains_warning_and_unclipped_value_with_safe_download(browser):
    app, _, calls, *_ = browser
    state = finish(app, request(app))
    view = app.view(state["run_id"])
    assert len(calls) == 1 and state["status"] == "completed"
    assert view["predictions"][0]["parameters"][0]["value_SI"] == -1
    assert view["predictions"][0]["warnings"] == ["features_outside_training_range"]
    assert app.artifact(state["run_id"], "predictions-SI.csv").exists()
    for name in ("../software.txt", "request.json", "unregistered.csv"):
        with pytest.raises(ValueError):
            app.artifact(state["run_id"], name)


def test_idempotent_submit_conflict_and_one_active_run(browser):
    app, _, calls, entered, release, _ = browser
    release.clear()
    req = request(app)
    first = app.submit(req)
    assert entered.wait(3)
    again = app.submit(req)
    assert first["run_id"] == again["run_id"] and len(calls) == 1
    with pytest.raises(ValueError, match="active"):
        app.submit(request(app, "another-key"))
    with pytest.raises(ValueError, match="active"):
        app.close()
    with pytest.raises(ValueError, match="conflict"):
        app.submit(req.model_copy(update={"model_ids": ["software-arm"]}))
    release.set()
    app.futures[first["run_id"]].result(timeout=5)
    assert app.submit(req)["run_id"] == first["run_id"] and len(calls) == 1


def test_unknown_duplicate_and_path_keys_rejected_before_submission(browser):
    app, _, calls, *_ = browser
    req = request(app)
    for jobs_, models in (
        (["../jobs"], None),
        (req.job_keys * 2, None),
        (req.job_keys, ["unknown"]),
        (req.job_keys, ["software-arm"] * 2),
    ):
        with pytest.raises(ValueError):
            app.submit(req.model_copy(update={"job_keys": jobs_, "model_ids": models}))
    assert not calls and not app.runs()


def test_prediction_abort_is_retained_and_not_retried(browser):
    app, _, calls, *_ = browser

    def fail(*args):
        calls.append("failed")
        raise ValueError("software prediction failure")

    app.bridge.run = fail
    req = request(app)
    state = finish(app, req)
    assert state["status"] == "failed" and state["error"]["type"] == "ValueError"
    assert app.view(state["run_id"])["predictions"] == []
    assert app.submit(req)["run_id"] == state["run_id"] and calls == ["failed"]


def test_source_and_output_drift_reject_cached_result(browser):
    app, _, _, _, _, marker = browser
    state = finish(app, request(app))
    artifact = app.artifact(state["run_id"], "predictions-SI.csv")
    artifact.write_text("drift", encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        app.view(state["run_id"])
    marker.write_text("drift", encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        app.catalog()


def test_reserved_output_cannot_overlap_jobs_or_code(browser):
    app, job, *_ = browser
    with pytest.raises(ValueError):
        app.reserve(job / "nested")
    with pytest.raises(ValueError):
        NativeRunRequest.model_validate(dict(request_key="key", job_keys=["a"], truth_SI=[1]))


def test_hub_native_origin_token_bounded_body_and_read_routes(browser, monkeypatch):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    import arspectwin.platform.m1_native_jobs as module

    app, _, calls, *_ = browser

    class BaseHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, data, content_type):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply(200, b"software legacy hub", "text/plain")

        def do_POST(self):
            self.reply(404, b"unknown", "text/plain")

    monkeypatch.setattr(
        module,
        "create_hub_server",
        lambda *a, **kw: ThreadingHTTPServer(("127.0.0.1", 0), BaseHandler),
    )
    server = create_native_hub(
        SimpleNamespace(),
        app,
        port=0,
        stop_callback=lambda: None,
        stop_token="stop",
        native_token="native",
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(base + "/api/native/catalog") as response:
            assert json.load(response)["capability"] == "native"
        assert not calls
        body = canonical(request(app).model_dump())
        for headers, expected in (({}, 403), ({"Origin": base, "X-ArSpec-Native": "bad"}, 403)):
            with pytest.raises(HTTPError) as failure:
                urlopen(
                    Request(
                        base + "/api/native/runs",
                        data=body,
                        headers={"Content-Type": "application/json", **headers},
                    )
                )
            assert failure.value.code == expected
        for data, expected in ((b"[]", 409), (b"x" * 16385, 409)):
            with pytest.raises(HTTPError) as failure:
                urlopen(
                    Request(
                        base + "/api/native/runs",
                        data=data,
                        headers={
                            "Content-Type": "application/json",
                            "Origin": base,
                            "X-ArSpec-Native": "native",
                        },
                    )
                )
            assert failure.value.code == expected
        with urlopen(
            Request(
                base + "/api/native/runs",
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Origin": base,
                    "X-ArSpec-Native": "native",
                },
            )
        ) as response:
            state = json.load(response)
        app.futures[state["run_id"]].result(timeout=5)
        with urlopen(base + "/api/native/runs/" + state["run_id"]) as response:
            assert json.load(response)["state"]["status"] == "completed"
        with pytest.raises(HTTPError) as failure:
            urlopen(Request(base + "/api/native/catalog", headers={"Host": "outside.invalid"}))
        assert failure.value.code == 403 and len(calls) == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
