"""Isolate configured and integer capability domains in the composed research hub."""

from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from arspectwin.learn.m1_frozen_predictor import merge_sources, pin
from arspectwin.platform.m2_configured_jobs import ConfiguredNodeJobs
from arspectwin.platform.m2_configured_runtime import M2ConfiguredRuntime, configured_handler
from arspectwin.platform.m2_history_runtime import REGISTRY
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_pixel_residual_runtime import M2PixelResidualRuntime

ROOT = Path(__file__).resolve().parents[3]


def integrated_handler(parent: Any, app: ConfiguredNodeJobs, runtime: Any) -> Any:
    configured: Any = configured_handler(parent, app, runtime)

    class Handler(configured):  # type: ignore[misc]
        path: str
        configured_request = False

        def mark_namespace(self) -> None:
            # Capture the original namespace before v1 maps it onto /api/m2/.
            self.configured_request = self.server is runtime.servers.get("hub") and urlsplit(
                self.path
            ).path.startswith(("/configured/", "/api/configured/"))

        def m2_allowed(self, mutation: bool = False) -> bool:
            owner = configured if self.configured_request else parent
            return bool(owner.m2_allowed(self, mutation))

        def m2_reply(
            self, status: int, body: bytes, mime: str, download: str | None = None
        ) -> None:
            owner = configured if self.configured_request else parent
            if (
                not self.configured_request
                and self.server is runtime.servers.get("hub")
                and status == 200
                and mime.startswith("text/html")
                and urlsplit(self.path).path
                in {"/", "/index.html", "/index.zh.html", "/index.en.html"}
            ):
                card = (
                    "<section><h2>参数化光谱 / Configured spectrum</h2>"
                    '<a href="/configured/index.zh.html">中文计算</a> · '
                    '<a href="/configured/index.en.html">English calculation</a></section>'
                )
                body = body.decode("utf-8").replace("</main>", card + "</main>").encode("utf-8")
            owner.m2_reply(self, status, body, mime, download)

        def do_GET(self) -> None:
            self.mark_namespace()
            super().do_GET()

        def do_POST(self) -> None:
            self.mark_namespace()
            super().do_POST()

    return Handler


class IntegratedConfiguredRuntime(M2ConfiguredRuntime):
    """Versioned handler repair; all existing services, solver and queue stay shared."""

    def __init__(self, compatibility: str | Path, output: str | Path, registry: Path = REGISTRY):
        super().__init__(compatibility, output, registry)
        try:
            self.sources = merge_sources(
                [
                    *self.sources,
                    pin(Path(__file__)),
                    pin(ROOT / "workflows/serve_m2_configured_integrated.py"),
                    pin(ROOT / "scripts/legacy/Start-ArSpecTwin-Configured.ps1"),
                ]
            )
            parallel_check(self.sources)
            self.write_state()
        except Exception as error:
            self.status = "failed_startup"
            self.error = dict(type=type(error).__name__, message=str(error))
            self.close()
            raise

    def gated_handler(self, handler: Any) -> Any:
        if self.configured is None:
            raise ValueError("configured queue must be admitted before serving")
        parent = M2PixelResidualRuntime.gated_handler(self, handler)
        return integrated_handler(parent, self.configured, self)
