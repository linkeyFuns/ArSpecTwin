"""Loopback-only startup/reuse of frozen analysis; never submit scientific work."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import yaml
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_analysis_usability as web
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical

METHOD = "loopback_read_only_saved_analysis_startup_not_scientific_execution"
ZERO_COUNTERS = (
    "new_forward_evaluation_count",
    "new_cpu_propagation_count",
    "new_optimizer_execution_count",
    "new_noise_draw_count",
)
MAX_RESPONSE_BYTES = 131072


class AnalysisLauncherConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    usability_config: Path
    probe_timeout_s: float = Field(default=10, ge=0.1, le=15)
    startup_timeout_s: float = Field(default=45, ge=0.5, le=60)


@dataclass
class _Context:
    config_path: Path
    config: AnalysisLauncherConfig
    app: web.AnalysisUsabilityBrowser
    metadata: dict[str, Any]
    bindings: dict[str, str]
    identity: str
    checkout: Path
    port: int
    protected_directories: list[Path]


def _context(config_path: str | Path, *, port: int | None = None) -> _Context:
    origin = Path(config_path).absolute()
    if any(p.is_symlink() for p in (origin, *origin.parents)):
        raise ValueError("symlinked launcher configurations are not accepted")
    origin = origin.resolve()
    raw_config = origin.read_bytes()
    config = AnalysisLauncherConfig.model_validate(yaml.safe_load(raw_config))
    usability_path = (origin.parent / config.usability_config).absolute()
    if any(p.is_symlink() for p in (usability_path, *usability_path.parents)):
        raise ValueError("symlinked usability configurations are not accepted")
    app = web.AnalysisUsabilityBrowser(usability_path.resolve())
    actual_port = app.usability_config.port if port is None else port
    if type(actual_port) is not int or not 1024 <= actual_port <= 65535:
        raise ValueError("port must be an integer in [1024, 65535]")
    checkout = Path(__file__).resolve().parents[3]
    bindings = dict(app.bindings)
    for path in (
        origin,
        Path(__file__),
        checkout / "workflows/launch_analysis.py",
        checkout / "scripts/legacy/Start-ArSpecTwin-Analysis.ps1",
        checkout / "tests/test_m1_analysis_launcher.py",
    ):
        if any(p.is_symlink() for p in (path, *path.parents)):
            raise ValueError("symlinked launcher sources are not accepted")
        bindings[str(path.resolve())] = (
            "sha256:" + hashlib.sha256(raw_config).hexdigest()
            if path == origin
            else file_sha256(path)
        )
    metadata = app.metadata()
    context = _Context(
        origin,
        config,
        app,
        metadata,
        bindings,
        "sha256:" + hashlib.sha256(_canonical(bindings)).hexdigest(),
        checkout,
        actual_port,
        [app.root, *(Path(g["source_directory"]) for g in app.state["groups"])],
    )
    _fresh(context)
    return context


def _fresh(context: _Context) -> None:
    for path, digest in context.bindings.items():
        if file_sha256(path) != digest:
            raise ValueError(f"launcher/source changed since inspection: {path}")


def _error(error: Exception) -> dict[str, str]:
    return dict(type=type(error).__name__, message=str(error))


def _read_json(port: int, route: str, *, deadline: float, timeout_s: float) -> dict[str, Any]:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("service probe deadline exceeded")
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=min(timeout_s, remaining))
    try:
        connection.request("GET", route)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"{route}: HTTP {response.status}; service not reusable")
        if response.getheader("Content-Type", "").split(";", 1)[0] != "application/json":
            raise ValueError(f"{route}: JSON content type required")
        raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("service response exceeds bounded inventory metadata size")
        value: Any = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError("service response must be a JSON object")
        return value
    finally:
        connection.close()


def _probe_service(
    context: _Context, *, deadline: float | None = None, check_bind: bool = True
) -> dict[str, Any]:
    """GET only; numeric loopback, no proxy, redirects, alternate port or process killing."""
    if check_bind:
        try:
            with socket.socket() as listener:
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                listener.bind(("127.0.0.1", context.port))
            return dict(status="not_listening", listening_guaranteed=False)
        except OSError:
            pass
    if deadline is None:
        deadline = time.monotonic() + 2 * context.config.probe_timeout_s
    health_received = False
    try:
        health = _read_json(
            context.port, "/api/health", deadline=deadline, timeout_s=context.config.probe_timeout_s
        )
        health_received = True
        if (
            health.get("status") != "sources_unchanged"
            or health.get("browser_identity") != context.app.identity
        ):
            raise ValueError("service health/source identity mismatch")
        meta = _read_json(
            context.port, "/api/meta", deadline=deadline, timeout_s=context.config.probe_timeout_s
        )
        if (
            meta.get("method") != web.METHOD
            or meta.get("policy") != web.POLICY
            or meta.get("read_only") is not True
            or type(meta.get("binding_count")) is not int
            or any(
                meta.get(key) != context.metadata[key]
                for key in (
                    "browser_identity",
                    "queue_id",
                    "queue_manifest_sha256",
                    "binding_count",
                )
            )
            or any(type(meta.get(key)) is not int or meta[key] != 0 for key in ZERO_COUNTERS)
        ):
            raise ValueError("service metadata identity/read-only/counter contract mismatch")
        return dict(status="matching", health=health, method=meta["method"], read_only=True)
    except ConnectionRefusedError as error:
        return (
            dict(status="unresponsive", error=_error(error))
            if health_received
            else dict(status="not_listening", listening_guaranteed=False)
        )
    except (OSError, ValueError, http.client.HTTPException) as error:
        return dict(status="conflict", error=_error(error))


def _base_report(config_path: str | Path) -> dict[str, Any]:
    return dict(
        schema_version="1.0.0",
        method=METHOD,
        checked_at_utc=datetime.now(UTC).isoformat(),
        config_path=str(Path(config_path).absolute()),
        status="blocked",
        checks=[],
        process_created=False,
        source_bindings=[],
        scope=(
            "saved-analysis startup/availability only; "
            "not accuracy, training or release eligibility"
        ),
        **dict.fromkeys(ZERO_COUNTERS, 0),
    )


def _inspect(
    config_path: str | Path, *, port: int | None, language: str
) -> tuple[dict[str, Any], _Context | None]:
    report = _base_report(config_path)
    try:
        if language not in {"zh", "en"}:
            raise ValueError("language must be zh or en")
        context = _context(config_path, port=port)
        urls = {lang: f"http://127.0.0.1:{context.port}/index.{lang}.html" for lang in ("zh", "en")}
        report.update(
            launcher_identity=context.identity,
            expected_browser_identity=context.app.identity,
            effective_port=context.port,
            source_binding_count=len(context.bindings),
            browser_source_binding_count=len(context.app.bindings),
            source_bindings=[dict(path=p, sha256=h) for p, h in sorted(context.bindings.items())],
            protected_directories=[str(p) for p in context.protected_directories],
            usability_summary=context.metadata["usability_summary"],
            urls=urls,
            selected_url=urls[language],
        )
        report["checks"].append(dict(check_id="saved_sources_and_launcher", status="passed"))
        service = _probe_service(context)
        _fresh(context)
        report["service"] = service
        ready = service["status"] in {"matching", "not_listening"}
        report["checks"].append(
            dict(check_id="configured_loopback_service", status="passed" if ready else "failed")
        )
        report["status"] = (
            "ready_running"
            if service["status"] == "matching"
            else "ready_to_start"
            if ready
            else "blocked"
        )
        return report, context
    except (OSError, ValueError, KeyError, TypeError) as error:
        report["checks"].append(
            dict(check_id="saved_sources_and_launcher", status="failed", error=_error(error))
        )
        report["error"] = _error(error)
        return report, None


def inspect_analysis_launcher(
    config_path: str | Path, *, port: int | None = None, language: str = "zh"
) -> dict[str, Any]:
    """No filesystem writes, new process or browser dispatch."""
    return _inspect(config_path, port=port, language=language)[0]


def _new_session_directory(context: _Context, directory: str | Path | None) -> Path:
    target = (
        Path(directory).absolute()
        if directory is not None
        else context.checkout
        / "reports/m1_analysis_launch_sessions"
        / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S_%fZ") + "_" + uuid4().hex[:8])
    )
    if any(p.is_symlink() for p in (target, *target.parents)):
        raise ValueError("symlinked session directories are not accepted")
    target = target.resolve()
    if (
        target.exists()
        or any(target.is_relative_to(p.resolve()) for p in context.protected_directories)
        or any(Path(p).is_relative_to(target) for p in context.bindings)
    ):
        raise ValueError("session directory must be new and outside registered sources/results")
    target.mkdir(parents=True, exist_ok=False)
    return target


def _write_receipt(path: Path, report: dict[str, Any]) -> None:
    body = dict(report)
    body["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(body)).hexdigest()
    with path.open("xb") as stream:
        stream.write(_canonical(body) + b"\n")


def _spawn(context: _Context, directory: Path) -> subprocess.Popen[bytes]:
    args = [
        sys.executable,
        "-X",
        "utf8",
        "-m",
        "workflows.launch_analysis",
        "serve",
        str(context.config_path),
        "--port",
        str(context.port),
        "--expected-launcher-identity",
        context.identity,
        "--expected-browser-identity",
        context.app.identity,
    ]
    options: dict[str, Any] = dict(
        cwd=str(context.checkout),
        stdin=subprocess.DEVNULL,
        close_fds=True,
    )
    if os.name == "nt":
        # ``CREATE_NO_WINDOW`` / ``CREATE_NEW_PROCESS_GROUP`` only exist on Windows; resolve
        # them defensively so the module stays importable and type-checkable elsewhere.
        options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    else:
        options["start_new_session"] = True
    with (directory / "stdout.log").open("xb") as out, (directory / "stderr.log").open("xb") as err:
        return subprocess.Popen(args, stdout=out, stderr=err, **options)


def _wait_for_service(context: _Context, child: subprocess.Popen[bytes]) -> dict[str, Any]:
    deadline = time.monotonic() + context.config.startup_timeout_s
    while time.monotonic() < deadline:
        code = child.poll()
        if code is not None:
            raise ValueError(f"owned startup process exited with exit code {code}")
        # Never reserve the port during readiness: that could race the child's bind.
        service = _probe_service(context, deadline=deadline, check_bind=False)
        if service["status"] == "matching":
            return service
        if service["status"] != "not_listening":
            raise ValueError(f"service became unverified during startup: {service}")
        time.sleep(min(0.25, max(0.0, deadline - time.monotonic())))
    raise TimeoutError(
        "startup readiness deadline exceeded; process/logs retained, no automatic termination"
    )


def start_analysis_launcher(
    config_path: str | Path,
    *,
    port: int | None = None,
    language: str = "zh",
    session_directory: str | Path | None = None,
) -> dict[str, Any]:
    """Reuse exact saved identity, otherwise launch only its read-only server; never kill."""
    report, context = _inspect(config_path, port=port, language=language)
    if context is None or report["status"] == "blocked":
        return report
    directory: Path | None = None
    try:
        _fresh(context)
        if report["status"] == "ready_running":
            report["status"] = "reused"
            return report
        directory = _new_session_directory(context, session_directory)
        report["session_directory"] = str(directory)
        _write_receipt(directory / "preflight.json", report)
        _fresh(context)
        child = _spawn(context, directory)
        report.update(process_created=True, process_id=child.pid)
        report["service"] = _wait_for_service(context, child)
        _fresh(context)
        report["status"] = "started"
    except (OSError, ValueError, KeyError, TypeError) as error:
        report.update(status="start_failed" if directory else "blocked", error=_error(error))
    if directory is not None:
        report["completed_at_utc"] = datetime.now(UTC).isoformat()
        try:
            _write_receipt(directory / "launch-result.json", report)
        except OSError as error:
            report.update(status="receipt_failed", receipt_error=_error(error))
    return report


def serve_analysis_launcher(
    config_path: str | Path,
    *,
    port: int | None = None,
    expected_launcher_identity: str | None = None,
    expected_browser_identity: str | None = None,
) -> None:
    """Hidden child entrypoint: reject drift before binding, then run the frozen viewer."""
    context = _context(config_path, port=port)
    if (
        expected_launcher_identity is not None and context.identity != expected_launcher_identity
    ) or (
        expected_browser_identity is not None and context.app.identity != expected_browser_identity
    ):
        raise ValueError("launcher/browser identity changed before child startup")
    _fresh(context)
    server = web.create_usability_server(context.app, port=context.port)
    print(f"http://127.0.0.1:{context.port}/index.zh.html", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
