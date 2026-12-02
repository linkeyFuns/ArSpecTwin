"""Saved direct-node admission, bilingual rendering and actual HTTP gates."""

from dataclasses import replace
from pathlib import Path

import pytest

from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json

ROOT = Path(__file__).resolve().parents[1]


pytestmark = pytest.mark.local_reports


@pytest.fixture
def saved(tmp_path, monkeypatch):
    from arspectwin.platform import m2_saved_nodes as module

    source = tmp_path / "source.txt"
    source.write_text("synthetic provenance")
    specs = {}
    for key, spec in module.REPORTS.items():
        directory = tmp_path / key
        directory.mkdir()
        original = ROOT / spec.directory
        names = (
            "lines.csv",
            "request.snapshot.json",
            *spec.figures,
            "spectra.npz" if key == "center" else "nodes.npz",
        )
        for name in names:
            (directory / name).write_bytes((original / name).read_bytes())
        value = read_json(original / spec.manifest)
        value["source_bindings"] = [pin(source)]
        value["output_hashes"] = {p.name: pin(p)["sha256"] for p in directory.iterdir()}
        value["content_sha256"] = digest({k: v for k, v in value.items() if k != "content_sha256"})
        atomic_json(directory / spec.manifest, value)
        specs[key] = replace(spec, directory=key, content_sha256=value["content_sha256"])
    monkeypatch.setattr(module, "REPORTS", specs)
    return module.SavedTemperatureNodes(tmp_path), source


def test_all_saved_cases_match_summary_and_preserve_copy_isolation(saved):
    app, _ = saved
    assert len(app.views) == 6 and len(app.artifacts) == 10
    for te, policy in app.views:
        view = app.view(te, policy)
        assert len(view["counts"]) == len(view["wavelength_nm"]) == 8192
        assert len(view["lines"]) == 29
        assert max(view["counts"]) == view["summary"]["peak_expected_counts"]
        view["counts"][0] = -1
        assert app.view(te, policy)["counts"][0] >= 0
    assert app.metadata()["scientific_execution_requested"] is False
    with pytest.raises(KeyError):
        app.view("2.6", "zero_onset")
    with pytest.raises(ValueError):
        app.artifact("../rates.json")


@pytest.mark.parametrize("kind", ["source", "output", "manifest"])
def test_drift_is_rejected(saved, kind):
    app, source = saved
    target = {
        "source": source,
        "output": app.artifacts["center--spectra.npz"],
        "manifest": app.artifacts["center--manifest.json"],
    }[kind]
    target.write_bytes(b"changed")
    with pytest.raises(ValueError):
        app.view("2.5", "zero_onset")


@pytest.mark.parametrize("status", ["failed", "completed"])
def test_startup_rejects_failed_or_reidentified_manifest(saved, status):
    from arspectwin.platform.m2_saved_nodes import SavedTemperatureNodes

    app, _ = saved
    path = app.artifacts["center--manifest.json"]
    payload = read_json(path)
    payload["status"] = status
    payload["temperature_eV"] = 9.0
    payload["content_sha256"] = digest({k: v for k, v in payload.items() if k != "content_sha256"})
    atomic_json(path, payload)
    with pytest.raises(ValueError, match="registered completed"):
        SavedTemperatureNodes(path.parent.parent)


@pytest.mark.parametrize("te", ["2.25", "2.5", "2.75"])
@pytest.mark.parametrize("policy", ["zero_onset", "clipped_table"])
@pytest.mark.parametrize("lang", ["zh", "en"])
def test_views_keep_selection_and_escape_values(saved, te, policy, lang):
    from arspectwin.platform.m2_node_assets import render

    app, _ = saved
    view = app.view(te, policy)
    view["lines"][0]["transition_id"] = "<script>unsafe</script>"
    page = render(view, app.metadata(), lang)
    assert f'<html lang="{lang}">' in page
    assert f"/nodes/{te}/{policy}/index." in page
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert page.count('aria-current="page"') == 2
    assert "8192" in page and "W m⁻² sr⁻¹" in page


def test_actual_http_readonly_gates_and_legacy_entry(saved):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from types import SimpleNamespace
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen

    from arspectwin.platform.m2_mixing_runtime import mixing_handler
    from arspectwin.platform.m2_node_runtime import node_handler
    from arspectwin.platform.m2_platform import m2_handler

    app, source = saved
    runtime = SimpleNamespace(sources=app.sources, servers={})

    class Base(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.m2_reply(200, b"<main>legacy</main>", "text/html")

        def do_POST(self):
            self.send_error(404)

    parent = m2_handler(Base, SimpleNamespace(busy=False), runtime)
    legacy = mixing_handler(parent, None, runtime)
    server = ThreadingHTTPServer(("127.0.0.1", 0), node_handler(legacy, app, runtime))
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(base + "/nodes/app.css", timeout=20) as r:
            assert r.status == 200 and b"main" in r.read()
        for te, policy in app.views:
            for lang in ("zh", "en"):
                with urlopen(f"{base}/nodes/{te}/{policy}/index.{lang}.html", timeout=20) as r:
                    assert r.status == 200 and r.headers["Cache-Control"] == "no-store"
        for token, path in app.artifacts.items():
            with urlopen(base + "/nodes/download/" + token, timeout=20) as r:
                assert r.read() == path.read_bytes()
        with urlopen(base + "/", timeout=20) as r:
            assert b"/nodes/2.5/zero_onset/index.zh.html" in r.read()
        for path, method, headers, code in (
            ("/mixing/index.zh.html", "PUT", {}, 405),
            ("/nodes/2.6/zero_onset/index.zh.html", "GET", {}, 404),
            ("/nodes/2.5/unknown/index.zh.html", "GET", {}, 404),
            ("/nodes/download/..%2Frates.json", "GET", {}, 409),
            ("/nodes/2.5/zero_onset/index.zh.html", "GET", {"Host": "bad.example"}, 403),
            ("/nodes/2.5/zero_onset/index.zh.html", "GET", {"Origin": "https://bad.example"}, 403),
            ("/nodes/2.5/zero_onset/index.zh.html", "GET", {"Sec-Fetch-Site": "cross-site"}, 403),
            *(
                ("/nodes/2.5/zero_onset/index.zh.html", m, {}, 405)
                for m in ("POST", "PUT", "PATCH", "DELETE")
            ),
        ):
            with pytest.raises(HTTPError) as error:
                urlopen(Request(base + path, method=method, headers=headers), timeout=20)
            assert error.value.code == code
        source.write_text("drift")
        with pytest.raises(HTTPError) as error:
            urlopen(base + "/nodes/2.5/zero_onset/index.zh.html", timeout=20)
        assert error.value.code == 409
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
