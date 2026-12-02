"""Real HTTP retrieval routes with original local-origin gates and fixture jobs."""

import json
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, RLock, Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from arspectwin.platform.m2_platform import m2_handler
from arspectwin.platform.m2_retrieval_runtime import retrieval_handler
from tests.test_m2_retrieval_jobs import inputs as inputs
from tests.test_m2_retrieval_jobs import make_app


@pytest.fixture
def service(tmp_path, inputs):
    app = make_app(tmp_path, inputs)
    runtime = SimpleNamespace(
        sources=app.sources,
        gate=RLock(),
        stop_event=Event(),
        servers={},
        busy=lambda: app.busy,
    )
    simulation = SimpleNamespace(busy=False)

    class Base(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_error(404)

        def do_POST(self):
            self.send_response(204)
            self.end_headers()

    handler = retrieval_handler(m2_handler(Base, simulation, runtime), app, runtime)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield app, runtime, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join(5)
    app.close()


def call(url, path, body=None, headers=None):
    return urlopen(Request(url + path, data=body, headers=headers or {}), timeout=15)


def token(url):
    with call(url, "/api/retrieval/catalog") as response:
        return json.load(response)["capability"]


def headers(url):
    return {"Origin": url, "Content-Type": "application/json", "X-ArSpec-Retrieval": token(url)}


def rejected_headers(url, path, hs):
    """Exercise pre-body rejection without a Windows unread-body connection reset."""
    connection = HTTPConnection(url.removeprefix("http://"), timeout=15)
    try:
        connection.request("POST", path, headers=dict(hs, **{"Content-Length": "2"}))
        response = connection.getresponse()
        response.read()
        return response.status
    finally:
        connection.close()


def test_pages_navigation_no_compute_then_submit_and_download(service):
    app, _, url = service
    for lang in ("zh", "en"):
        with call(url, f"/retrieval/index.{lang}.html") as response:
            page = response.read()
            assert f'lang="{lang}"'.encode() in page and b"retrieval-form" in page
        with call(url, f"/m2/index.{lang}.html") as response:
            assert b"/retrieval/index." in response.read()
    with call(url, "/") as response:
        assert b"/inversion/index.zh.html" in response.read()
    with call(url, "/app.js") as response:
        assert b"Ten entries" in response.read()
    for path in ("/retrieval/app.js", "/retrieval/app.css"):
        with call(url, path) as response:
            assert response.status == 200
    assert not app.jobs
    with call(url, "/api/retrieval/jobs", b'{"source_id":"saved-1"}', headers(url)) as response:
        assert response.status == 202
        job = json.load(response)
    app.future.result(timeout=5)
    path = "/api/retrieval/jobs/" + job["job_id"]
    with call(url, path) as response:
        assert json.load(response)["status"] == "completed"
    with call(url, path + "/artifacts/retrieval.npz") as response:
        assert response.read() == b"software fixture"
        assert "attachment" in response.headers["Content-Disposition"]
    with pytest.raises(HTTPError) as error:
        call(url, path + "/artifacts/..%2Frequest.json")
    assert error.value.code == 409


@pytest.mark.parametrize("kind", ["no_origin", "wrong_token", "foreign_origin", "foreign_host"])
def test_untrusted_writes_rejected_without_jobs(service, kind):
    app, _, url = service
    hs = headers(url)
    if kind == "no_origin":
        hs.pop("Origin")
    elif kind == "wrong_token":
        hs["X-ArSpec-Retrieval"] = "wrong"
    elif kind == "foreign_origin":
        hs["Origin"] = "https://example.invalid"
    else:
        hs["Host"] = "example.invalid"
    assert rejected_headers(url, "/api/retrieval/jobs", hs) == 403 and not app.jobs


@pytest.mark.parametrize(
    "body", [b"[]", b"{", b'{"source_id":"saved-1","truth":3}', b'{"source_id":"../outside"}']
)
def test_invalid_requests_rejected_without_jobs(service, body):
    app, _, url = service
    with pytest.raises(HTTPError) as error:
        call(url, "/api/retrieval/jobs", body, headers(url))
    assert error.value.code == 409 and not app.jobs


@pytest.mark.parametrize("condition", ["busy", "stopping", "drift"])
def test_platform_guards_and_drift_rejected(service, condition, inputs):
    app, runtime, url = service
    hs = headers(url)
    if condition == "busy":
        runtime.busy = lambda: True
    elif condition == "stopping":
        runtime.stop_event.set()
    else:
        (inputs[0] / "request.snapshot.json").write_bytes(b"changed")
    assert rejected_headers(url, "/api/retrieval/jobs", hs) == 409 and not app.jobs


def test_other_platform_posts_blocked_while_retrieving_and_readonly_page(service):
    app, _, url = service
    assert rejected_headers(url, "/retrieval/index.zh.html", {}) == 405
    entered, release = Event(), Event()

    def run(*args):
        entered.set()
        assert release.wait(10)
        raise RuntimeError("controlled end")

    app.runner = run
    try:
        app.submit(dict(source_id="saved-1"))
        assert entered.wait(5)
        assert rejected_headers(url, "/api/m2/jobs", {}) == 409
        assert rejected_headers(url, "/api/session/stop", {}) == 409
    finally:
        release.set()
        app.future.result(timeout=5)
