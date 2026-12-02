"""Extend the saved comparison page with signed residuals; keep old routes intact."""

from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from arspectwin.learn.m1_frozen_predictor import merge_sources, pin
from arspectwin.platform import m2_pixel_residual_assets as assets
from arspectwin.platform.m2_history_runtime import REGISTRY
from arspectwin.platform.m2_node_comparison_runtime import M2NodeComparisonRuntime
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_saved_pixel_residuals import SavedPixelResiduals

ROOT = Path(__file__).resolve().parents[3]


class M2PixelResidualRuntime(M2NodeComparisonRuntime):
    def __init__(self, compatibility: str | Path, output: str | Path, registry: Path = REGISTRY):
        self.pixel_residuals: SavedPixelResiduals | None = None
        super().__init__(compatibility, output, registry)
        try:
            self.pixel_residuals = SavedPixelResiduals(self.nodes)
            self.node_comparison = self.pixel_residuals
            self.sources = merge_sources(
                [
                    *self.sources,
                    *self.pixel_residuals.sources,
                    pin(Path(__file__)),
                    pin(Path(assets.__file__)),
                    pin(ROOT / "workflows/serve_m2_pixel_residuals.py"),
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
            signed_pixel_residuals_ready=self.pixel_residuals is not None,
            signed_pixel_residuals_refitted=False,
        )

    def gated_handler(self, handler: Any) -> Any:
        if self.pixel_residuals is None:
            raise ValueError("saved residuals must be admitted before serving")
        return residual_handler(super().gated_handler(handler), self.pixel_residuals, self)


def residual_handler(parent: Any, app: SavedPixelResiduals, runtime: Any) -> Any:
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
                    label = "有符号残差图" if language == "zh" else "Signed residual plots"
                    page = body.decode("utf-8").replace(
                        "</nav>", f' · <a href="#pixel-residuals">{label}</a></nav>', 1
                    )
                    body = page.replace(
                        "</main>", assets.render(app.view(parts[1]), language) + "</main>", 1
                    ).encode("utf-8")
            super().m2_reply(status, body, mime, download)

    return Handler
