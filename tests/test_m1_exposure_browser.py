"""Browser contracts; tiny counts are software fixtures, not plasma data."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from test_m1_planned_exposure_jobs import fixture as job_fixture

from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.platform import m1_exposure_browser as browser
from arspectwin.simulate import m1_exposure_job_bundle as bundle
from arspectwin.simulate import m1_planned_exposure_job as jobs


@pytest.fixture
def ready(tmp_path, monkeypatch):
    _, recipe, marker, _, _ = job_fixture(tmp_path, monkeypatch)
    recipe.write_bytes(canonical(read_json(recipe) | dict(noisy_replicates=0)))
    monkeypatch.setattr(jobs, "render_planned_exposure_job", lambda *args: None)
    root = bundle.prepare_exposure_job_bundle(recipe, tmp_path / "bundle")
    config = tmp_path / "browser.json"
    config.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                browser_id="software-browser",
                bundle_directory=str(root),
                bundle_manifest_sha256=pin(root / bundle.MANIFEST)["sha256"],
            )
        )
    )
    app = browser.ExposureBrowser(config)
    app.reserve(tmp_path / "session")
    yield app, root, marker
    app.close()


def test_browsing_and_startup_do_not_execute(ready, monkeypatch):
    app, root, _ = ready
    monkeypatch.setattr(
        jobs, "run_planned_exposure_job", lambda *args: pytest.fail("GET ran science")
    )
    before = pin(root / "jobs/row-000/job.state.json")
    assert [r["status"] for r in app.catalog()["rows"]] == ["queued", "plan_blocked"]
    assert app.view("row-000")["traces"] == []
    assert app.view("row-001")["plan"]["status"] == "infeasible_interval"
    assert app.runs() == []
    assert pin(root / "jobs/row-000/job.state.json") == before
    assert not list(root.rglob("runner.claim.json"))


def test_explicit_once_live_status_saved_trace_download_and_idempotence(ready, monkeypatch):
    app, root, _ = ready
    original = jobs.run_planned_exposure_job
    calls = []

    def execute(path):
        calls.append(path)
        return original(path)

    monkeypatch.setattr(jobs, "run_planned_exposure_job", execute)
    request = browser.ExposureRunRequest(request_key="software-run-1", job_key="row-000")
    first = app.submit(request)
    for future in list(app.futures.values()):
        future.result(timeout=10)
    assert app.submit(request)["run_id"] == first["run_id"]
    assert len(calls) == 1
    assert app.runs()[0]["status"] == "completed"
    assert read_json(root / bundle.MANIFEST)["rows"][0]["status"] == "queued"
    assert app.catalog()["rows"][0]["status"] == "completed"
    view = app.view("row-000")
    assert view["summary"]["exposure_s"] == 0.4
    assert len(view["traces"]) == 1 and len(view["wavelength_m"]) == 16
    assert view["traces"][0]["noise_mode"] == "off"
    assert "observations/observations.npz" in view["downloads"]
    assert app.artifact("row-000", "observations/observations.npz").is_file()
    with pytest.raises(ValueError):
        app.submit(browser.ExposureRunRequest(request_key="another-run", job_key="row-000"))
    with pytest.raises(ValueError):
        app.submit(browser.ExposureRunRequest(request_key="software-run-1", job_key="row-001"))


@pytest.mark.parametrize("key", ["row-001", "row-777", "../row-000"])
def test_unknown_blocked_or_traversal_never_execute(ready, monkeypatch, key):
    app, _, _ = ready
    monkeypatch.setattr(jobs, "run_planned_exposure_job", lambda *args: pytest.fail("bad run"))
    with pytest.raises(ValueError):
        app.submit(browser.ExposureRunRequest(request_key="invalid-run", job_key=key))
    assert app.runs() == []


def test_source_drift_fail_closed_without_task_mutation(ready, monkeypatch):
    app, root, marker = ready
    before = pin(root / "jobs/row-000/job.state.json")
    marker.write_text("fixture source drift", encoding="utf-8")
    monkeypatch.setattr(jobs, "run_planned_exposure_job", lambda *args: pytest.fail("stale run"))
    with pytest.raises(ValueError, match="hash mismatch"):
        app.catalog()
    with pytest.raises(ValueError):
        app.submit(browser.ExposureRunRequest(request_key="stale-run", job_key="row-000"))
    assert pin(root / "jobs/row-000/job.state.json") == before


def test_failed_execution_is_durable_not_retried(ready, monkeypatch):
    app, _, _ = ready
    calls = []

    def fail(path):
        calls.append(path)
        raise RuntimeError("software injected runner failure")

    monkeypatch.setattr(jobs, "run_planned_exposure_job", fail)
    request = browser.ExposureRunRequest(request_key="failure-key", job_key="row-000")
    state = app.submit(request)
    for future in list(app.futures.values()):
        future.result(timeout=10)
    assert app.submit(request)["run_id"] == state["run_id"]
    assert app.runs()[0]["status"] == "failed"
    assert app.catalog()["rows"][0]["can_run"] is False
    assert len(calls) == 1


def test_concurrent_same_key_runs_once(ready, monkeypatch):
    app, _, _ = ready
    calls = []
    monkeypatch.setattr(jobs, "run_planned_exposure_job", lambda path: calls.append(path) or {})
    request = browser.ExposureRunRequest(request_key="concurrent-key", job_key="row-000")
    with ThreadPoolExecutor(max_workers=4) as pool:
        states = list(pool.map(lambda _: app.submit(request), range(4)))
    for future in list(app.futures.values()):
        future.result(timeout=10)
    assert len({s["run_id"] for s in states}) == 1 and len(calls) == 1


@pytest.mark.parametrize(
    "name", ["../request.yaml", "observations/../draws.csv", "request.yaml", "C:/secret"]
)
def test_download_only_terminal_allowlisted_artifacts(ready, name):
    app, _, _ = ready
    with pytest.raises(ValueError):
        app.artifact("row-000", name)


def test_bundle_hash_and_outside_directory_rejected(tmp_path, monkeypatch):
    _, recipe, _, _, _ = job_fixture(tmp_path, monkeypatch)
    root = bundle.prepare_exposure_job_bundle(recipe, tmp_path / "bundle")
    path = root / bundle.MANIFEST
    raw = read_json(path)
    raw["rows"][0]["job_directory"] = str(tmp_path / "outside")
    path.write_bytes(canonical(raw))
    cfg = tmp_path / "browser.json"
    cfg.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                browser_id="bad",
                bundle_directory=str(root),
                bundle_manifest_sha256=pin(path)["sha256"],
            )
        )
    )
    with pytest.raises(ValueError, match="identity"):
        browser.ExposureBrowser(cfg)
    cfg.write_bytes(canonical(read_json(cfg) | dict(bundle_manifest_sha256="sha256:" + "0" * 64)))
    with pytest.raises(ValueError, match="hash"):
        browser.ExposureBrowser(cfg)


@contextmanager
def running(app):
    server = browser.create_server(app, port=0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def test_http_origin_capability_body_routes_and_read_only_get(ready, monkeypatch):
    app, root, _ = ready
    monkeypatch.setattr(jobs, "run_planned_exposure_job", lambda path: {})
    before = pin(root / "jobs/row-000/job.state.json")
    with running(app) as (server, url):
        with urlopen(url + "/api/catalog", timeout=5) as response:
            catalog = json.load(response)
            assert response.headers["Cache-Control"] == "no-store"
        assert pin(root / "jobs/row-000/job.state.json") == before
        payload = canonical(dict(request_key="http-test", job_key="row-000"))
        good = {
            "Origin": url,
            "Content-Type": "application/json",
            "X-ArSpec-Exposure": catalog["capability"],
        }

        def rejected_headers(headers, expected_status):
            # Admission rejects before reading a body. Sending an unread body as well
            # can reset the connection on Windows, obscuring the HTTP rejection.
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                connection.putrequest("POST", "/api/runs")
                for key, value in (headers | {"Content-Length": str(len(payload))}).items():
                    connection.putheader(key, value)
                connection.endheaders()
                response = connection.getresponse()
                assert response.status == expected_status
                assert "error" in json.loads(response.read())
            finally:
                connection.close()

        real_submit = app.submit
        monkeypatch.setattr(
            app, "submit", lambda *a: pytest.fail("rejected headers reached submit")
        )
        for headers in (
            {},
            good | {"Origin": "http://evil.invalid"},
            good | {"X-ArSpec-Exposure": "bad"},
        ):
            rejected_headers(headers, 403)
        for headers in (
            good | {"Content-Type": "text/plain"},
            good | {"Transfer-Encoding": "chunked"},
        ):
            rejected_headers(headers, 409)
        monkeypatch.setattr(app, "submit", real_submit)
        with pytest.raises(HTTPError) as error:
            urlopen(Request(url + "/", headers={"Host": "evil.invalid"}), timeout=5)
        assert error.value.code == 403
        with pytest.raises(HTTPError) as error:
            urlopen(url + "/download/row-000/../request.yaml", timeout=5)
        assert error.value.code == 409
        with urlopen(Request(url + "/api/runs", data=payload, headers=good), timeout=5) as response:
            assert response.status == 202
        assert server.server_address[0] == "127.0.0.1"


def test_output_overlap_and_existing_session_rejected(ready):
    app, root, _ = ready
    with pytest.raises(ValueError):
        app.reserve(root / "browser")
    with pytest.raises(ValueError):
        app.reserve(app.output)
