"""Add saved M2 inversion diagnostics alongside simulation and comparison pages."""

import mimetypes
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.platform import m1_archive_assets, m2_comparison_assets
from arspectwin.platform import m2_inversion_assets as assets
from arspectwin.platform.m2_comparison_runtime import M2ComparisonRuntime
from arspectwin.platform.m2_compatible_runtime import NOTICE
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_platform import CARD
from arspectwin.platform.m2_saved_inversion import SavedInversionDiagnostics


class M2InversionRuntime(M2ComparisonRuntime):
    def __init__(self, compatibility: str | Path, output: str | Path):
        self.saved_inversion: SavedInversionDiagnostics | None = None
        super().__init__(compatibility, output)
        try:
            self.saved_inversion = SavedInversionDiagnostics()
            self.sources = merge_sources(
                [
                    *self.sources,
                    *self.saved_inversion.sources,
                    pin(Path(__file__)),
                    pin(Path(assets.__file__)),
                    pin(Path(__file__).with_name("m2_saved_inversion.py")),
                    pin(
                        Path(__file__).resolve().parents[3]
                        / "workflows/serve_m2_inversion_platform.py"
                    ),
                ]
            )
            parallel_check(self.sources)
            self.write_state()
        except Exception as error:
            self.status = "failed_startup"
            self.error = dict(type=type(error).__name__, message=str(error))
            self.close()
            raise

    def metadata(self) -> dict[str, Any]:
        return dict(
            super().metadata(),
            saved_m2_inversion_scientific_execution=False,
            saved_m2_inversion_url=None
            if "hub" not in self.servers
            else f"http://127.0.0.1:{self.servers['hub'].server_port}/inversion/index.zh.html",
        )

    def gated_handler(self, handler: Any) -> Any:
        assert self.saved_inversion is not None
        return inversion_handler(super().gated_handler(handler), self.saved_inversion, self)


def inversion_handler(parent: Any, app: SavedInversionDiagnostics, runtime: Any) -> Any:
    class Handler(parent):  # type: ignore[misc]
        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            home = path in {"/", "/index.html", "/index.zh.html", "/index.en.html"}
            if self.server is not runtime.servers.get("hub") or not (
                home or path == "/app.js" or path.startswith("/inversion/")
            ):
                super().do_GET()
                return
            if not self.m2_allowed():
                return
            try:
                parallel_check(runtime.sources)
                if home:
                    page = m1_archive_assets.HUB_HTML.replace(
                        "</main>",
                        NOTICE + CARD + m2_comparison_assets.CARD + assets.CARD + "</main>",
                    )
                    self.m2_reply(200, page.encode(), "text/html; charset=utf-8")
                elif path == "/app.js":
                    script = m1_archive_assets.HUB_JS.replace("六个入口", "九个入口").replace(
                        "Six entries", "Nine entries"
                    )
                    self.m2_reply(200, script.encode(), "text/javascript; charset=utf-8")
                elif path in {"/inversion/index.zh.html", "/inversion/index.en.html"}:
                    page = assets.render(app.metadata(), "zh" if path.endswith("zh.html") else "en")
                    self.m2_reply(200, page.encode(), "text/html; charset=utf-8")
                elif path.startswith("/inversion/download/"):
                    artifact = app.artifact(unquote(path.removeprefix("/inversion/download/")))
                    self.m2_reply(
                        200,
                        artifact.read_bytes(),
                        mimetypes.guess_type(artifact.name)[0] or "application/octet-stream",
                        None if artifact.suffix == ".png" else artifact.name,
                    )
                else:
                    self.m2_reply(404, b"not found", "text/plain")
            except (ValueError, OSError, KeyError) as error:
                self.m2_reply(409, canonical(dict(error=str(error))), "application/json")

        def do_POST(self) -> None:
            if urlsplit(self.path).path.startswith("/inversion/"):
                self.m2_reply(405, b"saved inversion diagnostics are read only", "text/plain")
                return
            super().do_POST()

    return Handler
