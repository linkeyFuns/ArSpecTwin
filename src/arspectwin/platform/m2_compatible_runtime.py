"""Explicit compatibility entry; old platform classes and manifests remain intact."""

from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources
from arspectwin.platform import m1_archive_assets
from arspectwin.platform.m2_archive_compatibility import inspect
from arspectwin.platform.m2_platform import CARD, M2PlatformRuntime

NOTICE = (
    '<section role="note"><p>历史保存结果／来源位置兼容 · '
    "Historical saved results / source-location compatibility (F2b-G1). "
    "未重新验证历史科学结果 / Historical science has not been revalidated.</p></section>"
)


class CompatibleM2PlatformRuntime(M2PlatformRuntime):
    def __init__(self, compatibility: str | Path, output: str | Path):
        self.compatibility = inspect(compatibility)
        root = Path(output).resolve()
        source = Path(self.compatibility["directory"])
        if root.is_relative_to(source) or source.is_relative_to(root):
            raise ValueError("session cannot overlap the compatibility inventory")
        super().__init__(self.compatibility["archive_config"], root)
        try:
            self.sources = merge_sources([*self.sources, *self.compatibility["sources"]])
            check_sources(self.sources)
            self.write_state()
        except Exception:
            self.close()
            raise

    def metadata(self) -> dict[str, Any]:
        return dict(
            super().metadata(),
            historical_source_compatibility=dict(
                policy=self.compatibility["policy"],
                directory=self.compatibility["directory"],
                scientific_revalidation=False,
            ),
        )

    def gated_handler(self, handler: Any) -> Any:
        return compatible_handler(super().gated_handler(handler), self)


def compatible_handler(parent: Any, runtime: Any) -> Any:
    class Handler(parent):  # type: ignore[misc]
        def compatibility_allowed(self) -> bool:
            if not self.m2_allowed():
                return False
            try:
                check_sources(runtime.compatibility["sources"])
            except (ValueError, OSError) as error:
                self.m2_reply(409, canonical(dict(error=str(error))), "application/json")
                return False
            return True

        def do_GET(self) -> None:
            if not self.compatibility_allowed():
                return
            if self.server is runtime.servers.get("hub") and urlsplit(self.path).path in {
                "/",
                "/index.html",
                "/index.zh.html",
                "/index.en.html",
            }:
                try:
                    check_sources(runtime.sources)
                    page = m1_archive_assets.HUB_HTML.replace("</main>", NOTICE + CARD + "</main>")
                    self.m2_reply(200, page.encode(), "text/html; charset=utf-8")
                except (ValueError, OSError) as error:
                    self.m2_reply(409, canonical(dict(error=str(error))), "application/json")
                return
            super().do_GET()

        def do_POST(self) -> None:
            with runtime.gate:
                if self.compatibility_allowed():
                    super().do_POST()

    return Handler
