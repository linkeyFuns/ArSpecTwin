"""Software-only lifecycle fixtures; do not validate physical recovery accuracy."""

from threading import Event
from types import SimpleNamespace

import pytest

from arspectwin.learn.m1_frozen_predictor import canonical, pin
from arspectwin.platform import m1_recovery_browser as module


@pytest.fixture
def app(tmp_path, monkeypatch):
    source = tmp_path / "sources"
    source.mkdir()
    marker = source / "software.txt"
    marker.write_text("software fixture; not physical reference data", "utf-8")
    job = source / "software-job"
    job.mkdir()
    for name in ("job.state.json", "job.inputs.manifest.json"):
        (job / name).write_bytes(canonical(dict(software_only=True)))
    calls, entered, release = [], Event(), Event()
    release.set()

    class Bridge:
        def __init__(self, path):
            self.sources = [pin(marker)]
            self.native = SimpleNamespace(predictors=SimpleNamespace(root=source))
            self.presets = {"software-profile": marker}

        def prepare(self, directory, output):
            calls.append("prepare")
            entered.set()
            assert release.wait(5)
            output.mkdir()
            (output / module.INPUTS).write_bytes(
                canonical(
                    dict(
                        identity_records=[],
                        execution_budget=dict(maximum_optimizer_attempt_count=0),
                        source_bindings=[pin(marker)],
                        source_job_directory=str(job),
                    )
                )
            )
            return dict(status="prepared")

    def run(directory):
        calls.append("run")
        entered.set()
        assert release.wait(5)
        return dict(
            status="completed_with_failures", execution_counts=dict(optimizer_attempt_count=0)
        )

    def snapshot(directory):
        return dict(observations=[], physical_records=[], curves=[], fit_wavelength_bounds_m=[1, 2])

    monkeypatch.setattr(module, "NativeRecoveryBridge", Bridge)
    monkeypatch.setattr(module, "run_recovery_bridge", run)
    monkeypatch.setattr(module, "snapshot_native_results", snapshot)
    monkeypatch.setattr(module, "inspect_recovery_bridge", lambda p: dict(status="prepared"))
    native = SimpleNamespace(
        output=None,
        check=lambda: None,
        candidates=lambda: {"software-job": job},
        catalog=lambda: dict(
            jobs=[
                dict(
                    job_key="software-job",
                    available=True,
                    job_id="software-job",
                    profile_id="software-profile",
                    status="completed",
                )
            ]
        ),
        runs=lambda: [],
    )
    config = source / "browser.json"
    config.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                browser_id="software-browser",
                recovery_bridge_config=str(marker),
                existing_recovery_directories=[],
                saved_learning_directories=[],
            )
        )
    )
    browser = module.NativeRecoveryBrowser(config)
    browser.attach_native(native)
    browser.reserve(tmp_path / "session")
    yield browser, calls, entered, release, marker
    release.set()
    for future in browser.futures.values():
        future.result(timeout=5)
    browser.close()


def finish(browser, state):
    browser.futures[state["run_id"]].result(timeout=5)
    return browser.view(state["run_id"])


def test_browse_does_not_prepare_or_run(app):
    browser, calls, *_ = app
    assert browser.catalog()["jobs"][0]["available"]
    assert browser.runs() == [] and calls == []


def test_separate_prepare_then_explicit_once_run(app):
    browser, calls, *_ = app
    state = browser.prepare(
        module.PrepareRequest(request_key="prepare-key", job_key="software-job")
    )
    view = finish(browser, state)
    assert view["state"]["status"] == "prepared" and calls == ["prepare"]
    state = browser.execute(state["run_id"], module.ExecuteRequest(request_key="run-key"))
    view = finish(browser, state)
    assert view["state"]["status"] == "completed_with_failures" and calls == ["prepare", "run"]
    assert (
        browser.execute(state["run_id"], module.ExecuteRequest(request_key="run-key"))["run_id"]
        == state["run_id"]
    )
    with pytest.raises(ValueError):
        browser.execute(state["run_id"], module.ExecuteRequest(request_key="different-key"))
    assert calls == ["prepare", "run"]


def test_idempotency_and_conflict_while_preparation_active(app):
    browser, calls, entered, release, _ = app
    release.clear()
    req = module.PrepareRequest(request_key="prepare-key", job_key="software-job")
    first = browser.prepare(req)
    assert entered.wait(3)
    assert browser.prepare(req)["run_id"] == first["run_id"]
    with pytest.raises(ValueError, match="conflict"):
        browser.prepare(req.model_copy(update=dict(job_key="unknown")))
    with pytest.raises(ValueError, match="active"):
        browser.prepare(req.model_copy(update=dict(request_key="new-key")))
    with pytest.raises(ValueError, match="active"):
        browser.close()
    assert calls == ["prepare"]


def test_external_busy_gate_rejects_new_work_but_not_duplicate(app):
    browser, calls, *_ = app
    browser.can_start = lambda: False
    with pytest.raises(ValueError, match="owned"):
        browser.prepare(module.PrepareRequest(request_key="prepare-key", job_key="software-job"))
    assert not calls and not browser.runs()


def test_preparation_failure_and_no_auto_retry(app):
    browser, calls, *_ = app

    def fail(*args):
        calls.append("failure")
        raise ValueError("software preparation failure")

    browser.bridge.prepare = fail
    req = module.PrepareRequest(request_key="prepare-key", job_key="software-job")
    state = browser.prepare(req)
    view = finish(browser, state)
    assert view["state"]["status"] == "failed_preparation"
    assert view["state"]["error"]["message"] == "software preparation failure"
    assert browser.prepare(req)["run_id"] == state["run_id"] and calls == ["failure"]


def test_source_and_output_drift_reject_saved_view(app):
    browser, _, _, _, marker = app
    state = browser.prepare(
        module.PrepareRequest(request_key="prepare-key", job_key="software-job")
    )
    finish(browser, state)
    snapshot = browser.directory(state["run_id"]) / "native-view.json"
    snapshot.write_text("software drift", "utf-8")
    with pytest.raises(ValueError, match="hash"):
        browser.view(state["run_id"])
    marker.write_text("source drift", "utf-8")
    with pytest.raises(ValueError, match="hash"):
        browser.catalog()


def test_strict_requests_and_safe_keys(app):
    browser, calls, *_ = app
    with pytest.raises(ValueError):
        module.ExecuteRequest.model_validate(dict(request_key="key", truth_SI=[1] * 6))
    with pytest.raises(ValueError):
        browser.prepare(module.PrepareRequest(request_key="key", job_key="../source"))
    with pytest.raises(ValueError):
        browser.directory("../escape")
    assert not calls


def test_allowlisted_downloads_only(app):
    browser, *_ = app
    state = browser.prepare(
        module.PrepareRequest(request_key="prepare-key", job_key="software-job")
    )
    finish(browser, state)
    assert browser.artifact(state["run_id"], "native-view.json").is_file()
    for name in ("../software.txt", "request.json", "unknown.csv"):
        with pytest.raises(ValueError):
            browser.artifact(state["run_id"], name)


def test_saved_pairing_is_explicit_once_and_preserves_physical_counts(app, monkeypatch, tmp_path):
    browser, calls, *_ = app
    state = browser.prepare(
        module.PrepareRequest(request_key="prepare-key", job_key="software-job")
    )
    finish(browser, state)
    state = browser.execute(state["run_id"], module.ExecuteRequest(request_key="run-key"))
    finish(browser, state)
    learning = tmp_path / "learning"
    learning.mkdir()
    browser.learning = {"software-learning": learning}

    def pair(recovery, source, output):
        calls.append("pair")
        output.mkdir()
        (output / "paired-parameters.json").write_bytes(canonical(dict(records=[])))
        return dict(counts=dict(new_optimizer_attempt_count=0))

    monkeypatch.setattr(module, "export_native_pairing", pair)
    req = module.PairRequest(request_key="pair-key", learning_key="software-learning")
    state = browser.pair(state["run_id"], req)
    view = finish(browser, state)
    assert view["state"]["status"] == "paired" and calls == ["prepare", "run", "pair"]
    assert view["state"]["counts"]["optimizer_attempt_count"] == 0
    assert browser.pair(state["run_id"], req)["run_id"] == state["run_id"]
    assert calls == ["prepare", "run", "pair"]


def test_pair_failure_visible_with_no_optimizer_retry(app, monkeypatch, tmp_path):
    browser, calls, *_ = app
    state = browser.prepare(
        module.PrepareRequest(request_key="prepare-key", job_key="software-job")
    )
    finish(browser, state)
    state = browser.execute(state["run_id"], module.ExecuteRequest(request_key="run-key"))
    finish(browser, state)
    browser.learning = {"software-learning": tmp_path}

    def fail(*args):
        calls.append("failed_pair")
        raise ValueError("software identity mismatch")

    monkeypatch.setattr(module, "export_native_pairing", fail)
    req = module.PairRequest(request_key="pair-key", learning_key="software-learning")
    state = browser.pair(state["run_id"], req)
    view = finish(browser, state)
    assert view["state"]["status"] == "failed_pairing"
    assert view["state"]["error"]["message"] == "software identity mismatch"
    assert browser.pair(state["run_id"], req)["run_id"] == state["run_id"]
    assert calls == ["prepare", "run", "failed_pair"]


def test_http_origin_capability_size_read_routes_and_owned_busy_gate(app):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import RLock, Thread
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen

    from arspectwin.platform.m1_recovery_runtime import RecoveryPlatformRuntime

    browser, calls, entered, release, _ = app
    runtime = object.__new__(RecoveryPlatformRuntime)
    runtime.recovery, runtime.native = browser, None
    runtime.gate, runtime.stop_event, runtime.servers = RLock(), Event(), {}
    runtime.recovery_token = "software-token"
    runtime.checked_metadata = lambda: {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body, mime):
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            self.reply(200, b"{}", "application/json")

        def do_GET(self):
            self.reply(404, b"{}", "application/json")

    server = ThreadingHTTPServer(("127.0.0.1", 0), runtime.gated_handler(Handler))
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"

    def post(path, body, headers=None):
        return urlopen(
            Request(base + path, data=body, headers=headers or {}, method="POST"), timeout=5
        )

    payload = canonical(dict(request_key="http-key", job_key="software-job"))
    headers = {
        "Content-Type": "application/json",
        "Origin": base,
        "X-ArSpec-Recovery": "software-token",
    }
    try:
        for path in (
            "/recovery/index.zh.html",
            "/recovery/index.en.html",
            "/recovery/app.js",
            "/api/recovery/catalog",
            "/api/recovery/runs",
        ):
            with urlopen(base + path, timeout=5) as response:
                assert response.status == 200
        assert calls == []
        for bad in (
            {},
            dict(headers, Origin="https://untrusted.invalid"),
            dict(headers, **{"X-ArSpec-Recovery": "wrong"}),
        ):
            with pytest.raises(HTTPError) as error:
                post("/api/recovery/prepare", payload, bad)
            assert error.value.code == 403
        with pytest.raises(HTTPError) as error:
            post("/api/recovery/prepare", b"x" * 4097, headers)
        assert error.value.code == 409
        release.clear()
        with post("/api/recovery/prepare", payload, headers) as response:
            assert response.status == 202
        assert entered.wait(3)
        with pytest.raises(HTTPError) as error:
            post("/api/native/runs", b"{}", headers)
        assert error.value.code == 409
        release.set()
        list(browser.futures.values())[0].result(timeout=5)
        runtime.stop_event.set()
        with pytest.raises(HTTPError) as error:
            post(
                "/api/recovery/prepare",
                canonical(dict(request_key="new-http-key", job_key="software-job")),
                headers,
            )
        assert error.value.code == 409 and calls == ["prepare"]
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        thread.join(5)
