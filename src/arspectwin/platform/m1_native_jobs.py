"""Explicit, durable native saved-job predictions; browsing never evaluates models."""

from __future__ import annotations

import hmac
import json
import mimetypes
import re
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from typing import Any, Literal
from urllib.parse import urlsplit
from uuid import uuid4

import yaml
from pydantic import Field

from arspectwin.atomic_io import replace_with_retry
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, digest, merge_sources, pin, read_json
from arspectwin.learn.m1_native_job_bridge import NativeJobBridge
from arspectwin.platform import m1_native_jobs_assets as assets
from arspectwin.platform.m1_http import read_request_body
from arspectwin.platform.m1_portal import PlatformRegistry, create_hub_server, inventory
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_instrument_job as jobs

DOWNLOADS = (
    "predictions-SI.csv",
    "predictions.json",
    "observation-index.json",
    "features.npz",
    "bridge.manifest.json",
    "bridge.inputs.json",
    "bridge.state.json",
    "bridge.zh.md",
    "bridge.en.md",
)


def atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    temporary.write_bytes(canonical(value))
    replace_with_retry(temporary, path)


def now() -> str:
    return datetime.now(UTC).isoformat()


class NativeBrowserConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    browser_id: str = Field(min_length=1)
    bridge_config: Path
    job_roots: list[Path] = Field(min_length=1)
    max_jobs_per_request: int = Field(default=8, ge=1, le=16)


class NativeRunRequest(StrictModel):
    request_key: str = Field(pattern=r"^[A-Za-z0-9_-]{3,96}$")
    job_keys: list[str] = Field(min_length=1, max_length=16)
    model_ids: list[str] | None = Field(default=None, min_length=1, max_length=6)


class NativeJobBrowser:
    def __init__(self, config_path: str | Path):
        self.path = Path(config_path).resolve()
        cfg = NativeBrowserConfig.model_validate(yaml.safe_load(self.path.read_text("utf-8")))
        self.config = cfg.model_copy(
            update={
                "bridge_config": (self.path.parent / cfg.bridge_config).resolve(),
                "job_roots": [(self.path.parent / p).resolve() for p in cfg.job_roots],
            }
        )
        if len(set(self.config.job_roots)) != len(self.config.job_roots):
            raise ValueError("duplicate native job roots")
        self.bridge = NativeJobBridge(self.config.bridge_config)
        self.sources = merge_sources(
            [*self.bridge.sources, pin(self.path), pin(Path(__file__)), pin(Path(assets.__file__))]
        )
        self.check()
        self.output: Path | None = None
        self.executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="arspec-native-prediction"
        )
        self.lock = RLock()
        self.futures: dict[str, Future[Any]] = {}
        self.requests: dict[str, tuple[str, str]] = {}
        self.closed = False

    def check(self) -> None:
        check_sources(self.sources)

    def reserve(self, directory: Path) -> None:
        root = directory.resolve()
        workspace = Path(__file__).resolve().parents[3]
        protected = [
            self.bridge.predictors.root,
            *self.config.job_roots,
            *(
                workspace / name
                for name in ("src", "tests", "configs", "workflows", "data", "docs")
            ),
        ]
        if self.output is not None or any(
            root.is_relative_to(p) or p.is_relative_to(root) for p in protected
        ):
            raise ValueError("new independent native browser output required")
        self.check()
        (root / "runs").mkdir(parents=True, exist_ok=False)
        self.output = root
        atomic_json(
            root / "browser.inputs.json",
            dict(
                schema_version="1.0.0",
                method="explicit_native_job_prediction_browser",
                source_bindings=self.sources,
                startup_prediction_requested=False,
                job_roots=[str(p) for p in self.config.job_roots],
                model_ids=self.bridge.predictors.arm_ids,
            ),
        )
        for name, value in (
            ("index.html", assets.HTML),
            ("app.js", assets.JS),
            ("app.css", assets.CSS),
        ):
            (root / name).write_text(value, encoding="utf-8")

    @property
    def busy(self) -> bool:
        with self.lock:
            return any(not f.done() for f in self.futures.values())

    def catalog(self) -> dict[str, Any]:
        self.check()
        records = []
        for parent in self.config.job_roots:
            if not parent.exists():
                continue
            if parent.is_symlink() or not parent.is_dir():
                raise ValueError("unsafe native job root")
            for path in sorted(parent.iterdir()):
                if not path.is_dir() or path.is_symlink() or path.name == "requests":
                    continue
                record: dict[str, Any] = dict(
                    job_key=digest(str(path.resolve()))[7:31],
                    job_id=path.name,
                    status="failed_catalog",
                    available=False,
                    profile_id=None,
                    sample_count=None,
                    error=None,
                )
                try:
                    state = read_json(path / "job.state.json")
                    available = (
                        state.get("method") == jobs.METHOD
                        and state.get("status") == "completed"
                        and (path / "job.inputs.manifest.json").is_file()
                    )
                    record.update(status=state.get("status", "unknown"), available=available)
                    manifest_path = path / "outputs/m1-operating-sweep.manifest.json"
                    if available and manifest_path.exists():
                        payload = read_json(manifest_path)
                        if state["result"]["manifest_sha256"] != pin(manifest_path)["sha256"]:
                            raise ValueError("job summary manifest hash mismatch")
                        profile = payload["instrument_profile"]["profile_id"]
                        record.update(profile_id=profile, sample_count=payload["sample_count"])
                        if profile not in self.bridge.predictors.cohort["nominal_profiles"]:
                            record.update(available=False, error="profile_outside_latest_models")
                    elif not available:
                        record["error"] = "not_a_completed_latest_instrument_candidate"
                except (ValueError, OSError, KeyError, TypeError) as error:
                    record.update(status="failed_catalog", available=False, error=str(error))
                records.append(record)
        self.check()
        return dict(
            browser_id=self.config.browser_id,
            jobs=records,
            model_ids=self.bridge.predictors.arm_ids,
            busy=self.busy,
            full_job_admission_performed=False,
            prediction_evaluation_count=0,
        )

    def candidates(self) -> dict[str, Path]:
        return {
            digest(str(p.resolve()))[7:31]: p.resolve()
            for parent in self.config.job_roots
            if parent.is_dir()
            for p in parent.iterdir()
            if p.is_dir() and not p.is_symlink() and p.name != "requests"
        }

    def directory(self, run_id: str) -> Path:
        if self.output is None or not re.fullmatch(r"[0-9a-f]{32}", run_id):
            raise ValueError("registered run ID required")
        root = self.output / "runs" / run_id
        if root.is_symlink() or not root.is_dir():
            raise ValueError("unknown native prediction run")
        return root

    def state(self, run_id: str) -> dict[str, Any]:
        return read_json(self.directory(run_id) / "run.state.json")

    def runs(self) -> list[dict[str, Any]]:
        if self.output is None:
            return []
        return [self.state(p.name) for p in sorted((self.output / "runs").iterdir()) if p.is_dir()]

    def submit(self, request: NativeRunRequest) -> dict[str, Any]:
        fingerprint = digest(request.model_dump())
        with self.lock:
            if self.output is None or self.closed:
                raise ValueError("native browser not accepting requests")
            if request.request_key in self.requests:
                previous, run_id = self.requests[request.request_key]
                if previous != fingerprint:
                    raise ValueError("idempotency key payload conflict")
                return self.state(run_id)
            if self.busy:
                raise ValueError("one native prediction run is already active")
            if len(request.job_keys) > self.config.max_jobs_per_request or len(
                set(request.job_keys)
            ) != len(request.job_keys):
                raise ValueError("bounded unique job selection required")
            model_ids = request.model_ids or list(self.bridge.predictors.arm_ids)
            if len(set(model_ids)) != len(model_ids) or any(
                m not in self.bridge.predictors.arm_ids for m in model_ids
            ):
                raise ValueError("unique frozen model IDs required")
            catalog = {r["job_key"]: r for r in self.catalog()["jobs"]}
            if any(k not in catalog or not catalog[k]["available"] for k in request.job_keys):
                raise ValueError("selected jobs are not admitted catalog candidates")
            candidates = self.candidates()
            paths = [candidates[k] for k in request.job_keys]
            sources = merge_sources(
                [
                    *self.sources,
                    *(
                        pin(p / name)
                        for p in paths
                        for name in ("job.state.json", "job.inputs.manifest.json")
                    ),
                ]
            )
            check_sources(sources)
            run_id = uuid4().hex
            root = self.output / "runs" / run_id
            root.mkdir(exist_ok=False)
            atomic_json(
                root / "request.json",
                dict(
                    request=request.model_dump(),
                    request_sha256=fingerprint,
                    source_bindings=sources,
                    selected_job_directories=[str(p) for p in paths],
                    model_ids=model_ids,
                    created_utc=now(),
                    auto_retry=False,
                ),
            )
            state = dict(
                run_id=run_id,
                request_key=request.request_key,
                status="queued",
                created_utc=now(),
                counts=None,
                error=None,
                request_sha256=pin(root / "request.json")["sha256"],
                bridge_manifest_sha256=None,
            )
            atomic_json(root / "run.state.json", state)
            self.requests[request.request_key] = fingerprint, run_id
            self.futures[run_id] = self.executor.submit(
                self._run, run_id, paths, model_ids, sources
            )
            return state

    def _run(
        self, run_id: str, paths: list[Path], model_ids: list[str], sources: list[dict[str, Any]]
    ) -> None:
        root = self.directory(run_id)
        state = self.state(run_id)
        try:
            state.update(status="running", started_utc=now())
            atomic_json(root / "run.state.json", state)
            check_sources(sources)
            result = self.bridge.run(paths, root / "bridge", model_ids)
            state.update(
                status=result["status"],
                counts=result.get("counts"),
                bridge_manifest_sha256=pin(root / "bridge/bridge.manifest.json")["sha256"],
            )
            check_sources(sources)
        except BaseException as error:
            state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        finally:
            state["finished_utc"] = now()
            atomic_json(root / "run.state.json", state)

    def view(self, run_id: str) -> dict[str, Any]:
        self.check()
        root, state = self.directory(run_id), self.state(run_id)
        request = read_json(root / "request.json")
        if pin(root / "request.json")["sha256"] != state["request_sha256"]:
            raise ValueError("run request hash mismatch")
        check_sources(request["source_bindings"])
        bridge = root / "bridge"
        verified = False
        if state["bridge_manifest_sha256"] is not None:
            if pin(bridge / "bridge.manifest.json")["sha256"] != state["bridge_manifest_sha256"]:
                raise ValueError("bridge result manifest hash mismatch")
            manifest = read_json(bridge / "bridge.manifest.json")
            check_sources(manifest["source_bindings"])
            inventory(bridge.resolve(), manifest)
            verified = True
        result = dict(
            state=state, predictions=[], observations=[], downloads=[], verified_outputs=verified
        )
        if state["status"] not in {"queued", "running"}:
            for key, name in (
                ("predictions", "predictions.json"),
                ("observations", "observation-index.json"),
            ):
                if (bridge / name).exists():
                    result[key] = read_json(bridge / name)["records"]
            if verified:
                result["downloads"] = [name for name in DOWNLOADS if (bridge / name).is_file()]
        self.check()
        return result

    def artifact(self, run_id: str, name: str) -> Path:
        if name not in DOWNLOADS or name not in self.view(run_id)["downloads"]:
            raise ValueError("unregistered or unverified result artifact")
        return self.directory(run_id) / "bridge" / name

    def close(self) -> None:
        with self.lock:
            if self.busy:
                raise ValueError("native prediction is active; finish before closing")
            self.closed = True
        self.executor.shutdown(wait=True, cancel_futures=False)


def create_native_hub(
    registry: PlatformRegistry,
    app: NativeJobBrowser,
    *,
    port: int,
    stop_callback: Any,
    stop_token: str,
    native_token: str,
) -> Any:
    server = create_hub_server(
        registry, port=port, stop_callback=stop_callback, stop_token=stop_token
    )
    base: Any = server.RequestHandlerClass

    class Handler(base):  # type: ignore[misc]
        def native_allowed(self, mutation: bool = False) -> bool:
            host = f"127.0.0.1:{self.server.server_port}"
            origin = "http://" + host
            allowed = (
                self.headers.get("Host") == host
                and self.headers.get("Sec-Fetch-Site", "none") in {"none", "same-origin"}
                and self.headers.get("Origin", origin) == origin
            )
            if mutation:
                allowed = (
                    allowed
                    and self.headers.get("Origin") == origin
                    and hmac.compare_digest(self.headers.get("X-ArSpec-Native", ""), native_token)
                )
            if not allowed:
                self.reply(
                    403,
                    canonical(dict(error="local origin/capability required")),
                    "application/json",
                )
            return allowed

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if not (
                path.startswith(("/native/", "/api/native/"))
                or path
                in {"/", "/index.html", "/index.zh.html", "/index.en.html", "/app.js", "/app.css"}
            ):
                super().do_GET()
                return
            if not self.native_allowed():
                return
            try:
                app.check()
                if path in {"/", "/index.html", "/index.zh.html", "/index.en.html"}:
                    registry.check()
                    self.reply(200, assets.HUB_HTML.encode(), "text/html; charset=utf-8")
                elif path == "/app.js":
                    self.reply(200, assets.HUB_JS.encode(), "text/javascript; charset=utf-8")
                elif path == "/app.css":
                    self.reply(200, assets.HUB_CSS.encode(), "text/css; charset=utf-8")
                elif path in {"/native/index.zh.html", "/native/index.en.html"}:
                    self.reply(200, assets.HTML.encode(), "text/html; charset=utf-8")
                elif path in {"/native/app.js", "/native/app.css"}:
                    self.reply(
                        200,
                        (assets.JS if path.endswith("js") else assets.CSS).encode(),
                        "text/javascript; charset=utf-8"
                        if path.endswith("js")
                        else "text/css; charset=utf-8",
                    )
                elif path == "/api/native/catalog":
                    self.reply(
                        200,
                        canonical(dict(app.catalog(), capability=native_token)),
                        "application/json",
                    )
                elif path == "/api/native/runs":
                    self.reply(200, canonical(dict(runs=app.runs())), "application/json")
                elif path.startswith("/api/native/runs/"):
                    self.reply(
                        200,
                        canonical(app.view(path.removeprefix("/api/native/runs/"))),
                        "application/json",
                    )
                elif path.startswith("/native/download/"):
                    parts = path.removeprefix("/native/download/").split("/")
                    if len(parts) != 2:
                        raise ValueError("bounded download path required")
                    artifact = app.artifact(*parts)
                    self.reply(
                        200,
                        artifact.read_bytes(),
                        mimetypes.guess_type(artifact.name)[0] or "application/octet-stream",
                    )
                else:
                    self.reply(
                        404, canonical(dict(error="unknown native route")), "application/json"
                    )
            except (ValueError, OSError, KeyError) as error:
                self.reply(
                    409,
                    canonical(dict(status="failed_source_or_artifact", error=str(error))),
                    "application/json",
                )

        def do_POST(self) -> None:
            if urlsplit(self.path).path != "/api/native/runs":
                super().do_POST()
                return
            if not self.native_allowed(mutation=True):
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if (
                    self.headers.get("Content-Type") != "application/json"
                    or not 0 < length <= 16384
                ):
                    raise ValueError("bounded JSON request required")
                request = NativeRunRequest.model_validate(
                    json.loads(read_request_body(self, length))
                )
                self.reply(202, canonical(app.submit(request)), "application/json")
            except (ValueError, OSError, KeyError) as error:
                self.reply(
                    409,
                    canonical(dict(status="submission_rejected", error=str(error))),
                    "application/json",
                )

    server.RequestHandlerClass = Handler
    return server
