"""Mount saved perturbation views on a new mechanism-platform session."""

import mimetypes
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.platform import m2_mixing_assets as assets
from arspectwin.platform.m2_history_runtime import REGISTRY
from arspectwin.platform.m2_mechanism_runtime import M2MechanismRuntime
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_saved_mixing import POLICIES, SavedMixingDiagnostics

ROOT = Path(__file__).resolve().parents[3]


class M2MixingRuntime(M2MechanismRuntime):
    def __init__(self, compatibility: str | Path, output: str | Path, registry: Path = REGISTRY):
        self.mixing = SavedMixingDiagnostics()
        super().__init__(compatibility, output, registry)
        try:
            self.sources = merge_sources(
                [
                    *self.sources,
                    *self.mixing.sources,
                    pin(Path(__file__)),
                    pin(Path(assets.__file__)),
                    pin(ROOT / "workflows/serve_m2_mixing_platform.py"),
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
            saved_mixing_scientific_execution=False,
            saved_mixing_url=None
            if "hub" not in self.servers
            else f"http://127.0.0.1:{self.servers['hub'].server_port}/mixing/index.zh.html",
        )

    def gated_handler(self, handler: Any) -> Any:
        return mixing_handler(super().gated_handler(handler), self.mixing, self)


def mixing_handler(parent: Any, app: SavedMixingDiagnostics, runtime: Any) -> Any:
    class Handler(parent):  # type: ignore[misc]
        def m2_reply(
            self, status: int, body: bytes, mime: str, download: str | None = None
        ) -> None:
            if (
                self.server is runtime.servers.get("hub")
                and status == 200
                and mime.startswith("text/html")
                and urlsplit(self.path).path.startswith("/mechanisms/")
            ):
                body = (
                    body.decode("utf-8").replace("</main>", assets.CARD + "</main>").encode("utf-8")
                )
            super().m2_reply(status, body, mime, download)

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if self.server is not runtime.servers.get("hub") or not path.startswith("/mixing/"):
                super().do_GET()
                return
            if not self.m2_allowed():
                return
            try:
                parallel_check(runtime.sources)
                if path == "/mixing/app.css":
                    self.m2_reply(200, assets.CSS.encode(), "text/css; charset=utf-8")
                    return
                if path.startswith("/mixing/download/"):
                    artifact = app.artifact(unquote(path.removeprefix("/mixing/download/")))
                    self.m2_reply(
                        200,
                        artifact.read_bytes(),
                        mimetypes.guess_type(artifact.name)[0] or "application/octet-stream",
                        None if artifact.suffix == ".png" else artifact.name,
                    )
                    return
                parts = path.removeprefix("/mixing/").split("/")
                if (
                    len(parts) not in (1, 2)
                    or parts[-1] not in ("index.zh.html", "index.en.html")
                    or (len(parts) == 2 and parts[0] not in POLICIES)
                ):
                    self.m2_reply(404, b"not found", "text/plain")
                    return
                policy = parts[0] if len(parts) == 2 else POLICIES[0]
                language = "zh" if parts[-1].endswith("zh.html") else "en"
                self.m2_reply(
                    200,
                    assets.render(app.view(policy), app.metadata(), language).encode(),
                    "text/html; charset=utf-8",
                )
            except (ValueError, OSError, KeyError) as error:
                self.m2_reply(409, canonical(dict(error=str(error))), "application/json")

        def do_POST(self) -> None:
            if urlsplit(self.path).path.startswith("/mixing/"):
                if self.m2_allowed():
                    self.m2_reply(405, b"saved mixing results are read only", "text/plain")
                return
            super().do_POST()

        def do_PUT(self) -> None:
            if urlsplit(self.path).path.startswith("/mixing/"):
                self.do_POST()
            else:
                self.send_error(501)

        do_PATCH = do_PUT
        do_DELETE = do_PUT

    return Handler
