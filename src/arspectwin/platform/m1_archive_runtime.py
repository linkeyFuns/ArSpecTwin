"""Independent archive/history entry on the existing owned platform."""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

import yaml

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.platform import m1_archive_assets as assets
from arspectwin.platform.m1_http import discard_request_body
from arspectwin.platform.m1_recovery_runtime import RecoveryPlatformRuntime
from arspectwin.platform.m1_session_archive import (
    ArchiveBrowser,
    ArchiveConfig,
    build_archive,
    discover,
    safe_path,
)
from arspectwin.schemas import StrictModel


class ArchivePlatformConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    recovery_platform_config: Path
    archive_config: Path


class ArchivePlatformRuntime(RecoveryPlatformRuntime):
    def __init__(
        self, config: str | Path, output: str | Path, *, archive_directory: str | Path | None = None
    ):
        self.archive: ArchiveBrowser | None = None
        path = safe_path(Path(config))
        cfg = ArchivePlatformConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
        archive_config = safe_path(path.parent / cfg.archive_config)
        root = safe_path(Path(output))
        previous = None if archive_directory is None else ArchiveBrowser(archive_directory)
        if previous is None:
            raw = ArchiveConfig.model_validate(yaml.safe_load(archive_config.read_text("utf-8")))
            raw = raw.model_copy(
                update={
                    **{
                        name: [(archive_config.parent / p).absolute() for p in getattr(raw, name)]
                        for name in (
                            "job_roots",
                            "session_roots",
                            "learning_directories",
                            "recovery_directories",
                        )
                    },
                    "session_search_root": None
                    if raw.session_search_root is None
                    else (archive_config.parent / raw.session_search_root).absolute(),
                }
            )
            protected = [c.directory.resolve() for c in discover(raw, {root})]
        else:
            protected = [
                previous.root,
                *(Path(e["directory"]).resolve() for e in previous.entries.values()),
            ]
        if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
            raise ValueError("new platform session cannot overlap archived sources")
        super().__init__(safe_path(path.parent / cfg.recovery_platform_config), root)
        try:
            if previous is None:
                build_archive(
                    archive_config, self.output / "archive", exclude_sessions={self.output}
                )
                self.archive = ArchiveBrowser(self.output / "archive")
            else:
                self.archive = previous
        except BaseException as error:
            self.status = "failed_startup"
            self.error = dict(type=type(error).__name__, message=str(error))
            self.close()
            raise
        workspace = Path(__file__).resolve().parents[3]
        self.archive_sources = merge_sources(
            [
                *self.archive.sources,
                pin(path),
                pin(Path(__file__)),
                pin(Path(assets.__file__)),
                pin(workspace / "workflows/session_archive.py"),
                pin(workspace / "scripts/legacy/Start-ArSpecTwin-Archive-Platform.ps1"),
            ]
        )
        self.sources = merge_sources([*self.sources, *self.archive_sources])

    def metadata(self) -> dict[str, Any]:
        return dict(
            super().metadata(),
            archive_extension="stage115_saved_session_reference_archive",
            archive_entry_count=0 if self.archive is None else len(self.archive.entries),
            archive_readonly=True,
            archive_automatic_resume=False,
            archive_url=None
            if "hub" not in self.servers
            else f"http://127.0.0.1:{self.servers['hub'].server_port}/archive/index.zh.html",
        )

    def gated_handler(self, handler: Any) -> Any:
        runtime = self
        parent = super().gated_handler(handler)
        assert self.archive is not None
        app = self.archive

        class ArchiveHandler(parent):  # type: ignore[misc,valid-type]
            def archive_allowed(self) -> bool:
                origin = f"http://127.0.0.1:{self.server.server_port}"
                allowed = (
                    self.headers.get("Host") == origin.removeprefix("http://")
                    and self.headers.get("Origin", origin) == origin
                    and self.headers.get("Sec-Fetch-Site", "none") in {"none", "same-origin"}
                )
                if not allowed:
                    discard_request_body(self)
                    self.reply(
                        403,
                        canonical(dict(error="local archive origin required")),
                        "application/json",
                    )
                return allowed

            def do_GET(self) -> None:
                path = urlsplit(self.path).path
                if self.server is not runtime.servers.get("hub") or not (
                    path.startswith(("/archive/", "/api/archive/"))
                    or path in {"/", "/index.html", "/index.zh.html", "/index.en.html", "/app.js"}
                ):
                    super().do_GET()
                    return
                try:
                    if not self.archive_allowed():
                        return
                    check_sources(runtime.archive_sources)
                    if path in {"/", "/index.html", "/index.zh.html", "/index.en.html"}:
                        self.reply(200, assets.HUB_HTML.encode(), "text/html; charset=utf-8")
                    elif path == "/app.js":
                        self.reply(200, assets.HUB_JS.encode(), "text/javascript; charset=utf-8")
                    elif path in {"/archive/index.zh.html", "/archive/index.en.html"}:
                        self.reply(200, assets.HTML.encode(), "text/html; charset=utf-8")
                    elif path in {"/archive/app.js", "/archive/app.css"}:
                        self.reply(
                            200,
                            (assets.JS if path.endswith("js") else assets.CSS).encode(),
                            "text/javascript; charset=utf-8"
                            if path.endswith("js")
                            else "text/css; charset=utf-8",
                        )
                    elif path == "/api/archive/catalog":
                        self.reply(200, canonical(app.catalog()), "application/json")
                    elif path.startswith("/api/archive/entries/"):
                        parts = path.removeprefix("/api/archive/entries/").split("/")
                        if len(parts) == 1:
                            value = app.detail(parts[0])
                            data = dict(
                                {k: v for k, v in value.items() if k != "curves"},
                                curve_observation_ids=[
                                    r["observation_id"] for r in value["curves"]
                                ],
                            )
                        elif len(parts) == 3 and parts[1] == "curve":
                            data = app.curve(parts[0], unquote(parts[2]))
                        else:
                            raise ValueError("registered archive read route required")
                        self.reply(200, canonical(data), "application/json")
                    elif path.startswith("/archive/download/"):
                        parts = path.removeprefix("/archive/download/").split("/")
                        if len(parts) != 2:
                            raise ValueError("bounded archive download required")
                        artifact = app.artifact(*parts)
                        self.reply(
                            200,
                            artifact.read_bytes(),
                            mimetypes.guess_type(artifact.name)[0] or "application/octet-stream",
                        )
                    else:
                        self.reply(
                            404, canonical(dict(error="unknown archive route")), "application/json"
                        )
                except ConnectionError:
                    return  # Cancelled reads do not become source failures or scientific retries.
                except (ValueError, OSError, KeyError) as error:
                    try:
                        self.reply(
                            409,
                            canonical(dict(status="failed_source_or_archive", error=str(error))),
                            "application/json",
                        )
                    except ConnectionError:
                        return

            def do_POST(self) -> None:
                if urlsplit(self.path).path.startswith(("/archive/", "/api/archive/")):
                    if self.archive_allowed():
                        discard_request_body(self)
                        self.reply(
                            405,
                            canonical(dict(error="archive is strictly read-only; no resume")),
                            "application/json",
                        )
                    return
                super().do_POST()

        return ArchiveHandler
