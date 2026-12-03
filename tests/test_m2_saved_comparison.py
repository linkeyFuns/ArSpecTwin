"""Saved comparison admission and read-only routing; no scientific runner."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from arspectwin.learn.m1_frozen_predictor import canonical, digest, pin
from arspectwin.platform import m2_saved_comparison as saved
from arspectwin.platform.m2_comparison_runtime import comparison_handler


@pytest.fixture
def comparison(tmp_path, monkeypatch):
    root, display = tmp_path / "result", tmp_path / "display"
    root.mkdir()
    display.mkdir()
    request = dict(
        common_frame_config=dict(
            electron_density_m3=1e16, beta_1s4=0.01, beta_1s2=0.1, onset_policy="clipped_table"
        ),
        spectrum_request=dict(
            instrument=dict(pixel_count=8192, wavelength_min_nm=650, wavelength_max_nm=1100)
        ),
    )
    (root / "request.snapshot.json").write_bytes(canonical(request))
    (root / "summary.csv").write_text(
        "temperature_eV,exposure_s,line_radiance_sum_W_m2_sr,expected_peak_counts\n"
        + "".join(f"{i},0.1,{i / 10},{i * 100}\n" for i in range(1, 6)),
        encoding="utf-8",
    )
    for name in ("comparison.npz", "results.zh.md", "results.en.md"):
        (root / name).write_bytes(b"saved")
    manifest = dict(
        status="completed",
        source_bindings=[],
        output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir()},
    )
    manifest["content_sha256"] = digest(manifest)
    (root / "comparison.manifest.json").write_bytes(canonical(manifest))
    for name in (
        "temperature-spectra.png",
        "temperature-spectra.svg",
        "line-fractions.png",
        "line-fractions.svg",
    ):
        (display / name).write_bytes(b"saved image")
    verification = dict(
        status="passed",
        corrected_display_only=True,
        comparison_manifest_sha256=manifest["content_sha256"],
        display_hashes={p.name: pin(p)["sha256"] for p in display.iterdir()},
    )
    (display / "verification.json").write_bytes(canonical(verification))
    monkeypatch.setattr(saved, "COMPARISON_SHA", manifest["content_sha256"])
    monkeypatch.setattr(saved, "DISPLAY_SHA", pin(display / "verification.json")["sha256"])
    return saved.SavedTemperatureComparison(root, display), root, display


def test_reports_root_rebases_comparison_paths(comparison, tmp_path, monkeypatch):
    _, root, display = comparison
    monkeypatch.setattr(saved, "COMPARISON_RELATIVE", root.name)
    monkeypatch.setattr(saved, "DISPLAY_RELATIVE", display.name)
    app = saved.SavedTemperatureComparison(reports_root=tmp_path)
    assert app.root == root
    assert app.display == display
    assert app.metadata()["scientific_execution_requested"] is False


def test_reports_root_missing_comparison_paths_is_explicit(tmp_path):
    with pytest.raises(ValueError, match="reports_root missing required comparison artifacts"):
        saved.SavedTemperatureComparison(reports_root=tmp_path / "missing-reports")


def test_metadata_and_fixed_artifact_allowlist(comparison):
    app, root, _ = comparison
    info = app.metadata()
    assert info["scientific_execution_requested"] is False
    assert [r["temperature_eV"] for r in info["rows"]] == [1, 2, 3, 4, 5]
    assert app.artifact("summary.csv").read_bytes() == (root / "summary.csv").read_bytes()
    for name in ("../summary.csv", str(root / "summary.csv"), "unknown"):
        with pytest.raises(ValueError):
            app.artifact(name)


def test_changed_display_verification_rejected_at_admission(comparison):
    _, root, display = comparison
    (display / "verification.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="verification hash"):
        saved.SavedTemperatureComparison(root, display)


@pytest.mark.parametrize("target", ["manifest", "summary", "image", "verification"])
def test_tampering_rejected_after_load(comparison, target):
    app, root, display = comparison
    path = {
        "manifest": root / "comparison.manifest.json",
        "summary": root / "summary.csv",
        "image": display / "temperature-spectra.png",
        "verification": display / "verification.json",
    }[target]
    path.write_bytes(b"drift")
    with pytest.raises(ValueError, match="source hash mismatch"):
        app.metadata()


def test_http_bilingual_pages_downloads_and_no_post(comparison):
    app, root, display = comparison
    before = {p: pin(p)["sha256"] for d in (root, display) for p in d.iterdir()}
    runtime = SimpleNamespace(sources=app.sources, servers={})

    class Base(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def m2_allowed(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def m2_reply(self, status, body, mime, download=None):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.send_error(404)

        def do_POST(self):
            self.send_error(404)

    server = ThreadingHTTPServer(("127.0.0.1", 0), comparison_handler(Base, app, runtime))
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        for lang in ("zh", "en"):
            with urlopen(url + f"/comparison/index.{lang}.html") as response:
                assert b"temperature-spectra.png" in response.read()
        with urlopen(url + "/comparison/download/summary.csv") as response:
            assert response.read() == (root / "summary.csv").read_bytes()
        with pytest.raises(HTTPError) as error:
            urlopen(Request(url + "/comparison/index.zh.html", data=b"{}"))
        assert error.value.code == 405
        assert before == {p: pin(p)["sha256"] for p in before}
        (display / "temperature-spectra.png").write_bytes(b"drift")
        with pytest.raises(HTTPError) as error:
            urlopen(url + "/comparison/index.zh.html")
        assert error.value.code == 409
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
