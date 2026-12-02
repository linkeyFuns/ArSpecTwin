"""Exercise both capability domains together, without scientific subprocesses."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, RLock, Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from test_configured_web import fixture_runner
from test_m2_simulation_jobs import reference, result_fixture

from arspectwin.platform.m1_runtime import PlatformRuntime
from arspectwin.platform.m2_configured_integration import integrated_handler
from arspectwin.platform.m2_configured_jobs import ConfiguredNodeJobs
from arspectwin.platform.m2_platform import m2_handler
from arspectwin.platform.m2_simulation_jobs import M2SimulationJobs


@pytest.fixture
def integrated(tmp_path):
    base, _ = reference(tmp_path)
    old = M2SimulationJobs(tmp_path / "integer-jobs", reference=base, runner=result_fixture)
    new = ConfiguredNodeJobs(
        tmp_path / "configured-jobs",
        nodes=SimpleNamespace(sources=[], artifacts={}),
        runner=fixture_runner,
    )
    runtime = SimpleNamespace(
        gate=RLock(),
        stop_event=Event(),
        sources=[],
        servers={},
        busy=lambda: old.busy or new.busy,
    )

    class Base(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            self.send_response(405)
            self.end_headers()

    class SavedPageHandler(m2_handler(Base, old, runtime)):
        def m2_reply(self, status, body, mime, download=None):
            if self.path == "/saved-probe" and status == 200:
                body = body.replace(b"</main>", b'<section id="saved-extra"></section></main>')
            super().m2_reply(status, body, mime, download)

        def do_GET(self):
            if self.path == "/saved-probe":
                self.m2_reply(200, b"<main>saved</main>", "text/html")
            else:
                super().do_GET()

    handler = integrated_handler(SavedPageHandler, new, runtime)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield old, new, runtime, f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
        old.close()
        new.close()


def catalog(url, namespace):
    with urlopen(url + f"/api/{namespace}/catalog", timeout=10) as response:
        return json.load(response)


def post(url, namespace, config, token):
    return urlopen(
        Request(
            url + f"/api/{namespace}/jobs",
            data=json.dumps(config).encode(),
            headers={"Origin": url, "Content-Type": "application/json", "X-ArSpec-M2": token},
        ),
        timeout=10,
    )


@pytest.mark.parametrize("namespace", ["m2", "configured"])
def test_each_catalog_token_authorizes_its_own_queue(integrated, namespace):
    old, new, _, url = integrated
    values = catalog(url, namespace)
    with post(url, namespace, values["defaults"], values["capability"]) as response:
        assert response.status == 202
        job = json.load(response)
    app = old if namespace == "m2" else new
    app.future.result(timeout=10)
    assert app.view(job["job_id"])["status"] == "completed"


@pytest.mark.parametrize("namespace,other", [("m2", "configured"), ("configured", "m2")])
def test_capabilities_cannot_cross_namespaces(integrated, namespace, other):
    old, new, _, url = integrated
    values = catalog(url, namespace)
    other_values = catalog(url, other)
    with pytest.raises(HTTPError) as error:
        post(url, namespace, values["defaults"], other_values["capability"])
    assert error.value.code == 403 and not old.jobs and not new.jobs


@pytest.mark.parametrize("active", ["m2", "configured"])
def test_running_work_blocks_other_queue_and_session_stop(integrated, active):
    old, new, runtime, url = integrated
    entered, release = Event(), Event()
    app = old if active == "m2" else new
    runner = app.runner

    def held(config, output):
        entered.set()
        assert release.wait(20)
        runner(config, output)

    app.runner = held
    values = catalog(url, active)
    other = "configured" if active == "m2" else "m2"
    other_values = catalog(url, other)
    try:
        with post(url, active, values["defaults"], values["capability"]):
            pass
        assert entered.wait(10) and runtime.busy()
        with pytest.raises(HTTPError) as error:
            post(url, other, other_values["defaults"], other_values["capability"])
        assert error.value.code == 409
        # Wait for the request handler to release its lock after writing the response.
        with runtime.gate, pytest.raises(ValueError, match="work is active"):
            PlatformRuntime.request_stop(runtime)
        assert not runtime.stop_event.is_set()
    finally:
        release.set()
    app.future.result(timeout=10)


@pytest.mark.parametrize("namespace", ["m2", "configured"])
def test_stopping_rejects_both_queues(integrated, namespace):
    old, new, runtime, url = integrated
    values = catalog(url, namespace)
    runtime.stop_event.set()
    with pytest.raises(HTTPError) as error:
        post(url, namespace, values["defaults"], values["capability"])
    assert error.value.code == 409 and not old.jobs and not new.jobs


def test_existing_reply_decorators_and_new_home_links_are_preserved(integrated):
    _, _, _, url = integrated
    with urlopen(url + "/saved-probe", timeout=10) as response:
        assert b'id="saved-extra"' in response.read()
    with urlopen(url + "/", timeout=10) as response:
        body = response.read()
        assert b"/configured/index.zh.html" in body and b"/m2/index.zh.html" in body
