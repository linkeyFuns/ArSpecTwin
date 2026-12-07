"""One-origin read-only demo navigation over existing saved exposure/recovery APIs."""

from __future__ import annotations

import mimetypes
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal, cast
from urllib.parse import unquote, urlsplit

import yaml
from pydantic import Field

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.platform import m1_demo_hub_assets as assets
from arspectwin.platform import m1_recovery_results_browser_assets as recovery_assets
from arspectwin.platform.m1_exposure_browser import ExposureBrowser, no_links
from arspectwin.platform.m1_recovery_results_browser import DOWNLOADS as RESULT_DOWNLOADS
from arspectwin.platform.m1_recovery_results_browser import ResultsBrowser
from arspectwin.platform.m1_sockets import exclusive_bind
from arspectwin.schemas import StrictModel


class DemoHubConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    hub_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    exposure_browser_config: Path
    exposure_browser_config_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    results_browser_config: Path
    results_browser_config_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


class DemoHub:
    def __init__(self, config_path: str | Path):
        path = Path(config_path).absolute()
        no_links(path)
        origin = pin(path)
        self.config = DemoHubConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
        configs = []
        config_bindings = []
        for name in ("exposure_browser_config", "results_browser_config"):
            child = path.parent / getattr(self.config, name)
            no_links(child)
            binding = pin(child)
            if binding["sha256"] != getattr(self.config, name + "_sha256"):
                raise ValueError("child configuration hash mismatch")
            configs.append(child.resolve())
            config_bindings.append(binding)
        self.exposure = ExposureBrowser(configs[0])
        self.closed = False
        try:
            self.results = ResultsBrowser(configs[1])
            live = {r["job_key"]: r for r in self.exposure.catalog()["rows"]}
            saved = self.results.manifest["catalog_rows"]
            if len(live) != len(saved) or set(live) != {r["job_key"] for r in saved}:
                raise ValueError("common exposure/atlas row identity required")
            for row in saved:
                current = live[row["job_key"]]
                if any(current[k] != row[k] for k in ("point_index", "policy_id")):
                    raise ValueError("common exposure/atlas policy identity required")
                if row["job_directory"] is not None and (
                    Path(row["job_directory"]) != self.exposure.directories.get(row["job_key"])
                ):
                    raise ValueError("common exposure/atlas directory identity required")
            for row in self.results.observations.values():
                if Path(row["job_directory"]) != self.exposure.directories.get(row["job_key"]):
                    raise ValueError("observation/exposure directory identity required")
            workspace = Path(__file__).resolve().parents[3]
            self.sources = merge_sources(
                [
                    *self.exposure.sources,
                    *self.results.sources,
                    origin,
                    *config_bindings,
                    pin(Path(__file__)),
                    pin(Path(assets.__file__)),
                    pin(workspace / "workflows/serve_demo_hub.py"),
                    pin(workspace / "scripts/legacy/Start-ArSpecTwin-Demo.ps1"),
                ]
            )
            self.check()
        except BaseException:
            self.close()
            raise

    def check(self) -> None:
        if self.closed:
            raise ValueError("demo hub closed")
        for record in self.sources:
            no_links(Path(record["path"]))
        check_sources(self.sources)

    def metadata(self) -> dict[str, Any]:
        self.check()
        recovery = self.results.catalog()
        exposure = self.exposure.catalog()
        rows = [dict(r, can_run=False) for r in exposure["rows"]]
        value = dict(
            hub_id=self.config.hub_id,
            read_only=True,
            new_scientific_calls=0,
            exposure_rows=rows,
            task_status_counts=dict(Counter(r["status"] for r in rows)),
            ideal_observations=[r for r in recovery["observations"] if r["noise_mode"] == "off"],
            counts=dict(
                observations=len(recovery["observations"]),
                branches=sum(recovery["branch_status_counts"].values()),
                historical_CPU_passes=recovery["CPU_passing_records"],
                completed_tasks=sum(r["status"] == "completed" for r in rows),
                retained_plan_blocks=sum(r["status"] == "plan_blocked" for r in rows),
            ),
            source_binding_count=len(self.sources),
            routes={name: f"/{name}/index" for name in ("simulation", "exposures", "recovery")},
        )
        self.check()
        return value

    def simulation(self, key: str) -> dict[str, Any]:
        self.check()
        record = self.results.observations.get(key)
        if record is None or record["noise_mode"] != "off":
            raise ValueError("registered saved ideal observation required")
        saved = self.results.view(key)
        result = {
            name: saved[name]
            for name in (
                "observation",
                "wavelength_m",
                "pixel_edges_m",
                "observed_counts",
                "usable_mask",
                "usable_pixels",
                "fit_wavelength_bounds_m",
                "focus_wavelength_bounds_m",
                "wavelength_medium",
            )
            if name in saved
        }
        self.check()
        return dict(result, read_only=True, new_scientific_calls=0)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.exposure.close()

    def __enter__(self) -> DemoHub:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


def wrapped_recovery(kind: str) -> str:
    """Adapt only URL strings/navigation; frozen result assets are not edited."""
    value = getattr(recovery_assets, kind)
    if kind == "JS":
        for source, target in (
            ("/api/catalog", "/api/recovery/catalog"),
            ("/api/observations/", "/api/recovery/observations/"),
            ("/download/", "/recovery/download/"),
        ):
            if value.count(source) != 1:
                raise ValueError("frozen recovery URL adapter contract changed")
            value = value.replace(source, target)
    elif kind == "HTML":
        for source, target in (
            ("/app.js", "/recovery/app.js"),
            ("/app.css", "/recovery/app.css"),
            ("<main>", "<main>" + assets.NAV),
        ):
            if value.count(source) != 1:
                raise ValueError("frozen recovery HTML adapter contract changed")
            value = value.replace(source, target)
    elif kind == "CSS":
        value += assets.NAV_CSS
    else:
        raise ValueError("registered asset required")
    return cast(str, value)


def create_server(app: DemoHub, *, port: int = 0) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def reply(self, code: int, body: bytes, mime: str, download: str | None = None) -> None:
            self.send_response(code)
            for name, value in (
                ("Content-Type", mime),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
                ("Referrer-Policy", "no-referrer"),
                (
                    "Content-Security-Policy",
                    "default-src 'self'; script-src 'self'; "
                    "style-src 'self'; img-src 'self'; connect-src 'self'; "
                    "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*; "
                    "base-uri 'none'; form-action 'none'",
                ),
            ):
                self.send_header(name, value)
            if download:
                self.send_header("Content-Disposition", f'attachment; filename="{download}"')
            self.end_headers()
            self.wfile.write(body)

        def allowed(self) -> bool:
            origin = f"http://127.0.0.1:{cast(ThreadingHTTPServer, self.server).server_port}"
            if (
                self.headers.get("Host") != origin.removeprefix("http://")
                or self.headers.get("Origin", origin) != origin
                or self.headers.get("Sec-Fetch-Site", "none") not in {"none", "same-origin"}
            ):
                self.reply(
                    403, canonical(dict(error="loopback same-origin required")), "application/json"
                )
                return False
            return True

        def do_GET(self) -> None:
            if not self.allowed():
                return
            path = unquote(urlsplit(self.path).path)
            try:
                app.check()
                if path == "/" or path in {
                    f"{prefix}/index.{lang}.html"
                    for prefix in ("", "/simulation", "/exposures", "/recovery")
                    for lang in ("zh", "en")
                }:
                    body = (
                        wrapped_recovery("HTML") if path.startswith("/recovery/") else assets.HTML
                    )
                    self.reply(200, body.encode("utf-8"), "text/html; charset=utf-8")
                elif path in {"/app.js", "/app.css", "/recovery/app.js", "/recovery/app.css"}:
                    kind = "JS" if path.endswith("js") else "CSS"
                    body = (
                        wrapped_recovery(kind)
                        if path.startswith("/recovery/")
                        else getattr(assets, kind)
                    )
                    mime = "text/javascript" if kind == "JS" else "text/css"
                    self.reply(200, body.encode("utf-8"), mime + "; charset=utf-8")
                elif path == "/api/overview":
                    self.reply(200, canonical(app.metadata()), "application/json")
                elif path.startswith("/api/simulation/"):
                    self.reply(
                        200,
                        canonical(app.simulation(path.removeprefix("/api/simulation/"))),
                        "application/json",
                    )
                elif path == "/api/recovery/catalog":
                    self.reply(200, canonical(app.results.catalog()), "application/json")
                elif path.startswith("/api/recovery/observations/"):
                    self.reply(
                        200,
                        canonical(
                            app.results.view(path.removeprefix("/api/recovery/observations/"))
                        ),
                        "application/json",
                    )
                elif path.startswith("/recovery/download/"):
                    name = path.removeprefix("/recovery/download/")
                    if name not in RESULT_DOWNLOADS:
                        raise ValueError("allowlisted saved artifact required")
                    artifact_body = app.results.artifact_bytes(name)
                    self.reply(
                        200,
                        artifact_body,
                        mimetypes.guess_type(name)[0] or "application/octet-stream",
                        name,
                    )
                else:
                    self.reply(
                        404, canonical(dict(error="unknown read-only route")), "application/json"
                    )
            except (ValueError, OSError, KeyError, TypeError, IndexError) as error:
                self.reply(
                    409,
                    canonical(dict(status="failed_source_or_artifact", error=str(error))),
                    "application/json",
                )

        def do_POST(self) -> None:
            if self.allowed():
                self.reply(
                    405,
                    canonical(dict(error="read-only demo; no execution routes")),
                    "application/json",
                )
                self.close_connection = True

        do_PUT = do_POST
        do_PATCH = do_POST
        do_DELETE = do_POST

    class OwnedServer(ThreadingHTTPServer):
        allow_reuse_address = False
        allow_reuse_port = False

        def server_bind(self) -> None:
            exclusive_bind(self)

    return OwnedServer(("127.0.0.1", port), Handler)
