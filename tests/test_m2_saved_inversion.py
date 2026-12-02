"""Saved inversion admission, descriptive counts and read-only HTTP contracts."""

import csv
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from arspectwin.learn.m1_frozen_predictor import canonical, digest, pin
from arspectwin.platform import m2_saved_inversion as saved
from arspectwin.platform.m2_inversion_runtime import inversion_handler


@pytest.fixture
def diagnostics(tmp_path, monkeypatch):
    records = {}
    for key, spec in saved.REPORTS.items():
        directory = tmp_path / key
        directory.mkdir()
        rows = [
            dict(
                input_kind=kind,
                strategy=strategy,
                true_Te_eV=1,
                grid_Te_eV=2,
                refined_Te_eV=1 if strategy == "joint_short_long" else 2,
                selected_on_boundary="True" if kind == "noisy" else "False",
            )
            for kind in ("mean_control", "noisy")
            for strategy in ("joint_short_long", "single_equal_time")
        ]
        with (directory / "cases.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        (directory / "profiles.csv").write_text("node\n1\n2\n", encoding="utf-8")
        (directory / "summary.csv").write_text(
            "query_id,input_kind,strategy,selected_Te_eV,true_Te_eV,free_sse_span,fixed_sse_span\n"
            "heldout-10,noisy,joint_short_long,1,1,0.0002,0.03\n",
            encoding="utf-8",
        )
        for name in spec.figures:
            (directory / name).write_bytes(b"frozen image")
        (directory / "results.zh.md").write_bytes(b"saved result")
        payload = dict(
            status="completed",
            source_bindings=[],
            optimization_attempts=4,
            output_hashes={p.name: pin(p)["sha256"] for p in directory.iterdir()},
        )
        payload["content_sha256"] = digest(payload)
        (directory / spec.manifest).write_bytes(canonical(payload))
        records[key] = replace(spec, directory=key, content_sha256=payload["content_sha256"])
    monkeypatch.setattr(saved, "REPORTS", records)
    return saved.SavedInversionDiagnostics(tmp_path), tmp_path


def test_counts_are_saved_case_descriptions_not_accuracy_claims(diagnostics):
    app, _ = diagnostics
    info = app.metadata()
    assert info["scientific_execution_requested"] is False
    assert info["case_count"] == 4
    assert info["noisy_boundary"] == 2 and info["noisy_count"] == 2
    assert sum(r["refined_matches"] for r in info["ranking"]) == 2
    assert sum(r["grid_matches"] for r in info["ranking"]) == 0
    assert info["controls"][0]["free_sse_span"] == "0.0002"
    with pytest.raises(ValueError):
        app.artifact("../cases.csv")


@pytest.mark.parametrize("name", ["cases.csv", "refinement.png", "refinement.manifest.json"])
def test_original_source_drift_rejected(diagnostics, name):
    app, root = diagnostics
    (root / "ranking" / name).write_bytes(b"drift")
    with pytest.raises(ValueError, match="source hash mismatch"):
        app.metadata()


def test_wrong_original_identity_rejected_before_use(diagnostics):
    _, root = diagnostics
    (root / "ranking" / "refinement.manifest.json").write_bytes(b'{"status":"completed"}')
    with pytest.raises(ValueError, match="registered"):
        saved.SavedInversionDiagnostics(root)


def test_live_http_bilingual_download_and_readonly(diagnostics):
    app, root = diagnostics
    runtime = SimpleNamespace(sources=app.sources, servers={})
    before = {p: pin(p)["sha256"] for p in root.rglob("*") if p.is_file()}

    class Base(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def m2_allowed(self):
            return True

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

    server = ThreadingHTTPServer(("127.0.0.1", 0), inversion_handler(Base, app, runtime))
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(base + "/app.js") as response:
            assert b"Nine entries" in response.read()
        for lang in ("zh", "en"):
            with urlopen(base + f"/inversion/index.{lang}.html") as response:
                assert b"ranking--refinement.png" in response.read()
        with urlopen(base + "/inversion/download/control--summary.csv") as response:
            assert response.read() == (root / "control/summary.csv").read_bytes()
        with pytest.raises(HTTPError) as error:
            urlopen(Request(base + "/inversion/index.zh.html", data=b"{}"))
        assert error.value.code == 405
        assert before == {p: pin(p)["sha256"] for p in before}
        (root / "ranking/cases.csv").write_bytes(b"drift")
        with pytest.raises(HTTPError) as error:
            urlopen(base + "/inversion/index.zh.html")
        assert error.value.code == 409
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
