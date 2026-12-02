"""Real loopback HTTP routing and local mutation gates; no physical subprocess."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, RLock, Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from test_m2_simulation_jobs import reference, result_fixture

from arspectwin.learn.m1_frozen_predictor import pin
from arspectwin.platform.m2_platform import m2_handler
from arspectwin.platform.m2_simulation_jobs import M2SimulationJobs


@pytest.fixture
def service(tmp_path):
    base, config = reference(tmp_path)
    app = M2SimulationJobs(tmp_path / "jobs", reference=base, runner=result_fixture)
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

    server = ThreadingHTTPServer(("127.0.0.1", 0), m2_handler(Base, app, runtime))
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    yield app, runtime, url, config
    server.shutdown()
    server.server_close()
    thread.join(5)
    app.close()


def request(url, path, values=None, headers=None):
    body = None if values is None else json.dumps(values).encode()
    return urlopen(Request(url + path, data=body, headers=headers or {}), timeout=5)


def test_pages_catalog_and_valid_submit_download(service):
    app, runtime, url, config = service
    with request(url, "/") as response:
        assert b"/m2/index.zh.html" in response.read()
    for path in ("/m2/index.zh.html", "/m2/index.en.html", "/m2/app.js", "/m2/app.css"):
        with request(url, path) as response:
            assert response.status == 200
    assert not app.jobs
    with request(url, "/api/m2/catalog") as response:
        catalog = json.load(response)
    with request(
        url,
        "/api/m2/jobs",
        config,
        {"Origin": url, "Content-Type": "application/json", "X-ArSpec-M2": catalog["capability"]},
    ) as response:
        assert response.status == 202
        job = json.load(response)
    app.future.result(timeout=5)
    path = "/api/m2/jobs/" + job["job_id"]
    with request(url, path) as response:
        assert json.load(response)["status"] == "completed"
    with request(url, path + "/artifacts/spectra.npz") as response:
        assert response.read() == b"software fixture"
        assert response.headers["Content-Disposition"] == 'attachment; filename="spectra.npz"'
    with pytest.raises(HTTPError):
        request(url, path + "/artifacts/..%2Fconfig.json")


@pytest.mark.parametrize(
    "headers",
    [{}, {"Origin": "https://example.invalid"}, {"Origin": "same", "X-ArSpec-M2": "wrong"}],
)
def test_untrusted_mutations_cannot_start_jobs(service, headers):
    app, runtime, url, config = service
    headers = {k: url if v == "same" else v for k, v in headers.items()}
    with pytest.raises(HTTPError) as error:
        request(url, "/api/m2/jobs", config, dict(headers, **{"Content-Type": "application/json"}))
    assert error.value.code == 403 and not app.jobs


def test_source_drift_and_platform_busy_reject_submission(service, tmp_path):
    app, runtime, url, config = service
    with request(url, "/api/m2/catalog") as response:
        token = json.load(response)["capability"]
    runtime.busy = lambda: True
    headers = {"Origin": url, "Content-Type": "application/json", "X-ArSpec-M2": token}
    with pytest.raises(HTTPError) as error:
        request(url, "/api/m2/jobs", config, headers)
    assert error.value.code == 409 and not app.jobs
    source = tmp_path / "source.txt"
    source.write_text("old")
    runtime.sources = [pin(source)]
    source.write_text("changed")
    with pytest.raises(HTTPError) as error:
        request(url, "/api/m2/catalog")
    assert error.value.code == 409


def test_other_platform_posts_are_blocked_during_m2_work(service):
    app, runtime, url, config = service
    entered, release = Event(), Event()

    def running(*args):
        entered.set()
        assert release.wait(5)
        raise RuntimeError("fixture ends")

    app.runner = running
    try:
        app.submit(config)
        assert entered.wait(5)
        with pytest.raises(HTTPError) as error:
            # Busy is rejected before reading a body; avoid an unread-body Windows reset.
            urlopen(Request(url + "/api/legacy/submit", data=b""), timeout=5)
        assert error.value.code == 409
    finally:
        release.set()
        app.future.result(timeout=5)


def test_standalone_home_has_form_without_dead_legacy_links(service):
    app, runtime, url, config = service
    runtime.m2_only = True
    with request(url, "/") as response:
        page = response.read()
    assert b'id="form"' in page and b"/archive/index." not in page
    assert not app.jobs


def test_stopping_session_rejects_new_jobs(service):
    app, runtime, url, config = service
    with request(url, "/api/m2/catalog") as response:
        token = json.load(response)["capability"]
    runtime.stop_event.set()
    with pytest.raises(HTTPError) as error:
        request(
            url,
            "/api/m2/jobs",
            config,
            {"Origin": url, "Content-Type": "application/json", "X-ArSpec-M2": token},
        )
    assert error.value.code == 409 and not app.jobs
