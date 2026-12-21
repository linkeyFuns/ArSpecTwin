"""Independent loopback UI for prepared exposure jobs; GET never runs science."""

from __future__ import annotations

import hmac
import json
import mimetypes
from concurrent.futures import Future, ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from secrets import token_urlsafe
from threading import RLock
from typing import Any, Literal, cast
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import numpy as np
import yaml
from pydantic import Field

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, digest, merge_sources, pin, read_json
from arspectwin.platform import m1_exposure_browser_assets as assets
from arspectwin.platform.m1_http import discard_request_body, read_request_body
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m1_sockets import exclusive_bind
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_planned_exposure_job as jobs

DOWNLOADS = (
    "observations/observations.npz",
    "observations/observations.manifest.json",
    "expected-counts.npz",
    "exposure-job.manifest.json",
    "draws.csv",
    "exposure-spectrum.png",
    "exposure-spectrum.svg",
    "exposure-job.zh.md",
    "exposure-job.en.md",
)


class ExposureBrowserConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    browser_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    bundle_directory: Path
    bundle_manifest_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


class ExposureRunRequest(StrictModel):
    request_key: str = Field(pattern=r"^[A-Za-z0-9_-]{3,96}$")
    job_key: str = Field(pattern=r"^row-[0-9]{3}$")


def no_links(path: Path) -> None:
    if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
        raise ValueError("symlink/junction paths unsupported")


class ExposureBrowser:
    def __init__(self, config_path: str | Path):
        path = Path(config_path).absolute()
        no_links(path)
        self.path = path.resolve()
        cfg = ExposureBrowserConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
        root = path.parent / cfg.bundle_directory
        no_links(root)
        self.root = root.resolve()
        manifest = self.root / "exposure-jobs.manifest.json"
        if pin(manifest)["sha256"] != cfg.bundle_manifest_sha256:
            raise ValueError("bundle manifest hash mismatch")
        self.config = cfg
        self.bundle = read_json(manifest)
        if (
            self.bundle["schema_version"] != "1.0.0"
            or self.bundle["status"] not in {"prepared", "prepared_with_retained_blocks"}
            or self.bundle["automatic_execution"] is not False
            or self.bundle["prepared_row_count"] != self.bundle["requested_plan_count"]
        ):
            raise ValueError("complete non-automatic bundle required")
        parent_cfg = self.bundle["config"]
        self.plan = jobs.load_bound_plan(
            Path(parent_cfg["plan_directory"]), parent_cfg["plan_manifest_sha256"]
        )
        if (
            len(self.plan["rows"]) != len(self.bundle["rows"])
            or not 1 <= len(self.plan["rows"]) <= 512
        ):
            raise ValueError("bundle/plan row identity mismatch")
        sources = [
            *self.plan["source_bindings"],
            *self.plan["outputs"],
            pin(Path(parent_cfg["plan_directory"]) / "exposure-plan.manifest.json"),
            self.bundle["config_origin"],
            *self.bundle["immutable_request_files"],
            pin(manifest),
            pin(path),
            pin(Path(__file__)),
            pin(Path(assets.__file__)),
            pin(Path(__file__).resolve().parents[3] / "workflows/serve_exposure_browser.py"),
        ]
        self.directories: dict[str, Path] = {}
        for i, row in enumerate(self.bundle["rows"]):
            parent = self.plan["rows"][i]
            key = f"row-{i:03d}"
            if row["plan_row_index"] != i or any(
                row[k] != parent[k] for k in ("policy_id", "point_index", "mean_index")
            ):
                raise ValueError("bundle row identity mismatch")
            if row["status"] == "queued":
                directory, request = (
                    self.root / "jobs" / key,
                    self.root / "requests" / (key + ".json"),
                )
                no_links(directory)
                no_links(request)
                if (
                    Path(row["job_directory"]) != directory
                    or Path(row["request_file"]) != request
                    or parent["status"] != "ready"
                ):
                    raise ValueError("job/request directory identity mismatch")
                state = jobs.inspect_planned_exposure_job(directory)
                resolved = read_json(directory / "request.resolved.json")
                if (
                    resolved["plan_row_index"] != i
                    or resolved["job_id"] != state["job_id"]
                    or resolved["exposure_s"] != parent["plan"]["selected_exposure_s"]
                    or resolved["plan_directory"] != parent_cfg["plan_directory"]
                    or resolved["plan_manifest_sha256"] != parent_cfg["plan_manifest_sha256"]
                    or resolved["source_exposure_directory"]
                    != parent_cfg["source_exposure_directory"]
                    or pin(directory / "request.yaml")["sha256"] != pin(request)["sha256"]
                ):
                    raise ValueError("job/plan identity mismatch")
                spec = read_json(directory / "job.inputs.manifest.json")
                sources.extend(spec["source_bindings"])
                sources.extend(
                    pin(directory / p) for p in (*jobs.SNAPSHOTS, "job.inputs.manifest.json")
                )
                self.directories[key] = directory
            elif row["status"] not in {"plan_blocked", "submit_failed"}:
                raise ValueError("unsupported bundle row status")
        self.sources = merge_sources(sources)
        self.check()
        self.output: Path | None = None
        self.lock = RLock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="arspec-exposure")
        self.futures: dict[str, Future[None]] = {}
        self.requests: dict[str, tuple[str, str]] = {}
        self.claimed: set[str] = set()
        self.closed = False

    def check(self) -> None:
        check_sources(self.sources)
        for path in self.directories.values():
            no_links(path)
            for name in (*jobs.SNAPSHOTS, "job.inputs.manifest.json", "job.state.json"):
                no_links(path / name)

    def reserve(self, directory: str | Path) -> None:
        if self.output is not None:
            raise ValueError("session already reserved")
        raw = Path(directory).absolute()
        no_links(raw)
        root = raw.resolve()
        jobs.safe_output(
            root,
            [
                self.root,
                Path(self.bundle["config"]["plan_directory"]),
                Path(self.bundle["config"]["source_exposure_directory"]),
            ],
        )
        self.check()
        (root / "runs").mkdir(parents=True, exist_ok=False)
        self.output = root
        atomic_json(
            root / "browser.inputs.json",
            dict(
                schema_version="1.0.0",
                method="explicit_plan_bound_exposure_browser",
                source_bindings=self.sources,
                startup_execution_requested=False,
                bundle_manifest_is_preparation_snapshot=True,
                child_states_are_live_not_frozen=True,
                automatic_retry=False,
                automatic_resume=False,
            ),
        )

    @property
    def busy(self) -> bool:
        with self.lock:
            return any(not f.done() for f in self.futures.values())

    def _record(self, key: str) -> dict[str, Any]:
        valid = {f"row-{i:03d}": i for i in range(len(self.bundle["rows"]))}
        if key not in valid:
            raise ValueError("registered planning row required")
        i = valid[key]
        row, plan = self.bundle["rows"][i], self.plan["rows"][i]
        record = dict(
            job_key=key,
            plan_row_index=i,
            point_index=row["point_index"],
            policy_id=row["policy_id"],
            policy=next(
                p["policy"]
                for p in self.plan["config"]["policies"]
                if p["policy_id"] == row["policy_id"]
            ),
            plan=plan["plan"],
            plan_status=plan["status"],
            preparation_status=row["status"],
            status=row["status"],
            can_run=False,
            error=row["error"],
            sample_statuses=[],
            counters=None,
            summary=None,
        )
        if key in self.directories:
            try:
                state = jobs.inspect_planned_exposure_job(self.directories[key])
                record.update(
                    status=state["status"],
                    error=state["error"],
                    sample_statuses=state["sample_statuses"],
                    counters=state["counters"],
                    summary=state["result"],
                    can_run=state["status"] == "queued"
                    and key not in self.claimed
                    and not (self.directories[key] / "runner.claim.json").exists()
                    and not self.busy,
                )
            except (ValueError, OSError, KeyError, TypeError) as error:
                record.update(
                    status="failed_catalog",
                    error=dict(type=type(error).__name__, message=str(error)),
                )
        return record

    def catalog(self) -> dict[str, Any]:
        self.check()
        with self.lock:
            result = dict(
                browser_id=self.config.browser_id,
                rows=[self._record(f"row-{i:03d}") for i in range(len(self.bundle["rows"]))],
                runs=self.runs(),
                busy=self.busy,
                automatic_execution=False,
                display_only_native_pixel_lines=True,
            )
        self.check()
        return result

    def runs(self) -> list[dict[str, Any]]:
        with self.lock:
            if self.output is None:
                return []
            result = []
            for _, run_id in list(self.requests.values()):
                root = self.output / "runs" / run_id
                no_links(root)
                state = read_json(root / "run.state.json")
                if (
                    state["content_sha256"]
                    != digest({k: v for k, v in state.items() if k != "content_sha256"})
                    or state["request_sha256"] != pin(root / "request.json")["sha256"]
                ):
                    raise ValueError("browser run request/state hash mismatch")
                result.append(state)
            return result

    def _write_run(self, root: Path, state: dict[str, Any]) -> None:
        with self.lock:
            state["content_sha256"] = digest(
                {k: v for k, v in state.items() if k != "content_sha256"}
            )
            atomic_json(root / "run.state.json", state)

    def submit(self, request: ExposureRunRequest) -> dict[str, Any]:
        fingerprint = digest(request.model_dump())
        with self.lock:
            if self.output is None or self.closed:
                raise ValueError("browser not accepting runs")
            if request.request_key in self.requests:
                old, run_id = self.requests[request.request_key]
                if fingerprint != old:
                    raise ValueError("idempotency key payload conflict")
                return next(r for r in self.runs() if r["run_id"] == run_id)
            self.check()
            if not self._record(request.job_key)["can_run"]:
                raise ValueError("only an unclaimed queued registered task can run")
            run_id = uuid4().hex
            root = self.output / "runs" / run_id
            root.mkdir(exist_ok=False)
            atomic_json(
                root / "request.json",
                dict(
                    request=request.model_dump(),
                    fingerprint=fingerprint,
                    created_utc=now(),
                    automatic_retry=False,
                    automatic_resume=False,
                ),
            )
            state = dict(
                run_id=run_id,
                request_key=request.request_key,
                job_key=request.job_key,
                status="queued",
                created_utc=now(),
                error=None,
                counters=None,
                request_sha256=pin(root / "request.json")["sha256"],
            )
            self._write_run(root, state)
            self.requests[request.request_key] = fingerprint, run_id
            self.claimed.add(request.job_key)
            self.futures[run_id] = self.executor.submit(
                self._run, root, request.job_key, state.copy()
            )
            return state

    def _run(self, root: Path, key: str, state: dict[str, Any]) -> None:
        try:
            with self.lock:
                state.update(status="running", started_utc=now())
                self._write_run(root, state)
            self.check()
            result = jobs.run_planned_exposure_job(self.directories[key])
            if result.get("status") not in {"completed", "failed"}:
                raise ValueError("runner did not return a terminal state")
            with self.lock:
                state.update(
                    status=result["status"], error=result["error"], counters=result["counters"]
                )
        except BaseException as error:
            with self.lock:
                state.update(
                    status="failed", error=dict(type=type(error).__name__, message=str(error))
                )
        finally:
            with self.lock:
                state["finished_utc"] = now()
                self._write_run(root, state)

    def view(self, key: str) -> dict[str, Any]:
        self.check()
        record = self._record(key)
        result = dict(
            record,
            wavelength_m=[],
            traces=[],
            downloads=[],
            plot_bounds_m=None,
            focus_bounds_m=None,
            wavelength_medium=None,
        )
        if key in self.directories and record["status"] in {"completed", "failed"}:
            root = self.directories[key]
            state = jobs.inspect_planned_exposure_job(root)
            available = {r["path"] for r in state["artifacts"]}
            result["downloads"] = [p for p in DOWNLOADS if "outputs/" + p in available]
            if record["status"] == "completed":
                request = read_json(root / "request.resolved.json")
                no_links(root / "outputs/observations/observations.manifest.json")
                no_links(root / "outputs/observations/observations.npz")
                packet = read_json(root / "outputs/observations/observations.manifest.json")
                with np.load(
                    root / "outputs/observations/observations.npz", allow_pickle=False
                ) as data:
                    x = data["pixel_centers_m"]
                    lo, hi = request["plot_wavelength_bounds_m"]
                    mask = (x >= lo) & (x <= hi)
                    result["wavelength_m"] = x[mask].tolist()
                    result["traces"] = [
                        dict(
                            slot,
                            counts=[float(v) if np.isfinite(v) else None for v in counts[mask]],
                        )
                        for slot, counts in zip(
                            state["sample_statuses"], data["observed_counts"], strict=True
                        )
                    ]
                result.update(
                    plot_bounds_m=request["plot_wavelength_bounds_m"],
                    focus_bounds_m=request["focus_wavelength_bounds_m"],
                    wavelength_medium=packet["wavelength_medium"],
                )
        self.check()
        return result

    def artifact(self, key: str, name: str) -> Path:
        if name not in DOWNLOADS or name not in self.view(key)["downloads"]:
            raise ValueError("verified terminal allowlisted artifact required")
        root = self.directories[key]
        path = root / "outputs" / name
        no_links(path)
        state = jobs.inspect_planned_exposure_job(root)
        expected = next(r for r in state["artifacts"] if r["path"] == "outputs/" + name)
        if pin(path)["sha256"] != expected["sha256"]:
            raise ValueError("download hash mismatch")
        return path

    def close(self) -> None:
        with self.lock:
            self.closed = True
        self.executor.shutdown(wait=True, cancel_futures=False)


def create_server(app: ExposureBrowser, *, port: int = 0) -> ThreadingHTTPServer:
    token = token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def reply(self, code: int, body: bytes, content_type: str) -> None:
            if code >= 400:
                discard_request_body(self)
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self'; connect-src 'self'; "
                "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*; "
                "base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def allowed(self, mutation: bool = False) -> bool:
            origin = f"http://127.0.0.1:{cast(ThreadingHTTPServer, self.server).server_port}"
            allowed = (
                self.headers.get("Host") == origin.removeprefix("http://")
                and self.headers.get("Sec-Fetch-Site", "none") in {"none", "same-origin"}
                and self.headers.get("Origin", origin) == origin
            )
            if mutation:
                allowed = (
                    allowed
                    and self.headers.get("Origin") == origin
                    and hmac.compare_digest(self.headers.get("X-ArSpec-Exposure", ""), token)
                )
            if not allowed:
                self.reply(
                    403,
                    canonical(dict(error="loopback origin/capability required")),
                    "application/json",
                )
            return allowed

        def do_GET(self) -> None:
            if not self.allowed():
                return
            path = unquote(urlsplit(self.path).path)
            try:
                if path in {"/", "/index.zh.html", "/index.en.html", "/app.js", "/app.css"}:
                    name = (
                        "HTML"
                        if path.endswith("html") or path == "/"
                        else "JS"
                        if path.endswith("js")
                        else "CSS"
                    )
                    mime = (
                        "text/html"
                        if name == "HTML"
                        else "text/javascript"
                        if name == "JS"
                        else "text/css"
                    )
                    self.reply(200, getattr(assets, name).encode("utf-8"), mime + "; charset=utf-8")
                elif path == "/api/catalog":
                    self.reply(
                        200, canonical(dict(app.catalog(), capability=token)), "application/json"
                    )
                elif path.startswith("/api/jobs/"):
                    self.reply(
                        200,
                        canonical(app.view(path.removeprefix("/api/jobs/"))),
                        "application/json",
                    )
                elif path.startswith("/download/"):
                    key, separator, name = path.removeprefix("/download/").partition("/")
                    if not separator:
                        raise ValueError("bounded download route required")
                    artifact = app.artifact(key, name)
                    self.reply(
                        200,
                        artifact.read_bytes(),
                        mimetypes.guess_type(artifact.name)[0] or "application/octet-stream",
                    )
                else:
                    self.reply(404, canonical(dict(error="unknown route")), "application/json")
            except (ValueError, OSError, KeyError, TypeError) as error:
                self.reply(
                    409,
                    canonical(dict(status="failed_source_or_artifact", error=str(error))),
                    "application/json",
                )

        def do_POST(self) -> None:
            if not self.allowed(mutation=True):
                return
            if urlsplit(self.path).path != "/api/runs":
                self.reply(404, canonical(dict(error="unknown mutation route")), "application/json")
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if (
                    self.headers.get("Transfer-Encoding")
                    or self.headers.get("Content-Type") != "application/json"
                    or not 0 < length <= 2048
                ):
                    raise ValueError("bounded non-chunked JSON body required")
                request = ExposureRunRequest.model_validate(
                    json.loads(read_request_body(self, length))
                )
                self.reply(202, canonical(app.submit(request)), "application/json")
            except (ValueError, OSError, KeyError, TypeError) as error:
                self.reply(
                    409,
                    canonical(dict(status="submission_rejected", error=str(error))),
                    "application/json",
                )

    class OwnedServer(ThreadingHTTPServer):
        allow_reuse_address = False
        allow_reuse_port = False

        def server_bind(self) -> None:
            exclusive_bind(self)

    return OwnedServer(("127.0.0.1", port), Handler)
