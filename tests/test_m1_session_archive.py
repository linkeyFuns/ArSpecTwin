"""Software-only archive fixtures: no synthetic atomic or experimental data."""

import json

import pytest
import yaml

from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform import m1_session_archive as archive


@pytest.fixture
def setup(tmp_path, monkeypatch):
    jobs = tmp_path / "jobs"
    job = jobs / "software-job"
    job.mkdir(parents=True)
    (job / "job.state.json").write_text('{"status":"completed"}', encoding="utf-8")
    (job / "result.csv").write_text("software_status\nretained\n", encoding="utf-8")
    config = tmp_path / "archive.yaml"
    config.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                archive_id="software-only",
                job_roots=[str(jobs)],
                session_roots=[],
                learning_directories=[],
                recovery_directories=[],
            )
        ),
        encoding="utf-8",
    )
    calls = []

    def read(candidate):
        calls.append(candidate)
        return dict(
            state={"status": "completed"},
            source_jobs=[str(job)],
            observations=[{"observation_id": "software:0"}],
            parameters=[
                dict(
                    observation_id="software:0",
                    method_id="software-only",
                    name="software_value",
                    unit_SI="1",
                    value_SI=-1,
                    is_fixed=False,
                    status="retained",
                    warnings=[],
                )
            ],
            curves=[],
            source_bindings=[pin(job / "job.state.json"), pin(job / "result.csv")],
            downloads={"result.csv": "result.csv"},
        )

    monkeypatch.setattr(archive, "read_candidate", read)
    return config, job, calls


def test_reopen_saved_archive_does_not_read_adapters_or_execute_work(setup, tmp_path):
    config, _, calls = setup
    output = tmp_path / "archive"
    manifest = archive.build_archive(config, output)
    assert len(calls) == 1 and len(manifest["entries"]) == 1
    key = manifest["entries"][0]["entry_key"]
    first = archive.ArchiveBrowser(output)
    second = archive.ArchiveBrowser(output)
    assert first.catalog() == second.catalog()
    assert first.detail(key)["parameters"][0]["value_SI"] == -1
    assert second.detail(key)["readonly"] and len(calls) == 1
    assert first.artifact(key, "result.csv").read_text("utf-8").startswith("software_status")


def test_relative_config_paths_are_canonical_before_identity_and_reopen(setup, tmp_path):
    config, job, calls = setup
    nested = tmp_path / "configs"
    nested.mkdir()
    payload = yaml.safe_load(config.read_text("utf-8"))
    payload["job_roots"] = ["../jobs", "../configs/../jobs"]
    relative_config = nested / "archive.yaml"
    relative_config.write_text(yaml.safe_dump(payload), encoding="utf-8")
    output = tmp_path / "archive"
    result = archive.build_archive(relative_config, output)
    assert len(result["entries"]) == len(calls) == 1
    assert result["entries"][0]["directory"] == str(job.resolve())
    assert archive.ArchiveBrowser(output).catalog()["entries"][0]["readonly"]


def test_failed_and_missing_candidates_are_retained(setup, tmp_path, monkeypatch):
    config, job, _ = setup
    missing = tmp_path / "missing-learning"
    payload = yaml.safe_load(config.read_text("utf-8"))
    payload["learning_directories"] = [str(missing)]
    config.write_text(yaml.safe_dump(payload), encoding="utf-8")

    def read(candidate):
        if candidate.directory == missing:
            raise FileNotFoundError("software missing directory")
        return dict(
            state={"status": "failed", "error": "software-only failure"},
            source_jobs=[],
            observations=[],
            parameters=[],
            curves=[],
            source_bindings=[pin(job / "job.state.json")],
            downloads={},
        )

    monkeypatch.setattr(archive, "read_candidate", read)
    result = archive.build_archive(config, tmp_path / "archive")
    assert len(result["entries"]) == 2
    assert {r["saved_status"] for r in result["entries"]} == {"failed", "unavailable"}
    failed = next(r for r in result["entries"] if r["saved_status"] == "failed")
    browser = archive.ArchiveBrowser(tmp_path / "archive")
    assert browser.detail(failed["entry_key"])["state"]["error"] == "software-only failure"
    missing_row = next(r for r in result["entries"] if r["saved_status"] == "unavailable")
    assert missing_row["registration_status"] == "blocked" and missing_row["error"]


def test_source_or_snapshot_drift_fails_selected_entry(setup, tmp_path):
    config, job, _ = setup
    output = tmp_path / "archive"
    result = archive.build_archive(config, output)
    key = result["entries"][0]["entry_key"]
    browser = archive.ArchiveBrowser(output)
    (job / "result.csv").write_text("changed software-only content", encoding="utf-8")
    assert browser.catalog()["entries"][0]["registration_status"] == "verified_at_registration"
    with pytest.raises(ValueError, match="hash"):
        browser.detail(key)
    with pytest.raises(ValueError):
        browser.artifact(key, "result.csv")


def test_snapshot_and_manifest_tampering_rejected(setup, tmp_path):
    config, _, _ = setup
    output = tmp_path / "archive"
    result = archive.build_archive(config, output)
    row = result["entries"][0]
    browser = archive.ArchiveBrowser(output)
    snapshot = output / row["snapshot_relative_path"]
    snapshot.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        browser.detail(row["entry_key"])
    manifest = output / archive.MANIFEST
    data = read_json(manifest)
    data["entries"] = []
    manifest.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        browser.catalog()


def test_no_overwrite_or_source_directory_output(setup, tmp_path):
    config, job, _ = setup
    with pytest.raises(ValueError):
        archive.build_archive(config, job / "archive")
    output = tmp_path / "archive"
    archive.build_archive(config, output)
    with pytest.raises((ValueError, FileExistsError)):
        archive.build_archive(config, output)


def test_strict_config_unknown_key_and_bounded_inventory(setup, tmp_path):
    config, job, _ = setup
    payload = yaml.safe_load(config.read_text("utf-8"))
    payload["resume"] = True
    config.write_text(yaml.safe_dump(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        archive.build_archive(config, tmp_path / "bad")
    payload.pop("resume")
    payload["max_entries"] = 1
    (job.parent / "software-second").mkdir()
    config.write_text(yaml.safe_dump(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="limit"):
        archive.build_archive(config, tmp_path / "bounded")
    assert read_json(tmp_path / "bounded/archive.state.json")["status"] == "failed_build"


def test_duplicate_candidates_deduplicated_not_observations(setup, tmp_path):
    config, _, calls = setup
    payload = yaml.safe_load(config.read_text("utf-8"))
    payload["job_roots"] *= 2
    config.write_text(yaml.safe_dump(payload), encoding="utf-8")
    result = archive.build_archive(config, tmp_path / "archive")
    assert len(result["entries"]) == len(calls) == 1


def test_unknown_ids_and_download_paths_rejected(setup, tmp_path):
    config, _, _ = setup
    result = archive.build_archive(config, tmp_path / "archive")
    browser = archive.ArchiveBrowser(tmp_path / "archive")
    key = result["entries"][0]["entry_key"]
    for name in ("../result.csv", "result.csv/extra", "unknown.csv"):
        with pytest.raises(ValueError):
            browser.artifact(key, name)
    with pytest.raises(ValueError):
        browser.detail("../arbitrary")


def test_resigned_manifest_cannot_register_an_unconfigured_directory(setup, tmp_path):
    config, _, _ = setup
    output = tmp_path / "archive"
    archive.build_archive(config, output)
    value = read_json(output / archive.MANIFEST)
    row = value["entries"][0]
    row["directory"] = str(tmp_path / "unconfigured-source")
    row["entry_key"] = "archive-" + digest([row["kind"], row["directory"]])[7:31]
    value.pop("content_sha256")
    value["content_sha256"] = digest(value)
    (output / archive.MANIFEST).write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="outside bound"):
        archive.ArchiveBrowser(output)


def test_session_discovery_is_bounded_and_skips_current_output(tmp_path):
    session = tmp_path / "m1_recovery_platform_session_old"
    run = session / "native-recovery/runs" / ("a" * 32)
    run.mkdir(parents=True)
    (session / "platform.state.json").write_text('{"status":"stopped"}', encoding="utf-8")
    ignored = tmp_path / "other-directory"
    ignored.mkdir()
    current = tmp_path / "m1_archive_platform_session_current"
    current.mkdir()
    cfg = archive.ArchiveConfig(
        schema_version="1.0.0", archive_id="software-only", session_search_root=tmp_path
    )
    found = archive.discover(cfg, {current.resolve()})
    assert [(c.kind, c.directory) for c in found] == [("recovery_run", run), ("session", session)]


def test_http_archive_reads_denies_mutation_origin_and_unknown_paths(setup, tmp_path):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Event, RLock, Thread
    from types import SimpleNamespace
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen

    from arspectwin.platform.m1_archive_runtime import ArchivePlatformRuntime

    config, _, calls = setup
    result = archive.build_archive(config, tmp_path / "archive")
    key = result["entries"][0]["entry_key"]
    app = archive.ArchiveBrowser(tmp_path / "archive")
    runtime = object.__new__(ArchivePlatformRuntime)
    runtime.archive, runtime.archive_sources = app, []
    runtime.recovery, runtime.native = SimpleNamespace(busy=False), None
    runtime.gate, runtime.stop_event, runtime.servers = RLock(), Event(), {}
    runtime.busy = lambda: False
    runtime.checked_metadata = lambda: {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body, mime):
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.reply(404, b"{}", "application/json")

        def do_POST(self):
            self.reply(200, b"{}", "application/json")

    server = ThreadingHTTPServer(("127.0.0.1", 0), runtime.gated_handler(Handler))
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        for route in (
            "/",
            "/app.js",
            "/archive/index.zh.html",
            "/archive/index.en.html",
            "/api/archive/catalog",
            "/api/archive/entries/" + key,
            "/archive/download/" + key + "/result.csv",
        ):
            with urlopen(base + route, timeout=5) as response:
                assert response.status == 200
        for route in (
            "/api/archive/prepare",
            "/api/archive/entries/" + key + "/run",
            "/archive/resume",
        ):
            with pytest.raises(HTTPError) as error:
                urlopen(
                    Request(base + route, data=b"{}", method="POST", headers={"Origin": base}),
                    timeout=5,
                )
            assert error.value.code == 405
        with pytest.raises(HTTPError) as error:
            urlopen(
                Request(
                    base + "/api/archive/catalog", headers={"Origin": "https://untrusted.invalid"}
                ),
                timeout=5,
            )
        assert error.value.code == 403
        for route in ("/api/archive/entries/unknown", "/archive/download/" + key + "/unknown.csv"):
            with pytest.raises(HTTPError) as error:
                urlopen(base + route, timeout=5)
            assert error.value.code == 409
        assert len(calls) == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


def test_incomplete_run_has_no_resume_path(tmp_path):
    from arspectwin.platform.m1_archive_readers import run_state

    root = tmp_path / ("a" * 32)
    root.mkdir()
    (root / "run.state.json").write_text(
        json.dumps(dict(run_id=root.name, status="prepared")), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="never resumed"):
        run_state(root)
