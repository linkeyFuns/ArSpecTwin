"""Versioned same-job physical recovery UI on the owned platform hub."""

from __future__ import annotations

import hmac
import json
import mimetypes
import secrets
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

import yaml

from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.platform import m1_recovery_assets as assets
from arspectwin.platform.m1_http import discard_request_body, read_request_body
from arspectwin.platform.m1_native_status_runtime import NativeStatusPlatformRuntime
from arspectwin.platform.m1_recovery_browser import (
    ExecuteRequest,
    NativeRecoveryBrowser,
    PairRequest,
    PrepareRequest,
)
from arspectwin.schemas import StrictModel


class RecoveryPlatformConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    native_platform_config: Path
    recovery_browser_config: Path


class RecoveryPlatformRuntime(NativeStatusPlatformRuntime):
    def __init__(self, config: str | Path, output: str | Path):
        self.recovery: NativeRecoveryBrowser | None = None
        path = Path(config).resolve()
        cfg = RecoveryPlatformConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
        self.recovery_token = secrets.token_urlsafe(32)
        super().__init__((path.parent / cfg.native_platform_config).resolve(), output)
        try:
            self.recovery = NativeRecoveryBrowser(
                (path.parent / cfg.recovery_browser_config).resolve()
            )
            self.recovery.reserve(self.output / "native-recovery")
        except BaseException as error:
            self.status = "failed_startup"
            self.error = dict(type=type(error).__name__, message=str(error))
            self.close()
            raise
        self.recovery.can_start = lambda: not self.busy()
        workspace = Path(__file__).resolve().parents[3]
        self.sources = merge_sources(
            [
                *self.sources,
                *self.recovery.sources,
                pin(path),
                pin(Path(__file__)),
                pin(Path(assets.__file__)),
                pin(workspace / "workflows/serve_recovery_platform.py"),
                pin(workspace / "scripts/legacy/Start-ArSpecTwin-Recovery-Platform.ps1"),
            ]
        )

    def metadata(self) -> dict[str, Any]:
        return dict(
            super().metadata(),
            recovery_extension="stage114_same_native_job_physical_UI",
            recovery_busy=self.recovery is not None and self.recovery.busy,
            recovery_url=None
            if "hub" not in self.servers
            else f"http://127.0.0.1:{self.servers['hub'].server_port}/recovery/index.zh.html",
        )

    def busy(self) -> bool:
        return super().busy() or (self.recovery is not None and self.recovery.busy)

    def close(self) -> None:
        if self.closed:
            return
        if self.recovery is not None:
            self.recovery.close()
        super().close()

    def gated_handler(self, handler: Any) -> Any:
        runtime = self
        assert runtime.recovery is not None
        app = runtime.recovery
        if runtime.native is not None:
            app.attach_native(runtime.native)
        parent = super().gated_handler(handler)

        class RecoveryHandler(parent):  # type: ignore[misc,valid-type]
            def recovery_allowed(self, mutation: bool = False) -> bool:
                host = f"127.0.0.1:{self.server.server_port}"
                origin = "http://" + host
                allowed = (
                    self.headers.get("Host") == host
                    and self.headers.get("Sec-Fetch-Site", "none") in {"none", "same-origin"}
                    and self.headers.get("Origin", origin) == origin
                )
                if mutation:
                    allowed = (
                        allowed
                        and self.headers.get("Origin") == origin
                        and hmac.compare_digest(
                            self.headers.get("X-ArSpec-Recovery", ""), runtime.recovery_token
                        )
                    )
                if not allowed:
                    discard_request_body(self)
                    self.reply(
                        403,
                        canonical(dict(error="local origin/capability required")),
                        "application/json",
                    )
                return allowed

            def do_GET(self) -> None:
                path = urlsplit(self.path).path
                if self.server is not runtime.servers.get("hub") or not (
                    path.startswith(("/recovery/", "/api/recovery/"))
                    or path in {"/", "/index.html", "/index.zh.html", "/index.en.html", "/app.js"}
                ):
                    super().do_GET()
                    return
                if not self.recovery_allowed():
                    return
                try:
                    runtime.checked_metadata()
                    if path in {"/", "/index.html", "/index.zh.html", "/index.en.html"}:
                        self.reply(200, assets.HUB_HTML.encode(), "text/html; charset=utf-8")
                    elif path == "/app.js":
                        self.reply(200, assets.HUB_JS.encode(), "text/javascript; charset=utf-8")
                    elif path in {"/recovery/index.zh.html", "/recovery/index.en.html"}:
                        self.reply(200, assets.HTML.encode(), "text/html; charset=utf-8")
                    elif path in {"/recovery/app.js", "/recovery/app.css"}:
                        self.reply(
                            200,
                            (assets.JS if path.endswith("js") else assets.CSS).encode(),
                            "text/javascript; charset=utf-8"
                            if path.endswith("js")
                            else "text/css; charset=utf-8",
                        )
                    elif path == "/api/recovery/catalog":
                        self.reply(
                            200,
                            canonical(dict(app.catalog(), capability=runtime.recovery_token)),
                            "application/json",
                        )
                    elif path == "/api/recovery/runs":
                        self.reply(200, canonical(dict(runs=app.runs())), "application/json")
                    elif path.startswith("/api/recovery/runs/"):
                        parts = path.removeprefix("/api/recovery/runs/").split("/")
                        if len(parts) == 1:
                            data = app.view(parts[0])
                        elif len(parts) == 3 and parts[1] == "curve":
                            data = app.curve(parts[0], unquote(parts[2]))
                        else:
                            raise ValueError("bounded registered recovery read route required")
                        self.reply(200, canonical(data), "application/json")
                    elif path.startswith("/recovery/download/"):
                        parts = path.removeprefix("/recovery/download/").split("/")
                        if len(parts) != 2:
                            raise ValueError("bounded download route required")
                        artifact = app.artifact(*parts)
                        self.reply(
                            200,
                            artifact.read_bytes(),
                            mimetypes.guess_type(artifact.name)[0] or "application/octet-stream",
                        )
                    else:
                        self.reply(
                            404, canonical(dict(error="unknown recovery route")), "application/json"
                        )
                except (ValueError, OSError, KeyError) as error:
                    self.reply(
                        409,
                        canonical(dict(status="failed_source_or_artifact", error=str(error))),
                        "application/json",
                    )

            def do_POST(self) -> None:
                path = urlsplit(self.path).path
                if self.server is not runtime.servers.get("hub") or not path.startswith(
                    "/api/recovery/"
                ):
                    with runtime.gate:
                        if app.busy:
                            discard_request_body(self)
                            self.reply(
                                409,
                                canonical(dict(error="physical recovery action active")),
                                "application/json",
                            )
                            return
                        super().do_POST()
                    return
                if not self.recovery_allowed(mutation=True):
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if (
                        self.headers.get("Content-Type") != "application/json"
                        or not 0 < length <= 4096
                    ):
                        raise ValueError("bounded JSON recovery request required")
                    payload = json.loads(read_request_body(self, length))
                    with runtime.gate:
                        if runtime.stop_event.is_set():
                            raise ValueError("owned session is stopping")
                        if path == "/api/recovery/prepare":
                            state = app.prepare(PrepareRequest.model_validate(payload))
                        else:
                            parts = path.removeprefix("/api/recovery/runs/").split("/")
                            if len(parts) != 2:
                                raise ValueError("registered recovery action route required")
                            if parts[1] == "run":
                                state = app.execute(
                                    parts[0], ExecuteRequest.model_validate(payload)
                                )
                            elif parts[1] == "pair":
                                state = app.pair(parts[0], PairRequest.model_validate(payload))
                            else:
                                raise ValueError("unknown recovery action")
                        self.reply(202, canonical(state), "application/json")
                except (ValueError, OSError, KeyError) as error:
                    discard_request_body(self)
                    self.reply(
                        409,
                        canonical(dict(status="recovery_action_rejected", error=str(error))),
                        "application/json",
                    )

        return RecoveryHandler
