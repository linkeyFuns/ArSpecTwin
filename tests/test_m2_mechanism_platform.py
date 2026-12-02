"""Bilingual views and actual loopback gates, without platform/science startup."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from arspectwin.platform import m2_mechanism_assets as assets
from arspectwin.platform.m2_mechanism_runtime import mechanism_handler
from arspectwin.platform.m2_platform import m2_handler
from arspectwin.platform.m2_saved_mechanisms import SavedMechanismDiagnostics
from tests.test_m2_saved_mechanisms import fixture as fixture

pytestmark = pytest.mark.local_reports


@pytest.fixture
def app(fixture):
    return SavedMechanismDiagnostics(fixture[0])


@pytest.mark.parametrize("lang", ["zh", "en"])
@pytest.mark.parametrize("nm", [811.5311, 751.4652, 750.3869])
def test_bilingual_navigation_and_studied_donor_scope(app, lang, nm):
    page = assets.render(app.line_details(nm), app.metadata(), lang)
    assert f'<html lang="{lang}">' in page
    assert f"/mechanisms/{nm:.4f}/index." in page
    assert ('id="donor-not-studied"' in page) is (nm != 811.5311)
    assert "<script" not in page
    assert 'aria-current="page"' in page
    assert 'scope="col"' in page


def test_saved_text_is_escaped(app):
    detail = app.line_details(811.5311)
    detail["upper_level"]["display_name"] = '<script>alert("x")</script>'
    detail["link_changes"][0]["label"] = '<img onerror="bad">'
    page = assets.render(detail, app.metadata(), "en")
    assert "&lt;script&gt;" in page and "<script>" not in page
    assert "&lt;img onerror=" in page and "<img onerror=" not in page


def test_real_http_pages_downloads_delegation_and_rejections(app, fixture):
    root, source = fixture
    runtime = SimpleNamespace(sources=app.sources, servers={})

    class Base(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"legacy")

        def do_POST(self):
            self.send_error(404)

    parent = m2_handler(Base, SimpleNamespace(busy=False), runtime)
    server = ThreadingHTTPServer(("127.0.0.1", 0), mechanism_handler(parent, app, runtime))
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        for lang in ("zh", "en"):
            for nm in (811.5311, 751.4652, 750.3869):
                with urlopen(
                    f"{base}/mechanisms/{nm:.4f}/index.{lang}.html", timeout=20
                ) as response:
                    assert response.status == 200
                    assert response.headers["Cache-Control"] == "no-store"
                    assert f'<html lang="{lang}">'.encode() in response.read()
        with urlopen(base + "/", timeout=20) as response:
            assert b"/mechanisms/index.zh.html" in response.read()
        with urlopen(base + "/legacy", timeout=20) as response:
            assert response.read() == b"legacy"
        with urlopen(base + "/mechanisms/download/upper--summary.csv", timeout=20) as response:
            assert response.read() == (root / "upper/summary.csv").read_bytes()
        for path, method, headers, expected in (
            ("/mechanisms/unknown/index.zh.html", "GET", {}, 404),
            ("/mechanisms/download/..%2Fsummary.csv", "GET", {}, 409),
            ("/mechanisms/index.zh.html", "GET", {"Origin": "https://invalid.example"}, 403),
            ("/mechanisms/index.zh.html", "GET", {"Host": "invalid.example"}, 403),
            ("/mechanisms/index.zh.html", "GET", {"Sec-Fetch-Site": "cross-site"}, 403),
            ("/mechanisms/index.zh.html", "POST", {}, 405),
            ("/mechanisms/index.zh.html", "PUT", {}, 405),
            ("/mechanisms/index.zh.html", "DELETE", {}, 405),
            ("/mechanisms/index.zh.html", "POST", {"Origin": "https://invalid.example"}, 403),
        ):
            with pytest.raises(HTTPError) as error:
                urlopen(Request(base + path, method=method, headers=headers), timeout=20)
            assert error.value.code == expected
        source.write_text("changed", encoding="utf-8")
        with pytest.raises(HTTPError) as error:
            urlopen(base + "/mechanisms/index.zh.html", timeout=20)
        assert error.value.code == 409
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
