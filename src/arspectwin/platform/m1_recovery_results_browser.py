"""Independent loopback saved-atlas viewer; no execution, sampling or optimizer routes."""

from __future__ import annotations

import hashlib
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal, cast
from urllib.parse import unquote, urlsplit

import numpy as np
import yaml
from pydantic import Field

from arspectwin.infer import m1_planned_exposure_atlas as atlas
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin, read_json
from arspectwin.platform import m1_recovery_results_browser_assets as assets
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_sockets import exclusive_bind
from arspectwin.schemas import StrictModel

DOWNLOADS = (
    atlas.MANIFEST,
    atlas.ARRAYS,
    "parameters-SI.csv",
    "attempts.csv",
    "paired-costs.csv",
    "three-point-native-fits.png",
    "three-point-native-fits.svg",
    "three-point-recovery.png",
    "three-point-recovery.svg",
    "planned-atlas.zh.md",
    "planned-atlas.en.md",
    "render-receipt.json",
)


class ResultsBrowserConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    browser_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    atlas_directory: Path
    atlas_manifest_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


def _safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe(v) for v in value]
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


class ResultsBrowser:
    def __init__(self, config_path: str | Path):
        path = Path(config_path).absolute()
        no_links(path)
        cfg = ResultsBrowserConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
        root = path.parent / cfg.atlas_directory
        no_links(root)
        self.root = root.resolve()
        if pin(self.root / atlas.MANIFEST)["sha256"] != cfg.atlas_manifest_sha256:
            raise ValueError("atlas manifest hash mismatch")
        state = atlas.inspect_atlas(self.root)
        self.manifest = read_json(self.root / atlas.MANIFEST)
        if state["status"] not in {"completed", "completed_with_retained_blocks_or_limits"} or (
            self.manifest["status"] != state["status"]
            or self.manifest["method"] != "read_only_disjoint_saved_planned_exposure_atlas"
        ):
            raise ValueError("verified terminal saved atlas required")
        self.config = cfg
        self.files = [pin(p) for p in sorted(self.root.rglob("*")) if p.is_file()]
        self.sources = merge_sources(
            [
                *self.manifest["source_bindings"],
                *self.files,
                pin(path),
                pin(Path(__file__)),
                pin(Path(assets.__file__)),
                pin(Path(__file__).resolve().parents[3] / "workflows/serve_recovery_results.py"),
            ]
        )
        self.observations = {f"obs-{i:03d}": o for i, o in enumerate(self.manifest["observations"])}
        if not 1 <= len(self.observations) <= 64 or any(
            o["observation_index"] != i for i, o in enumerate(self.observations.values())
        ):
            raise ValueError("bounded sequential saved observation indices required")
        media = set()
        for run in self.manifest["source_runs"]:
            source = Path(run["directory"]) / "observations/observations.manifest.json"
            if str(source.resolve()) not in {p["path"] for p in self.sources}:
                raise ValueError("bound source observation metadata required")
            no_links(source)
            medium = read_json(source)["wavelength_medium"]
            if medium not in {"air", "vacuum"}:
                raise ValueError("explicit wavelength medium required")
            media.add(medium)
        if len(media) != 1:
            raise ValueError("one common source wavelength medium required")
        self.medium = next(iter(media))
        self.check()

    def check(self) -> None:
        no_links(self.root)
        for record in self.sources:
            no_links(Path(record["path"]))
        check_sources(self.sources)

    def catalog(self) -> dict[str, Any]:
        self.check()
        result = dict(
            browser_id=self.config.browser_id,
            status=self.manifest["status"],
            read_only=True,
            scientific_evaluations=0,
            wavelength_medium=self.medium,
            observations=[
                dict(
                    o,
                    observation_key=k,
                    branch_statuses=[
                        dict(
                            mode=s["mode"],
                            status=s["status"],
                            endpoint_CPU_status=s["endpoint_CPU_status"],
                        )
                        for s in self.manifest["slots"]
                        if s["observation_index"] == o["observation_index"]
                    ],
                )
                for k, o in self.observations.items()
            ],
            plans=self.manifest["catalog_rows"],
            branch_status_counts=self.manifest["branch_status_counts"],
            summary=self.manifest["summary"],
            source_runs=self.manifest["source_runs"],
            CPU_passing_records=sum(
                s["endpoint_CPU_status"] == "within_tolerance" for s in self.manifest["slots"]
            ),
            downloads=[p for p in DOWNLOADS if (self.root / p).is_file()],
            confidence_interval_computed=self.manifest["confidence_interval_computed"],
            source_binding_count=len(self.sources),
        )
        self.check()
        return cast(dict[str, Any], _safe(result))

    def view(self, key: str) -> dict[str, Any]:
        if key not in self.observations:
            raise ValueError("registered observation key required")
        self.check()
        obs = self.observations[key]
        oi = obs["observation_index"]
        with np.load(self.root / atlas.ARRAYS, allow_pickle=False) as data:
            x, edges = data["pixel_centers_m"], data["pixel_edges_m"]
            y, sigma, mask = (
                data["observed_counts"][oi],
                data["sigma_counts"][oi],
                data["usable_mask"][oi],
            )
            if x.ndim != 1 or x.size > 65536 or edges.shape != (x.size + 1,):
                raise ValueError("bounded saved native geometry required")
            branches = []
            for si, slot in enumerate(self.manifest["slots"]):
                if slot["observation_index"] == oi:
                    branches.append(
                        dict(
                            slot,
                            fitted_counts=data["fitted_counts"][si].tolist(),
                            weighted_residuals=data["weighted_residuals"][si].tolist(),
                        )
                    )
            result = dict(
                observation=dict(obs, observation_key=key),
                branches=branches,
                wavelength_m=x.tolist(),
                pixel_edges_m=edges.tolist(),
                observed_counts=y.tolist(),
                sigma_counts=sigma.tolist(),
                usable_mask=mask.tolist(),
                usable_pixels=int(mask.sum()),
                fit_wavelength_bounds_m=self.manifest["common_contract"]["context"][
                    "fit_wavelength_bounds_m"
                ],
                focus_wavelength_bounds_m=[810.2e-9, 812.8e-9],
                wavelength_medium=self.medium,
                paired_cost=self.manifest["summary"]["pairs"][oi],
                read_only=True,
                confidence_interval_computed=False,
            )
        self.check()
        return cast(dict[str, Any], _safe(result))

    def artifact_bytes(self, name: str) -> bytes:
        if name not in DOWNLOADS:
            raise ValueError("allowlisted saved artifact required")
        self.check()
        path = self.root / name
        no_links(path)
        expected = next((r for r in self.files if r["path"] == str(path)), None)
        if expected is None:
            raise ValueError("artifact not bound at startup")
        body = path.read_bytes()
        if "sha256:" + hashlib.sha256(body).hexdigest() != expected["sha256"]:
            raise ValueError("download bytes hash mismatch")
        self.check()
        return body


def create_server(app: ResultsBrowser, *, port: int = 0) -> ThreadingHTTPServer:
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
                    "default-src 'self'; script-src 'self'; style-src 'self'; "
                    "img-src 'self'; connect-src 'self'; "
                    "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*; "
                    "base-uri 'none'; form-action 'none'",
                ),
            ):
                self.send_header(name, value)
            if download is not None:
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
                if path in {"/", "/index.zh.html", "/index.en.html", "/app.js", "/app.css"}:
                    name = (
                        "HTML"
                        if path == "/" or path.endswith("html")
                        else "JS"
                        if path.endswith("js")
                        else "CSS"
                    )
                    mime = {"HTML": "text/html", "JS": "text/javascript", "CSS": "text/css"}[name]
                    self.reply(200, getattr(assets, name).encode("utf-8"), mime + "; charset=utf-8")
                elif path == "/api/catalog":
                    self.reply(200, canonical(app.catalog()), "application/json")
                elif path.startswith("/api/observations/"):
                    self.reply(
                        200,
                        canonical(app.view(path.removeprefix("/api/observations/"))),
                        "application/json",
                    )
                elif path.startswith("/download/"):
                    name = path.removeprefix("/download/")
                    body = app.artifact_bytes(name)
                    self.reply(
                        200, body, mimetypes.guess_type(name)[0] or "application/octet-stream", name
                    )
                else:
                    self.reply(404, canonical(dict(error="unknown route")), "application/json")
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
                    canonical(dict(error="read-only service; no execution routes")),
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
