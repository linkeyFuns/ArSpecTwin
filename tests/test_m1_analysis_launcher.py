"""Launcher software fixtures; no new physics/calibration data or computations."""

from __future__ import annotations

import json
import socket
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace

import pytest
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_analysis_launcher as launch


def _fixture(tmp_path, monkeypatch):
    source = tmp_path / "software-source.txt"
    source.write_text("launcher software fixture", encoding="utf-8")
    queue = tmp_path / "queue"
    queue.mkdir()
    usability = tmp_path / "usability.yaml"
    usability.write_text("software-only placeholder", encoding="utf-8")
    identity = file_sha256(source)
    meta = dict(
        method=launch.web.METHOD,
        policy=launch.web.POLICY,
        read_only=True,
        browser_identity=identity,
        binding_count=1,
        queue_id="software-only-queue",
        queue_manifest_sha256=identity,
        usability_summary={"slot_row_count": 0, "point_row_count": 0},
        **dict.fromkeys(launch.ZERO_COUNTERS, 0),
    )
    saved_meta = dict(meta)

    class SavedApp:
        root = queue
        bindings = {str(source): identity}
        state = {"groups": []}
        usability_config = SimpleNamespace(port=8777)

        def __init__(self, config):
            self.identity = identity

        def _check(self):
            if file_sha256(source) != identity:
                raise ValueError("software source changed")

        def metadata(self):
            self._check()
            return dict(saved_meta)

    monkeypatch.setattr(launch.web, "AnalysisUsabilityBrowser", SavedApp)
    config = tmp_path / "launch.yaml"
    config.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                usability_config=str(usability),
                probe_timeout_s=1,
                startup_timeout_s=2,
            )
        ),
        encoding="utf-8",
    )
    return config, source, queue, meta


@contextmanager
def _service(meta, *, health=None, raw=None, status=200):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            value = (
                (
                    health
                    if health is not None
                    else dict(browser_identity=meta["browser_identity"], status="sources_unchanged")
                )
                if self.path == "/api/health"
                else meta
            )
            body = raw if raw is not None else json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _unused_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_check_only_is_read_only_and_reports_free_port(tmp_path, monkeypatch):
    config, _, _, _ = _fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(launch, "_spawn", lambda *args: pytest.fail("must not spawn"))
    before = set(tmp_path.rglob("*"))
    result = launch.inspect_analysis_launcher(config, port=_unused_port())
    assert result["status"] == "ready_to_start"
    assert result["service"]["status"] == "not_listening"
    assert result["service"]["listening_guaranteed"] is False
    assert set(tmp_path.rglob("*")) == before
    assert all(result[key] == 0 for key in launch.ZERO_COUNTERS)


def test_matching_service_reused_without_process_or_session(tmp_path, monkeypatch):
    config, _, _, meta = _fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(launch, "_spawn", lambda *args: pytest.fail("must not spawn"))
    session = tmp_path / "not-created"
    with _service(meta) as port:
        checked = launch.inspect_analysis_launcher(config, port=port)
        result = launch.start_analysis_launcher(
            config, port=port, language="en", session_directory=session
        )
    assert checked["status"] == "ready_running"
    assert result["status"] == "reused"
    assert result["selected_url"].endswith("index.en.html")
    assert result["process_created"] is False and not session.exists()


@pytest.mark.parametrize(
    "field,value",
    [
        ("method", "other-service"),
        ("read_only", False),
        ("policy", "other-policy"),
        ("queue_id", "other-queue"),
        ("new_cpu_propagation_count", 1),
        ("new_fit_count", 0),
    ],
)
def test_metadata_contract_conflicts_block_without_killing(tmp_path, monkeypatch, field, value):
    config, _, _, meta = _fixture(tmp_path, monkeypatch)
    if field == "new_fit_count":
        # Missing a required counter is not silently treated as zero.
        meta.pop("new_optimizer_execution_count")
    else:
        meta[field] = value
    monkeypatch.setattr(launch, "_spawn", lambda *args: pytest.fail("must not spawn"))
    with _service(meta) as port:
        result = launch.start_analysis_launcher(config, port=port)
    assert result["status"] == "blocked" and result["process_created"] is False
    assert result["service"]["status"] == "conflict"


@pytest.mark.parametrize(
    "health",
    [
        {"browser_identity": "sha256:wrong", "status": "sources_unchanged"},
        {"browser_identity": "sha256:wrong", "status": "sources_changed"},
    ],
)
def test_wrong_health_identity_is_not_reused(tmp_path, monkeypatch, health):
    config, _, _, meta = _fixture(tmp_path, monkeypatch)
    with _service(meta, health=health) as port:
        result = launch.inspect_analysis_launcher(config, port=port)
    assert result["status"] == "blocked" and result["service"]["status"] == "conflict"


@pytest.mark.parametrize(
    "raw,status",
    [(b"not-json", 200), (b"[]", 200), (b"{}", 409), (b"x" * 131073, 200)],
    ids=["non-json", "array", "http-conflict", "oversize"],
)
def test_invalid_or_error_responses_block(tmp_path, monkeypatch, raw, status):
    config, _, _, meta = _fixture(tmp_path, monkeypatch)
    with _service(meta, raw=raw, status=status) as port:
        result = launch.inspect_analysis_launcher(config, port=port)
    assert result["status"] == "blocked" and result["process_created"] is False


def test_config_failure_does_not_spawn_or_write(tmp_path, monkeypatch):
    config, _, _, _ = _fixture(tmp_path, monkeypatch)
    config.write_text("schema_version: bad\nhost: 0.0.0.0", encoding="utf-8")
    before = set(tmp_path.rglob("*"))
    result = launch.start_analysis_launcher(config, port=_unused_port())
    assert result["status"] == "blocked"
    assert result["checks"][0]["status"] == "failed"
    assert set(tmp_path.rglob("*")) == before


def test_source_failure_blocks_even_matching_service(tmp_path, monkeypatch):
    config, source, _, meta = _fixture(tmp_path, monkeypatch)
    source.write_text("changed software fixture", encoding="utf-8")
    with _service(meta) as port:
        result = launch.start_analysis_launcher(config, port=port)
    assert result["status"] == "blocked" and not result["process_created"]


def test_new_start_preserves_preflight_logs_and_success_receipt(tmp_path, monkeypatch):
    config, _, _, _ = _fixture(tmp_path, monkeypatch)
    port = _unused_port()
    calls = []

    def spawn(context, directory):
        calls.append((context.port, directory))
        (directory / "stdout.log").write_text("software startup", encoding="utf-8")
        (directory / "stderr.log").write_text("", encoding="utf-8")
        return SimpleNamespace(pid=12345, poll=lambda: None)

    monkeypatch.setattr(launch, "_spawn", spawn)
    monkeypatch.setattr(launch, "_wait_for_service", lambda context, child: {"status": "matching"})
    directory = tmp_path / "new-session"
    result = launch.start_analysis_launcher(config, port=port, session_directory=directory)
    assert result["status"] == "started" and result["process_created"]
    assert calls == [(port, directory)]
    preflight = json.loads((directory / "preflight.json").read_text("utf-8"))
    assert preflight["status"] == "ready_to_start"
    assert json.loads((directory / "launch-result.json").read_text("utf-8"))["status"] == "started"
    assert (directory / "stdout.log").read_text("utf-8") == "software startup"


@pytest.mark.parametrize("cause", ["spawn", "readiness"])
def test_failed_start_retains_partial_logs_and_explicit_status(tmp_path, monkeypatch, cause):
    config, _, _, _ = _fixture(tmp_path, monkeypatch)
    directory = tmp_path / "failed-session"

    def spawn(context, directory):
        (directory / "stderr.log").write_text("fixture failure retained", encoding="utf-8")
        if cause == "spawn":
            raise OSError("software spawn failure")
        return SimpleNamespace(pid=54321, poll=lambda: None)

    def wait(*args):
        raise ValueError("software readiness failure")

    monkeypatch.setattr(launch, "_spawn", spawn)
    monkeypatch.setattr(launch, "_wait_for_service", wait)
    result = launch.start_analysis_launcher(
        config, port=_unused_port(), session_directory=directory
    )
    assert result["status"] == "start_failed"
    assert (directory / "preflight.json").exists()
    assert (directory / "stderr.log").read_text("utf-8") == "fixture failure retained"
    saved = json.loads((directory / "launch-result.json").read_text("utf-8"))
    assert saved["status"] == "start_failed" and saved["error"]
    assert saved["process_created"] is (cause == "readiness")


@pytest.mark.parametrize("where", ["existing", "queue", "ancestor"])
def test_session_target_guard_precedes_spawn(tmp_path, monkeypatch, where):
    config, _, queue, _ = _fixture(tmp_path, monkeypatch)
    directory = {"existing": tmp_path, "queue": queue / "new", "ancestor": tmp_path.parent}[where]
    monkeypatch.setattr(launch, "_spawn", lambda *args: pytest.fail("must not spawn"))
    result = launch.start_analysis_launcher(
        config, port=_unused_port(), session_directory=directory
    )
    assert result["status"] == "blocked" and not result["process_created"]


def test_wait_stops_when_owned_child_exits(tmp_path, monkeypatch):
    config, _, _, _ = _fixture(tmp_path, monkeypatch)
    context = launch._context(config, port=_unused_port())
    child = SimpleNamespace(pid=1, poll=lambda: 7)
    with pytest.raises(ValueError, match="exit code 7"):
        launch._wait_for_service(context, child)


def test_wait_has_bounded_deadline_and_does_not_kill_child(tmp_path, monkeypatch):
    config, _, _, _ = _fixture(tmp_path, monkeypatch)
    context = launch._context(config, port=_unused_port())
    clock = iter([0.0, 0.1, 0.2, 3.0])
    monkeypatch.setattr(launch.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(launch.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(
        launch, "_probe_service", lambda *args, **kwargs: {"status": "not_listening"}
    )
    child = SimpleNamespace(pid=1, poll=lambda: None)
    with pytest.raises(TimeoutError):
        launch._wait_for_service(context, child)


def test_spawn_uses_argument_vector_hidden_windows_and_exclusive_logs(tmp_path, monkeypatch):
    config, _, _, _ = _fixture(tmp_path, monkeypatch)
    context = launch._context(config, port=_unused_port())
    directory = tmp_path / "spawn"
    directory.mkdir()
    captured = {}

    def popen(args, **kwargs):
        captured.update(args=args, **kwargs)
        assert not kwargs.get("shell", False)
        assert kwargs["stdin"] == launch.subprocess.DEVNULL
        assert kwargs["stdout"].name.endswith("stdout.log")
        return SimpleNamespace(pid=123, poll=lambda: None)

    monkeypatch.setattr(launch.subprocess, "Popen", popen)
    launch._spawn(context, directory)
    assert "serve" in captured["args"] and "--expected-launcher-identity" in captured["args"]
    assert captured["cwd"] == str(context.checkout)
    if launch.os.name == "nt":
        assert captured["creationflags"] & launch.subprocess.CREATE_NO_WINDOW
    assert (directory / "stdout.log").exists() and (directory / "stderr.log").exists()
    with pytest.raises(FileExistsError):
        launch._spawn(context, directory)


def test_drift_after_preflight_blocks_spawn(tmp_path, monkeypatch):
    config, source, _, _ = _fixture(tmp_path, monkeypatch)
    original = launch._probe_service

    def drift(*args, **kwargs):
        result = original(*args, **kwargs)
        source.write_text("changed after inspection", encoding="utf-8")
        return result

    monkeypatch.setattr(launch, "_probe_service", drift)
    monkeypatch.setattr(launch, "_spawn", lambda *args: pytest.fail("must not spawn"))
    result = launch.start_analysis_launcher(config, port=_unused_port())
    assert result["status"] == "blocked" and not result["process_created"]


def test_actual_saved_browser_contract_without_scientific_execution(tmp_path, monkeypatch):
    from test_m1_analysis_usability import _fixture as saved_fixture

    from arspectwin.infer import m1_native_forward, m1_observation_task

    usability, _, _ = saved_fixture(tmp_path, monkeypatch)
    config = tmp_path / "launch.yaml"
    config.write_text(
        yaml.safe_dump(dict(schema_version="1.0.0", usability_config=str(usability))),
        encoding="utf-8",
    )

    def forbidden(*args, **kwargs):
        pytest.fail("scientific execution forbidden")

    monkeypatch.setattr(m1_native_forward, "build_native_forward", forbidden)
    monkeypatch.setattr(m1_observation_task, "run_observation_task", forbidden)
    result = launch.inspect_analysis_launcher(config, port=_unused_port())
    assert result["status"] == "ready_to_start"
    assert result["usability_summary"]["slot_row_count"] == 12
    assert result["usability_summary"]["point_row_count"] == 108


def test_busy_non_http_listener_is_not_assumed_free(tmp_path, monkeypatch):
    config, _, _, _ = _fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(launch, "_spawn", lambda *args: pytest.fail("must not spawn"))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        result = launch.start_analysis_launcher(config, port=listener.getsockname()[1])
    assert result["status"] == "blocked" and not result["process_created"]


@pytest.mark.parametrize("key", ["binding_count", "new_cpu_propagation_count"])
def test_boolean_is_not_an_integer_service_counter(tmp_path, monkeypatch, key):
    config, _, _, meta = _fixture(tmp_path, monkeypatch)
    meta[key] = key == "binding_count"
    with _service(meta) as port:
        result = launch.inspect_analysis_launcher(config, port=port)
    assert result["status"] == "blocked"


def test_expected_child_identity_guard_precedes_bind(tmp_path, monkeypatch):
    config, _, _, _ = _fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(
        launch.web, "create_usability_server", lambda *a, **k: pytest.fail("must not bind")
    )
    with pytest.raises(ValueError, match="identity changed"):
        launch.serve_analysis_launcher(
            config, port=_unused_port(), expected_launcher_identity="wrong"
        )


def test_launcher_config_change_during_saved_load_rejected(tmp_path, monkeypatch):
    config, _, _, _ = _fixture(tmp_path, monkeypatch)
    original = launch.web.AnalysisUsabilityBrowser

    def change_configuration(path):
        result = original(path)
        config.write_bytes(config.read_bytes() + b"\n# changed while loading\n")
        return result

    monkeypatch.setattr(launch.web, "AnalysisUsabilityBrowser", change_configuration)
    result = launch.inspect_analysis_launcher(config, port=_unused_port())
    assert (
        result["status"] == "blocked" and "changed since inspection" in result["error"]["message"]
    )


def test_cli_json_check_never_dispatches_browser(tmp_path, monkeypatch, capsys):
    from workflows import launch_analysis as cli

    config, _, _, _ = _fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(cli.webbrowser, "open", lambda *a, **k: pytest.fail("must not open"))
    monkeypatch.setattr(
        launch.sys,
        "argv",
        ["launch_analysis", "check", str(config), "--port", str(_unused_port()), "--json"],
    )
    cli.main()
    assert json.loads(capsys.readouterr().out)["status"] == "ready_to_start"


@pytest.mark.parametrize("dispatch", ["accepted", "declined", "os_error"])
def test_cli_browser_dispatch_is_explicit_and_not_a_load_claim(
    tmp_path, monkeypatch, capsys, dispatch
):
    from workflows import launch_analysis as cli

    config, _, _, meta = _fixture(tmp_path, monkeypatch)
    opened = []

    def open_browser(url, **kwargs):
        opened.append(url)
        if dispatch == "os_error":
            raise OSError("software browser dispatch error")
        return dispatch == "accepted"

    monkeypatch.setattr(cli.webbrowser, "open", open_browser)
    with _service(meta) as port:
        monkeypatch.setattr(
            launch.sys,
            "argv",
            [
                "launch_analysis",
                "start",
                str(config),
                "--port",
                str(port),
                "--language",
                "en",
                "--open-browser",
                "--json",
            ],
        )
        cli.main()
    result = json.loads(capsys.readouterr().out)
    assert opened == [result["selected_url"]]
    assert result["browser_dispatch_accepted"] is (dispatch == "accepted")
    assert "page_loaded" not in result and result["status"] == "reused"


@pytest.mark.parametrize("option", ["--open-browser", "--session-directory"])
def test_cli_check_rejects_mutating_options(tmp_path, monkeypatch, option):
    from workflows import launch_analysis as cli

    config, _, _, _ = _fixture(tmp_path, monkeypatch)
    args = ["launch_analysis", "check", str(config), option]
    if option == "--session-directory":
        args.append(str(tmp_path / "session"))
    monkeypatch.setattr(launch.sys, "argv", args)
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 2
