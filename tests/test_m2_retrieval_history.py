"""Read-only restart, provenance and real loopback history behavior."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from arspectwin.learn.m1_frozen_predictor import pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m2_history_runtime import history_handler
from arspectwin.platform.m2_platform import m2_handler
from arspectwin.platform.m2_retrieval_history import SavedRetrievalHistory
from tests.test_m2_retrieval_jobs import inputs as inputs
from tests.test_m2_retrieval_jobs import result_fixture


@pytest.fixture
def history(tmp_path, inputs):
    result = tmp_path / "reports/old"
    result.parent.mkdir()
    result_fixture(inputs[0], result, inputs[1], inputs[2])
    config = tmp_path / "registry.json"
    atomic_json(
        config,
        dict(
            schema_version="1.0.0",
            entries=[
                dict(
                    result_id="old",
                    label="Old <script>example</script>",
                    directory="reports/old",
                    content_sha256=read_json(result / "retrieval.manifest.json")["content_sha256"],
                )
            ],
        ),
    )
    return SavedRetrievalHistory(config, workspace=tmp_path), config, result


def test_reopen_without_writes_or_fitting(history, tmp_path, monkeypatch):
    app, config, result = history
    before = {p: pin(p)["sha256"] for p in tmp_path.rglob("*") if p.is_file()}

    def forbidden(*args, **kwargs):
        raise AssertionError("history must not fit")

    monkeypatch.setattr(
        "workflows.retrieve_m2_simulation_demo.rank_multiexposure_counts", forbidden
    )
    reopened = SavedRetrievalHistory(config, workspace=tmp_path)
    assert reopened.view("old") == app.view("old")
    assert reopened.catalog()["scientific_execution_requested"] is False
    assert "&lt;script&gt;" in reopened.render("zh", "old")
    assert "<script>example" not in reopened.render("en", "old")
    assert reopened.artifact("old", "retrieval.npz") == result / "retrieval.npz"
    assert before == {p: pin(p)["sha256"] for p in before}
    with pytest.raises(ValueError):
        reopened.view("../old")
    with pytest.raises(ValueError):
        reopened.artifact("old", "../request.json")


@pytest.mark.parametrize("change", ["output", "extra", "state", "parent"])
def test_drift_and_added_output_rejected(history, inputs, change):
    app, _, result = history
    path = {
        "output": result / "retrieval.npz",
        "extra": result / "extra.txt",
        "state": result / "retrieval.state.json",
        "parent": inputs[2],
    }[change]
    path.write_bytes(b"changed")
    with pytest.raises(ValueError):
        app.view("old")


@pytest.mark.parametrize("change", ["sha", "duplicate", "outside", "incomplete"])
def test_bad_registration_rejected(history, tmp_path, change):
    _, config, result = history
    value = read_json(config)
    if change == "sha":
        value["entries"][0]["content_sha256"] = "sha256:" + "0" * 64
    elif change == "duplicate":
        value["entries"] *= 2
    elif change == "outside":
        value["entries"][0]["directory"] = "../outside"
    else:
        atomic_json(result / "retrieval.state.json", dict(status="running"))
    atomic_json(config, value)
    with pytest.raises(ValueError):
        SavedRetrievalHistory(config, workspace=tmp_path)


def test_real_http_bilingual_download_auth_and_no_post(history):
    app, _, result = history
    runtime = SimpleNamespace(sources=app.sources, servers={})

    class Base(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_error(404)

        def do_POST(self):
            self.send_error(404)

    parent = m2_handler(Base, SimpleNamespace(busy=False), runtime)
    server = ThreadingHTTPServer(("127.0.0.1", 0), history_handler(parent, app, runtime))
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        for lang in ("zh", "en"):
            for path in (
                f"/history/index.{lang}.html",
                f"/history/old/index.{lang}.html",
                f"/retrieval/index.{lang}.html",
            ):
                with urlopen(url + path, timeout=15) as response:
                    assert response.status == 200
                    assert b"/history/" in response.read()
        with urlopen(url + "/history/download/old/retrieval.npz", timeout=15) as response:
            assert response.read() == (result / "retrieval.npz").read_bytes()
        for path, expected, hs, body in (
            ("/history/unknown/index.zh.html", 409, {}, None),
            ("/history/download/old/..%2Frequest.json", 409, {}, None),
            ("/history/index.zh.html", 403, {"Origin": "https://invalid.example"}, None),
            ("/history/index.zh.html", 405, {}, b""),
        ):
            with pytest.raises(HTTPError) as error:
                urlopen(Request(url + path, data=body, headers=hs), timeout=15)
            assert error.value.code == expected
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
