"""Saved H2/H3 admission, bilingual views and read-only actual HTTP gates."""

from dataclasses import replace
from pathlib import Path

import pytest

from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json

ROOT = Path(__file__).resolve().parents[1]


pytestmark = pytest.mark.local_reports


@pytest.fixture
def saved(tmp_path, monkeypatch):
    from arspectwin.platform import m2_saved_mixing as module

    source = tmp_path / "source.txt"
    source.write_text("synthetic provenance fixture")
    specs = {}
    checks = {}
    for key, spec in module.REPORTS.items():
        directory = tmp_path / key
        directory.mkdir()
        for name in module.DOWNLOADS[key]:
            path = directory / name
            path.write_bytes(
                (ROOT / spec.directory / name).read_bytes()
                if path.suffix in (".csv", ".json")
                else b"fixture"
            )
        value = read_json(ROOT / spec.directory / spec.manifest)
        value["source_bindings"] = [pin(source)]
        value["output_hashes"] = {p.name: pin(p)["sha256"] for p in directory.iterdir()}
        value["content_sha256"] = digest({k: v for k, v in value.items() if k != "content_sha256"})
        manifest = directory / spec.manifest
        atomic_json(manifest, value)
        specs[key] = replace(spec, directory=key, content_sha256=value["content_sha256"])
        check_path, expected = module.CHECKS[key]
        check = read_json(ROOT / check_path)
        check["manifest"] = pin(manifest)
        check["verifier"] = pin(source)
        if key == "analysis":
            check["profiled_plot"] = []
            for extension in ("png", "svg"):
                image = tmp_path / f"ordering-profiled.{extension}"
                image.write_bytes(b"fixture image")
                check["profiled_plot"].append(pin(image))
        target = tmp_path / f"{key}.verification.json"
        atomic_json(target, check)
        checks[key] = (target.name, pin(target)["sha256"])
    monkeypatch.setattr(module, "REPORTS", specs)
    monkeypatch.setattr(module, "CHECKS", checks)
    return module.SavedMixingDiagnostics(tmp_path), source


def test_saved_views_have_correct_scope_and_copy_isolation(saved):
    app, _ = saved
    assert len(app.artifacts) == 20
    for policy in ("zero_onset", "clipped_table"):
        view = app.view(policy)
        assert (
            len(view["responses"]) == 12
            and len(view["secants"]) == 6
            and len(view["ordering"]) == 20
        )
        assert {r["temperature_eV"] for r in view["responses"]} == {2.5}
        view["responses"].clear()
        assert len(app.view(policy)["responses"]) == 12
    assert app.metadata()["scientific_execution_requested"] is False


def test_unknown_policy_and_unregistered_download_rejected(saved):
    app, _ = saved
    with pytest.raises(KeyError):
        app.view("other")
    with pytest.raises(ValueError):
        app.artifact("../scores.csv")


@pytest.mark.parametrize("change", ["source", "output", "manifest", "supplement"])
def test_drift_not_served(saved, change):
    app, source = saved
    target = {
        "source": source,
        "output": app.artifacts["analysis--responses.csv"],
        "manifest": app.artifacts["analysis--manifest.json"],
        "supplement": app.artifacts["checks--ordering-profiled.png"],
    }[change]
    target.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError):
        app.view("zero_onset")


@pytest.mark.parametrize("policy", ["zero_onset", "clipped_table"])
@pytest.mark.parametrize("language", ["zh", "en"])
def test_bilingual_views_preserve_policy_and_escape_saved_values(saved, policy, language):
    from arspectwin.platform.m2_mixing_assets import render

    app, _ = saved
    view = app.view(policy)
    view["ordering"][0]["scope"] = "<script>alert(1)</script>"
    page = render(view, app.metadata(), language)
    assert f'<html lang="{language}">' in page
    assert f"/mixing/{policy}/index." in page
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert 'scope="col"' in page and 'aria-current="page"' in page


def test_real_http_pages_download_protection_delegation_and_drift(saved):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from types import SimpleNamespace
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen

    from arspectwin.platform.m2_mixing_runtime import mixing_handler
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
    server = ThreadingHTTPServer(("127.0.0.1", 0), mixing_handler(parent, app, runtime))
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        for language in ("zh", "en"):
            for policy in ("zero_onset", "clipped_table"):
                with urlopen(f"{base}/mixing/{policy}/index.{language}.html", timeout=20) as r:
                    assert r.status == 200 and r.headers["Cache-Control"] == "no-store"
                    assert f'<html lang="{language}">'.encode() in r.read()
        with urlopen(base + "/mechanisms/index.en.html", timeout=20) as r:
            assert b"/mixing/index.en.html" in r.read()
        with urlopen(base + "/mixing/download/analysis--scores.csv", timeout=20) as r:
            assert r.read() == app.artifacts["analysis--scores.csv"].read_bytes()
        for path, method, headers, status in (
            ("/mixing/other/index.zh.html", "GET", {}, 404),
            ("/mixing/download/..%2Fscores.csv", "GET", {}, 409),
            ("/mixing/index.zh.html", "GET", {"Origin": "https://bad.example"}, 403),
            ("/mixing/index.zh.html", "GET", {"Host": "bad.example"}, 403),
            ("/mixing/index.zh.html", "GET", {"Sec-Fetch-Site": "cross-site"}, 403),
            ("/mixing/index.zh.html", "POST", {}, 405),
            ("/mixing/index.zh.html", "PUT", {}, 405),
            ("/mixing/index.zh.html", "PATCH", {}, 405),
            ("/mixing/index.zh.html", "DELETE", {}, 405),
            ("/mixing/index.zh.html", "POST", {"Origin": "https://bad.example"}, 403),
        ):
            with pytest.raises(HTTPError) as e:
                urlopen(Request(base + path, method=method, headers=headers), timeout=20)
            assert e.value.code == status
        source.write_text("drift")
        with pytest.raises(HTTPError) as e:
            urlopen(base + "/mixing/index.zh.html", timeout=20)
        assert e.value.code == 409
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
