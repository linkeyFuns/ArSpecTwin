"""Bounded parallel execution of unchanged source checks for the unified entry."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.platform import m1_archive_assets
from arspectwin.platform.m1_portal import PlatformRegistry
from arspectwin.platform.m2_compatible_runtime import NOTICE, CompatibleM2PlatformRuntime
from arspectwin.platform.m2_platform import CARD


def _check_one(record: dict[str, Any]) -> None:
    check_sources([record])


def parallel_check(records: list[dict[str, Any]]) -> None:
    """No memoization: each call checks every record, including original symlink checks."""
    with ThreadPoolExecutor(max_workers=8, thread_name_prefix="arspec-source") as executor:
        # Ordered consumption retains the first failing record in the supplied order.
        for _ in executor.map(_check_one, records):
            pass


class ParallelRegistry(PlatformRegistry):
    def check(self) -> None:
        parallel_check(self.sources)


class ParallelM2PlatformRuntime(CompatibleM2PlatformRuntime):
    def __init__(self, compatibility: str | Path, output: str | Path):
        super().__init__(compatibility, output)
        try:
            self.registry = ParallelRegistry(self.registry.path)
            code = [
                pin(Path(__file__)),
                pin(
                    Path(__file__).resolve().parents[3] / "workflows/serve_m2_parallel_platform.py"
                ),
            ]
            self.compatibility = dict(
                self.compatibility,
                sources=merge_sources([*self.compatibility["sources"], *code]),
            )
            self.sources = merge_sources([*self.sources, *code])
            parallel_check(self.sources)
            self.write_state()
        except Exception as error:
            self.status = "failed_startup"
            self.error = dict(type=type(error).__name__, message=str(error))
            self.close()
            raise

    def metadata(self) -> dict[str, Any]:
        return dict(super().metadata(), source_checks="original_per_record_parallel_8_no_cache")

    def checked_metadata(self) -> dict[str, Any]:
        parallel_check(self.sources)
        return self.metadata()

    def gated_handler(self, handler: Any) -> Any:
        return parallel_handler(super().gated_handler(handler), self)


def parallel_handler(parent: Any, runtime: Any) -> Any:
    class Handler(parent):  # type: ignore[misc]
        def compatibility_allowed(self) -> bool:
            if not self.m2_allowed():
                return False
            try:
                parallel_check(runtime.compatibility["sources"])
            except (ValueError, OSError) as error:
                self.m2_reply(409, canonical(dict(error=str(error))), "application/json")
                return False
            return True

        def do_GET(self) -> None:
            if self.server is runtime.servers.get("hub") and urlsplit(self.path).path in {
                "/",
                "/index.html",
                "/index.zh.html",
                "/index.en.html",
            }:
                if not self.compatibility_allowed():
                    return
                try:
                    parallel_check(runtime.sources)
                    page = m1_archive_assets.HUB_HTML.replace("</main>", NOTICE + CARD + "</main>")
                    self.m2_reply(200, page.encode(), "text/html; charset=utf-8")
                except (ValueError, OSError) as error:
                    self.m2_reply(409, canonical(dict(error=str(error))), "application/json")
                return
            super().do_GET()

    return Handler
