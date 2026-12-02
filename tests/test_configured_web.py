"""Configured queue and real loopback contracts; synthetic runner is marked explicitly."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, RLock, Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m2_configured_jobs import ARTIFACTS, MANIFEST, ConfiguredNodeJobs
from arspectwin.platform.m2_configured_runtime import configured_handler


def fixture_runner(config, output):
    output.mkdir()
    for name in ARTIFACTS:
        if name != MANIFEST:
            (output / name).write_text("software fixture", encoding="utf-8")
    (output / "request.snapshot.json").write_text(json.dumps(dict(config=read_json(config))))
    value = dict(
        status="completed",
        error=None,
        source_bindings=[pin(config)],
        coordinates=read_json(config),
        diagnostics=dict(processes=139),
        output_hashes={p.name: pin(p)["sha256"] for p in output.iterdir()},
    )
    value["content_sha256"] = digest(value)
    (output / MANIFEST).write_text(json.dumps(value), encoding="utf-8")


@pytest.fixture
def app(tmp_path):
    nodes = SimpleNamespace(sources=[], artifacts={})
    app = ConfiguredNodeJobs(tmp_path / "jobs", nodes=nodes, runner=fixture_runner)
    yield app
    app.close()


@pytest.mark.parametrize(
    "change",
    [
        dict(temperature_eV=2.6),
        dict(electron_density_m3=1e14),
        dict(beta_1s4=-0.1),
        dict(beta_1s2=1.1),
        dict(onset_policy="other"),
        dict(beta_1s4=True),
        dict(electron_density_m3=float("nan")),
        dict(extra="unexpected"),
    ],
)
def test_invalid_inputs_create_no_job(app, change):
    with pytest.raises(ValueError):
        app.submit(dict(app.catalog()["defaults"], **change))
    assert not app.jobs and not app.busy


def test_result_identity_download_and_closed_queue(app):
    job = app.submit(app.catalog()["defaults"])
    app.future.result(timeout=10)
    state = app.view(job["job_id"])
    assert state["status"] == "completed" and state["diagnostics"]["processes"] == 139
    assert len(state["artifacts"]) == 11
    with pytest.raises(ValueError):
        app.artifact(job["job_id"], "../config.json")
    app.artifact(job["job_id"], "spectra.npz").write_text("tampered")
    with pytest.raises(ValueError, match="inventory changed"):
        app.view(job["job_id"])
    app.close()
    with pytest.raises(ValueError, match="closed"):
        app.submit(app.catalog()["defaults"])


def test_failure_retained_busy_blocks_duplicate_without_retry(app):
    entered, release = Event(), Event()
    calls = []

    def fail(*args):
        calls.append(args)
        entered.set()
        assert release.wait(10)
        raise RuntimeError("controlled failure")

    app.runner = fail
    try:
        job = app.submit(app.catalog()["defaults"])
        assert entered.wait(10)
        with pytest.raises(ValueError, match="busy"):
            app.submit(app.catalog()["defaults"])
    finally:
        release.set()
    app.future.result(timeout=10)
    state = app.view(job["job_id"])
    assert state["status"] == "failed" and len(calls) == 1 and state["artifacts"] == []


@pytest.fixture
def service(app):
    runtime = SimpleNamespace(
        gate=RLock(), stop_event=Event(), sources=[], servers={}, busy=lambda: app.busy
    )

    class Base(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            self.send_response(204)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), configured_handler(Base, app, runtime))
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield app, runtime, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join(5)


def request(url, path, config=None, headers=None):
    body = None if config is None else json.dumps(config).encode()
    return urlopen(Request(url + path, data=body, headers=headers or {}), timeout=10)


def test_http_form_submit_poll_download_and_old_route_delegation(service):
    app, runtime, url = service
    for path in ("index.zh.html", "index.en.html", "app.js", "app.css"):
        with request(url, "/configured/" + path) as response:
            assert response.status == 200 and response.read()
    assert not app.jobs
    with pytest.raises(HTTPError) as error:
        request(url, "/api/m2/catalog")
    assert error.value.code == 404  # Existing namespace belongs to the parent handler.
    with request(url, "/api/configured/catalog") as response:
        catalog = json.load(response)
    headers = {
        "Origin": url,
        "Content-Type": "application/json",
        "X-ArSpec-M2": catalog["capability"],
    }
    with request(url, "/api/configured/jobs", catalog["defaults"], headers) as response:
        assert response.status == 202
        job = json.load(response)
    app.future.result(timeout=10)
    path = "/api/configured/jobs/" + job["job_id"]
    with request(url, path) as response:
        assert json.load(response)["status"] == "completed"
    with request(url, path + "/artifacts/spectra.npz") as response:
        assert response.read() == b"software fixture"
    with pytest.raises(HTTPError):
        request(url, path + "/artifacts/..%2Fconfig.json")


@pytest.mark.parametrize("case", ["origin", "capability", "busy", "stopping", "invalid", "drift"])
def test_http_rejections_do_not_submit(service, tmp_path, case):
    app, runtime, url = service
    with request(url, "/api/configured/catalog") as response:
        catalog = json.load(response)
    headers = {
        "Origin": url,
        "Content-Type": "application/json",
        "X-ArSpec-M2": catalog["capability"],
    }
    config = catalog["defaults"]
    if case == "origin":
        headers["Origin"] = "https://example.invalid"
    elif case == "capability":
        headers.pop("X-ArSpec-M2")
    elif case == "busy":
        runtime.busy = lambda: True
    elif case == "stopping":
        runtime.stop_event.set()
    elif case == "invalid":
        config["temperature_eV"] = 2.6
    elif case == "drift":
        source = tmp_path / "source.txt"
        source.write_text("old")
        runtime.sources = [pin(source)]
        source.write_text("new")
    with pytest.raises(HTTPError) as error:
        request(url, "/api/configured/jobs", config, headers)
    assert error.value.code == (403 if case in {"origin", "capability"} else 409)
    assert not app.jobs
