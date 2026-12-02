"""Read-only history extension without changing frozen retrieval/simulation routes."""

import mimetypes
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.platform import m2_retrieval_assets
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_retrieval_history import SavedRetrievalHistory
from arspectwin.platform.m2_retrieval_runtime import M2RetrievalRuntime

ROOT = Path(__file__).resolve().parents[3]
REGISTRY = ROOT / "configs/m2_retrieval_history_20261025.json"
LINK = (
    "<section><h2>保存检索历史 / Saved retrieval history</h2>"
    '<a href="/history/index.zh.html">中文历史</a> · '
    '<a href="/history/index.en.html">English history</a></section>'
)


class M2HistoryRuntime(M2RetrievalRuntime):
    def __init__(self, compatibility: str | Path, output: str | Path, registry: Path = REGISTRY):
        # Admit read-only inputs before reserving a new session.
        self.history = SavedRetrievalHistory(registry)
        super().__init__(compatibility, output)
        try:
            self.sources = merge_sources(
                [
                    *self.sources,
                    *self.history.sources,
                    pin(Path(__file__)),
                    pin(ROOT / "workflows/serve_m2_history_platform.py"),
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
        return dict(super().metadata(), saved_retrieval_history_count=len(self.history.entries))

    def gated_handler(self, handler: Any) -> Any:
        return history_handler(super().gated_handler(handler), self.history, self)


def history_handler(parent: Any, app: SavedRetrievalHistory, runtime: Any) -> Any:
    class Handler(parent):  # type: ignore[misc]
        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            entry_page = path in {"/retrieval/index.zh.html", "/retrieval/index.en.html"}
            if self.server is not runtime.servers.get("hub") or not (
                entry_page or path.startswith("/history/")
            ):
                super().do_GET()
                return
            if not self.m2_allowed():
                return
            try:
                parallel_check(runtime.sources)
                lang = "zh" if path.endswith("zh.html") else "en"
                if entry_page:
                    page = m2_retrieval_assets.render(lang).replace("</main>", LINK + "</main>")
                elif path in {"/history/index.zh.html", "/history/index.en.html"}:
                    page = app.render(lang)
                else:
                    parts = [unquote(v) for v in path.removeprefix("/history/").split("/")]
                    if len(parts) == 2 and parts[1] in {"index.zh.html", "index.en.html"}:
                        page = app.render(lang, parts[0])
                    elif len(parts) == 3 and parts[0] == "download":
                        artifact = app.artifact(parts[1], parts[2])
                        self.m2_reply(
                            200,
                            artifact.read_bytes(),
                            mimetypes.guess_type(artifact.name)[0] or "application/octet-stream",
                            None if artifact.suffix == ".png" else artifact.name,
                        )
                        return
                    else:
                        self.m2_reply(404, b"not found", "text/plain")
                        return
                self.m2_reply(200, page.encode(), "text/html; charset=utf-8")
            except (ValueError, OSError, KeyError) as error:
                self.m2_reply(409, canonical(dict(error=str(error))), "application/json")

        def do_POST(self) -> None:
            if urlsplit(self.path).path.startswith("/history/"):
                self.m2_reply(405, b"saved retrieval history is read only", "text/plain")
                return
            super().do_POST()

    return Handler
