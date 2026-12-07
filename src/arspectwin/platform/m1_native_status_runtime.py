"""Small additive platform overlay; execution/ownership gates are inherited unchanged."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin
from arspectwin.platform.m1_native_runtime import NativePlatformRuntime
from arspectwin.platform.m1_native_status_assets import JS


class NativeStatusPlatformRuntime(NativePlatformRuntime):
    def __init__(self, config: str | Path, output: str | Path):
        super().__init__(config, output)
        workspace = Path(__file__).resolve().parents[3]
        self.sources = merge_sources(
            [
                *self.sources,
                pin(Path(__file__)),
                pin(Path(__file__).with_name("m1_native_status_assets.py")),
                pin(workspace / "workflows/serve_native_status_platform.py"),
                pin(workspace / "scripts/legacy/Start-ArSpecTwin-Native-Platform-v0.1.1.ps1"),
            ]
        )

    def metadata(self) -> dict[str, Any]:
        return dict(super().metadata(), ui_status_overlay="stage113_completion_notice_v0.1.1")

    def gated_handler(self, handler: Any) -> Any:
        runtime = self
        parent = super().gated_handler(handler)

        class StatusHandler(parent):  # type: ignore[misc,valid-type]
            def do_GET(self) -> None:
                if (
                    self.server is runtime.servers.get("hub")
                    and urlsplit(self.path).path == "/native/app.js"
                ):
                    try:
                        check_sources(runtime.sources)
                        body, status = JS.encode("utf-8"), 200
                    except (ValueError, OSError):
                        body, status = b"/* frozen source drift; reload rejected */", 409
                    self.send_response(status)
                    self.send_header("Content-Type", "text/javascript; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                super().do_GET()

        return StatusHandler
