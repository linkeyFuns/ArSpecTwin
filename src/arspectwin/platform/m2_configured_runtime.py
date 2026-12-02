"""Add configured forwards to the existing research hub; reuse its mutation guards."""

from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.platform import m2_configured_assets as assets
from arspectwin.platform.m2_configured_jobs import ConfiguredNodeJobs
from arspectwin.platform.m2_history_runtime import REGISTRY
from arspectwin.platform.m2_pixel_residual_runtime import M2PixelResidualRuntime
from arspectwin.platform.m2_platform import m2_handler

ROOT = Path(__file__).resolve().parents[3]


def configured_handler(parent: Any, app: ConfiguredNodeJobs, runtime: Any) -> Any:
    secured: Any = m2_handler(parent, app, runtime)

    class Handler(secured):  # type: ignore[misc]
        path: str

        def do_GET(self) -> None:
            original: str = self.path
            path = urlsplit(original).path
            hub = self.server is runtime.servers.get("hub")
            if not hub or not path.startswith(("/configured/", "/api/configured/")):
                parent.do_GET(self)
                return
            if path.startswith("/api/configured/"):
                self.path = original.replace("/api/configured/", "/api/m2/", 1)
                try:
                    super().do_GET()
                finally:
                    self.path = original
                return
            if not self.m2_allowed():
                return
            try:
                check_sources(runtime.sources)
                pages = {
                    "/configured/index.zh.html": assets.page("zh"),
                    "/configured/index.en.html": assets.page("en"),
                    "/configured/app.js": assets.JS,
                    "/configured/app.css": assets.CSS,
                }
                if path not in pages:
                    self.m2_reply(404, b"not found", "text/plain")
                    return
                mime = (
                    "text/javascript"
                    if path.endswith(".js")
                    else ("text/css" if path.endswith(".css") else "text/html; charset=utf-8")
                )
                self.m2_reply(200, pages[path].encode(), mime)
            except (ValueError, OSError, KeyError) as error:
                self.m2_reply(409, canonical(dict(error=str(error))), "application/json")

        def do_POST(self) -> None:
            original: str = self.path
            path = urlsplit(original).path
            if path == "/api/configured/jobs" and self.server is runtime.servers.get("hub"):
                self.path = original.replace("/api/configured/", "/api/m2/", 1)
                try:
                    super().do_POST()
                finally:
                    self.path = original
            else:
                with runtime.gate:
                    if app.busy:
                        self.m2_reply(
                            409, b'{"error":"configured forward busy"}', "application/json"
                        )
                    else:
                        parent.do_POST(self)

    return Handler


class M2ConfiguredRuntime(M2PixelResidualRuntime):
    def __init__(self, compatibility: str | Path, output: str | Path, registry: Path = REGISTRY):
        self.configured: ConfiguredNodeJobs | None = None
        super().__init__(compatibility, output, registry)
        try:
            self.configured = ConfiguredNodeJobs(self.output / "configured-jobs", nodes=self.nodes)
            self.sources = merge_sources(
                [
                    *self.sources,
                    *self.configured.sources,
                    pin(Path(__file__)),
                    pin(Path(assets.__file__)),
                    pin(ROOT / "workflows/serve_m2_configured.py"),
                ]
            )
            check_sources(self.sources)
            self.write_state()
        except Exception as error:
            self.status = "failed_startup"
            self.error = dict(type=type(error).__name__, message=str(error))
            self.close()
            raise

    def metadata(self) -> dict[str, Any]:
        return dict(
            super().metadata(),
            configured_forward_ready=self.configured is not None,
            configured_forward_path="/configured/index.zh.html",
        )

    def busy(self) -> bool:
        return super().busy() or (self.configured is not None and self.configured.busy)

    def gated_handler(self, handler: Any) -> Any:
        if self.configured is None:
            raise ValueError("configured queue must be admitted before serving")
        return configured_handler(super().gated_handler(handler), self.configured, self)

    def close(self) -> None:
        if self.configured is not None:
            self.configured.close()
        super().close()
