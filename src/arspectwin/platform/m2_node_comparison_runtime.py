"""Add saved holdout comparisons without modifying the bound node runtime."""

import mimetypes
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.platform import m2_node_comparison_assets as assets
from arspectwin.platform.m2_history_runtime import REGISTRY
from arspectwin.platform.m2_node_runtime import M2NodeRuntime
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_saved_node_comparison import SavedNodeComparison

ROOT = Path(__file__).resolve().parents[3]


class M2NodeComparisonRuntime(M2NodeRuntime):
    def __init__(self, compatibility: str | Path, output: str | Path, registry: Path = REGISTRY):
        self.node_comparison: SavedNodeComparison | None = None
        super().__init__(compatibility, output, registry)
        try:
            self.node_comparison = SavedNodeComparison(self.nodes)
            self.sources = merge_sources(
                [
                    *self.sources,
                    *self.node_comparison.sources,
                    pin(Path(__file__)),
                    pin(Path(assets.__file__)),
                    pin(ROOT / "workflows/serve_m2_node_comparison.py"),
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
            saved_holdout_comparison_ready=self.node_comparison is not None,
            saved_holdout_query_temperature_eV=2.5,
            saved_holdout_scientific_execution=False,
        )

    def gated_handler(self, handler: Any) -> Any:
        if self.node_comparison is None:
            raise ValueError("saved comparison must be admitted before serving")
        return comparison_handler(super().gated_handler(handler), self.node_comparison, self)


def comparison_handler(parent: Any, app: SavedNodeComparison, runtime: Any) -> Any:
    class Handler(parent):  # type: ignore[misc]
        def m2_reply(
            self, status: int, body: bytes, mime: str, download: str | None = None
        ) -> None:
            path = urlsplit(self.path).path
            if (
                self.server is runtime.servers.get("hub")
                and status == 200
                and mime.startswith("text/html")
                and path.startswith("/nodes/")
            ):
                parts = path.removeprefix("/nodes/").split("/")
                if len(parts) == 3 and parts[-1] in ("index.zh.html", "index.en.html"):
                    language = "zh" if parts[-1].endswith("zh.html") else "en"
                    label = (
                        "温度与亮度比较"
                        if language == "zh"
                        else "Temperature/brightness comparison"
                    )
                    page = body.decode("utf-8").replace(
                        "</nav>", f' · <a href="#holdout">{label}</a></nav>', 1
                    )
                    page = page.replace(
                        "<details>", assets.render(app.view(parts[1]), language) + "<details>", 1
                    )
                    body = page.encode("utf-8")
            super().m2_reply(status, body, mime, download)

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if self.server is not runtime.servers.get("hub") or not path.startswith(
                "/node-comparison/"
            ):
                super().do_GET()
                return
            if not self.m2_allowed():
                return
            try:
                parallel_check(runtime.sources)
                if not path.startswith("/node-comparison/download/"):
                    self.m2_reply(404, b"not found", "text/plain")
                    return
                artifact = app.artifact(unquote(path.removeprefix("/node-comparison/download/")))
                self.m2_reply(
                    200,
                    artifact.read_bytes(),
                    mimetypes.guess_type(artifact.name)[0] or "application/octet-stream",
                    None if artifact.suffix == ".png" else artifact.name,
                )
            except (ValueError, OSError, KeyError) as error:
                self.m2_reply(409, canonical(dict(error=str(error))), "application/json")

        def do_POST(self) -> None:
            if urlsplit(self.path).path.startswith("/node-comparison/"):
                if self.m2_allowed():
                    self.m2_reply(405, b"saved comparison is read only", "text/plain")
            else:
                super().do_POST()

        def do_PUT(self) -> None:
            if urlsplit(self.path).path.startswith("/node-comparison/"):
                self.do_POST()
            else:
                super().do_PUT()

        do_PATCH = do_PUT
        do_DELETE = do_PUT

    return Handler
