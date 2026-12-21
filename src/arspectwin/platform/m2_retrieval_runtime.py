"""Versioned retrieval UI wrapper; original platform and scientific code stay frozen."""

import hmac
import json
import mimetypes
import secrets
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.platform import (
    m1_archive_assets,
    m2_comparison_assets,
    m2_inversion_assets,
    m2_simulation_assets,
)
from arspectwin.platform import m2_retrieval_assets as assets
from arspectwin.platform.m1_http import read_request_body
from arspectwin.platform.m2_compatible_runtime import NOTICE
from arspectwin.platform.m2_inversion_runtime import M2InversionRuntime
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_platform import CARD
from arspectwin.platform.m2_retrieval_jobs import M2RetrievalJobs


class M2RetrievalRuntime(M2InversionRuntime):
    def __init__(self, compatibility: str | Path, output: str | Path):
        self.retrieval: M2RetrievalJobs | None = None
        super().__init__(compatibility, output)
        try:
            self.retrieval = M2RetrievalJobs(self.output / "m2-retrieval", self.m2)
            self.sources = merge_sources(
                [
                    *self.sources,
                    *self.retrieval.sources,
                    pin(Path(__file__)),
                    pin(Path(assets.__file__)),
                    pin(
                        Path(__file__).resolve().parents[3]
                        / "workflows/serve_m2_retrieval_platform.py"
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
            retrieval_busy=self.retrieval is not None and self.retrieval.busy,
            m2_retrieval_url=None
            if "hub" not in self.servers
            else f"http://127.0.0.1:{self.servers['hub'].server_port}/retrieval/index.zh.html",
        )

    def busy(self) -> bool:
        return super().busy() or (self.retrieval is not None and self.retrieval.busy)

    def gated_handler(self, handler: Any) -> Any:
        assert self.retrieval is not None
        return retrieval_handler(super().gated_handler(handler), self.retrieval, self)

    def close(self) -> None:
        if self.retrieval is not None:
            self.retrieval.close()
        super().close()


def retrieval_handler(parent: Any, app: M2RetrievalJobs, runtime: Any) -> Any:
    capability = secrets.token_urlsafe(32)

    class Handler(parent):  # type: ignore[misc]
        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            home = path in {"/", "/index.html", "/index.zh.html", "/index.en.html"}
            simulation = path in {"/m2/index.zh.html", "/m2/index.en.html"}
            if self.server is not runtime.servers.get("hub") or not (
                home
                or simulation
                or path == "/app.js"
                or path.startswith(("/retrieval/", "/api/retrieval/"))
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
                        NOTICE
                        + CARD
                        + m2_comparison_assets.CARD
                        + m2_inversion_assets.CARD
                        + assets.CARD
                        + "</main>",
                    )
                    self.m2_reply(200, page.encode(), "text/html; charset=utf-8")
                elif simulation:
                    page = m2_simulation_assets.HTML.replace("</main>", assets.CARD + "</main>")
                    self.m2_reply(200, page.encode(), "text/html; charset=utf-8")
                elif path == "/app.js":
                    script = m1_archive_assets.HUB_JS.replace("六个入口", "十个入口").replace(
                        "Six entries", "Ten entries"
                    )
                    self.m2_reply(200, script.encode(), "text/javascript; charset=utf-8")
                elif path in {"/retrieval/index.zh.html", "/retrieval/index.en.html"}:
                    self.m2_reply(
                        200,
                        assets.render("zh" if path.endswith("zh.html") else "en").encode(),
                        "text/html; charset=utf-8",
                    )
                elif path in {"/retrieval/app.js", "/retrieval/app.css"}:
                    self.m2_reply(
                        200,
                        (assets.JS if path.endswith("js") else assets.STYLE).encode(),
                        "text/javascript" if path.endswith("js") else "text/css",
                    )
                elif path == "/api/retrieval/catalog":
                    self.m2_reply(
                        200,
                        canonical(
                            dict(
                                app.catalog(),
                                capability=capability,
                                platform_busy=runtime.busy(),
                                stopping=runtime.stop_event.is_set(),
                            )
                        ),
                        "application/json",
                    )
                elif path.startswith("/api/retrieval/jobs/"):
                    parts = [
                        unquote(p) for p in path.removeprefix("/api/retrieval/jobs/").split("/")
                    ]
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
                if path != "/api/retrieval/jobs" or self.server is not runtime.servers.get("hub"):
                    if app.busy:
                        self.m2_reply(
                            409, canonical(dict(error="M2 retrieval busy")), "application/json"
                        )
                    elif path.startswith(("/api/retrieval/", "/retrieval/")):
                        self.m2_reply(405, b"retrieval route is read only", "text/plain")
                    else:
                        super().do_POST()
                    return
                if not self.m2_allowed():
                    return
                origin = f"http://127.0.0.1:{self.server.server_port}"
                if self.headers.get("Origin") != origin or not hmac.compare_digest(
                    self.headers.get("X-ArSpec-Retrieval", ""), capability
                ):
                    self.m2_reply(
                        403,
                        canonical(dict(error="local retrieval capability required")),
                        "application/json",
                    )
                    return
                try:
                    parallel_check(runtime.sources)
                    if runtime.stop_event.is_set() or runtime.busy():
                        raise ValueError("platform stopping or busy")
                    length = int(self.headers.get("Content-Length", "0"))
                    if (
                        self.headers.get("Content-Type") != "application/json"
                        or not 0 < length <= 16384
                    ):
                        raise ValueError("bounded JSON request required")
                    self.m2_reply(
                        202,
                        canonical(app.submit(json.loads(read_request_body(self, length)))),
                        "application/json",
                    )
                except (ValueError, OSError, KeyError) as error:
                    self.m2_reply(409, canonical(dict(error=str(error))), "application/json")

    return Handler
