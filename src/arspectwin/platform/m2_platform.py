"""Add M2 routes to the existing archive platform, retaining owned-service gates."""

from __future__ import annotations

import hmac
import json
import mimetypes
import secrets
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.platform import m1_archive_assets as archive_assets
from arspectwin.platform import m2_simulation_assets as assets
from arspectwin.platform.m1_archive_runtime import ArchivePlatformRuntime
from arspectwin.platform.m1_http import discard_request_body, read_request_body
from arspectwin.platform.m2_simulation_jobs import M2SimulationJobs

CARD = (
    "<section><h2>M2 · CR 光谱模拟 / CR spectrum simulation</h2>"
    "<p>电子温度、密度与逃逸因子 / Electron temperature, density and escape factors</p>"
    '<a href="/m2/index.zh.html">中文模拟</a> · '
    '<a href="/m2/index.en.html">English simulation</a></section>'
)


def m2_handler(handler: Any, app: M2SimulationJobs, runtime: Any) -> Any:
    """Compose with the existing handler; gate all owned writes during M2 work."""
    capability = secrets.token_urlsafe(32)

    class Handler(handler):  # type: ignore[misc]
        def m2_reply(
            self, status: int, body: bytes, mime: str, download: str | None = None
        ) -> None:
            if status >= 400:
                discard_request_body(self)
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if download:
                self.send_header("Content-Disposition", f'attachment; filename="{download}"')
            self.end_headers()
            self.wfile.write(body)

        def m2_allowed(self, mutation: bool = False) -> bool:
            host = f"127.0.0.1:{self.server.server_port}"
            origin = "http://" + host
            allowed = (
                self.headers.get("Host") == host
                and self.headers.get("Origin", origin) == origin
                and self.headers.get("Sec-Fetch-Site", "none") in {"none", "same-origin"}
            )
            if mutation:
                allowed = (
                    allowed
                    and self.headers.get("Origin") == origin
                    and hmac.compare_digest(self.headers.get("X-ArSpec-M2", ""), capability)
                )
            if not allowed:
                self.m2_reply(
                    403,
                    canonical(dict(error="local origin/capability required")),
                    "application/json",
                )
            return bool(allowed)

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            hub = self.server is runtime.servers.get("hub")
            home = path in {"/", "/index.html", "/index.zh.html", "/index.en.html"}
            if not hub or not (home or path.startswith(("/m2/", "/api/m2/"))):
                super().do_GET()
                return
            if not self.m2_allowed():
                return
            try:
                check_sources(runtime.sources)
                if home:
                    page = (
                        assets.HTML
                        if getattr(runtime, "m2_only", False)
                        else archive_assets.HUB_HTML.replace("</main>", CARD + "</main>")
                    )
                    self.m2_reply(200, page.encode(), "text/html; charset=utf-8")
                elif path in {"/m2/index.zh.html", "/m2/index.en.html"}:
                    self.m2_reply(200, assets.HTML.encode(), "text/html; charset=utf-8")
                elif path in {"/m2/app.js", "/m2/app.css"}:
                    self.m2_reply(
                        200,
                        (assets.JS if path.endswith("js") else assets.CSS).encode(),
                        "text/javascript" if path.endswith("js") else "text/css",
                    )
                elif path == "/api/m2/catalog":
                    self.m2_reply(
                        200,
                        canonical(dict(app.catalog(), capability=capability)),
                        "application/json",
                    )
                elif path.startswith("/api/m2/jobs/"):
                    parts = [unquote(p) for p in path.removeprefix("/api/m2/jobs/").split("/")]
                    if len(parts) == 1:
                        self.m2_reply(200, canonical(app.view(parts[0])), "application/json")
                    elif len(parts) == 3 and parts[1] == "artifacts":
                        artifact = app.artifact(parts[0], parts[2])
                        self.m2_reply(
                            200,
                            artifact.read_bytes(),
                            mimetypes.guess_type(artifact.name)[0] or "application/octet-stream",
                            None if artifact.suffix == ".png" else artifact.name,
                        )
                    else:
                        self.m2_reply(404, b"not found", "text/plain")
                else:
                    self.m2_reply(404, b"not found", "text/plain")
            except (ValueError, OSError, KeyError) as error:
                self.m2_reply(409, canonical(dict(error=str(error))), "application/json")

        def do_POST(self) -> None:
            with runtime.gate:
                path = urlsplit(self.path).path
                if path != "/api/m2/jobs" or self.server is not runtime.servers.get("hub"):
                    if app.busy:
                        self.m2_reply(
                            409, canonical(dict(error="M2 simulation busy")), "application/json"
                        )
                        return
                    super().do_POST()
                    return
                if not self.m2_allowed(mutation=True):
                    return
                try:
                    check_sources(runtime.sources)
                    if runtime.stop_event.is_set() or runtime.busy():
                        raise ValueError("platform stopping or busy")
                    length = int(self.headers.get("Content-Length", "0"))
                    if (
                        self.headers.get("Content-Type") != "application/json"
                        or not 0 < length <= 16384
                    ):
                        raise ValueError("bounded JSON request required")
                    values = json.loads(read_request_body(self, length))
                    self.m2_reply(202, canonical(app.submit(values)), "application/json")
                except (ValueError, OSError, KeyError) as error:
                    self.m2_reply(409, canonical(dict(error=str(error))), "application/json")

    return Handler


class M2PlatformRuntime(ArchivePlatformRuntime):
    def __init__(self, config: str | Path, output: str | Path):
        self.m2: M2SimulationJobs | None = None
        super().__init__(config, output)
        try:
            self.m2 = M2SimulationJobs(self.output / "m2-simulation")
            workspace = Path(__file__).resolve().parents[3]
            self.sources = merge_sources(
                [
                    *self.sources,
                    *self.m2.sources,
                    pin(Path(__file__)),
                    pin(Path(assets.__file__)),
                    pin(workspace / "workflows/serve_m2_platform.py"),
                    pin(workspace / "scripts/legacy/Start-ArSpecTwin-M2-Platform.ps1"),
                ]
            )
        except Exception:
            self.close()
            raise

    def metadata(self) -> dict[str, Any]:
        return dict(
            super().metadata(),
            m2_busy=self.m2 is not None and self.m2.busy,
            m2_url=None
            if "hub" not in self.servers
            else f"http://127.0.0.1:{self.servers['hub'].server_port}/m2/index.zh.html",
        )

    def busy(self) -> bool:
        return super().busy() or (self.m2 is not None and self.m2.busy)

    def gated_handler(self, handler: Any) -> Any:
        parent = super().gated_handler(handler)
        assert self.m2 is not None
        return m2_handler(parent, self.m2, self)

    def close(self) -> None:
        if self.m2 is not None:
            self.m2.close()
        super().close()
