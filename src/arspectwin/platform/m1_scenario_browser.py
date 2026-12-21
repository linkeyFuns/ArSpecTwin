"""Explicit local task entry for the frozen scenario pipeline; no new physics."""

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
from pydantic import Field, model_validator

from arspectwin.identifiability.m1_observation_sensitivity import encode_support
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.infer.m1_velocity_noise_run import MODES
from arspectwin.infer.m1_width_law_recovery import WidthLawFitDomain
from arspectwin.learn.m1_frozen_predictor import canonical, digest, merge_sources, pin, read_json
from arspectwin.platform import m1_scenario_browser_assets as assets
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_http import discard_request_body, read_request_body
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m1_saved_comparison import DOWNLOADS as COMPARISON_DOWNLOADS
from arspectwin.platform.m1_saved_comparison import Comparison, SavedComparison
from arspectwin.platform.m1_sockets import exclusive_bind
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_scenario_pipeline as pipeline
from arspectwin.simulate.m1_planned_exposure_job import safe_output

KEY = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
HASH = r"^sha256:[0-9a-f]{64}$"
TERMINAL = {"completed", "completed_with_retained_blocks_or_limits", "failed"}
DOWNLOADS = frozenset(
    (
        pipeline.INPUTS,
        pipeline.STATE,
        pipeline.RESULT,
        pipeline.ARRAYS,
        "parameters-SI.csv",
        "attempts.csv",
        "paired-costs.csv",
        "planning.csv",
        "observations/observations.manifest.json",
        "observations/observations.npz",
        "review/index.zh.html",
        "review/index.en.html",
        "review/results.zh.md",
        "review/results.en.md",
        *(
            f"review/{name}.{suffix}"
            for name in ("native-spectra", "paired-fits", "recovery-diagnostics")
            for suffix in ("png", "svg")
        ),
    )
)


class Recipe(StrictModel):
    recipe_key: str = Field(pattern=KEY)
    config_path: Path
    config_sha256: str = Field(pattern=HASH)


class Archive(StrictModel):
    archive_key: str = Field(pattern=KEY)
    directory: Path
    inputs_sha256: str = Field(pattern=HASH)
    state_sha256: str = Field(pattern=HASH)


class ScenarioBrowserConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    browser_id: str = Field(pattern=KEY)
    recipes: tuple[Recipe, ...] = Field(min_length=1, max_length=8)
    archives: tuple[Archive, ...] = Field(max_length=8)
    comparisons: tuple[Comparison, ...] = Field(default=(), max_length=4)

    @model_validator(mode="after")
    def unique_keys(self) -> ScenarioBrowserConfig:
        keys = [r.recipe_key for r in self.recipes] + [r.archive_key for r in self.archives]
        keys.extend(r.comparison_key for r in self.comparisons)
        if len(keys) != len(set(keys)):
            raise ValueError("unique recipe/archive/comparison keys required")
        return self


class PrepareRequest(StrictModel):
    request_key: str = Field(pattern=KEY)
    recipe_key: str = Field(pattern=KEY)


class RunRequest(StrictModel):
    request_key: str = Field(pattern=KEY)
    task_key: str = Field(pattern=KEY)


def preview_recipe(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Metadata/support/budget only, matched against actual preparation before use."""
    no_links(path)
    origin = pin(path)
    cfg = pipeline.ScenarioPipelineConfig.model_validate(yaml.safe_load(path.read_bytes()))
    parent = path.parent / cfg.parent_recovery_directory
    no_links(parent)
    parent = parent.resolve()
    parent_pin = pin(parent / "width-law-recovery.manifest.json")
    if parent_pin["sha256"] != cfg.parent_manifest_sha256:
        raise ValueError("recipe parent hash mismatch")
    meta = pipeline.load_context(parent)
    domains = {mode: WidthLawFitDomain.model_validate(meta["domains"][mode]) for mode in MODES}
    if len({d.initial_support_fractions for d in domains.values()}) != 1:
        raise ValueError("paired start fractions differ")
    source = cfg.source_state
    domain = domains["constant_velocity"]
    for velocity in cfg.velocity_sigmas_m_s:
        parameters = [
            source.excitation_temperature_K,
            source.total_upper_column_density_m2,
            velocity,
            source.source_background_amplitude_W_m2_sr_m,
            source.response_tilt_fraction,
            source.background_slope_fraction,
        ]
        q = encode_support(parameters, domain.lower_parameters_SI, domain.upper_parameters_SI)
        if np.any(q <= 0) or np.any(q >= 1):
            raise ValueError("source must be strictly within declared support")
    n = len(cfg.velocity_sigmas_m_s)
    observations = n * (1 + cfg.noisy_replicates)
    attempts = observations * sum(len(d.initial_support_fractions) for d in domains.values())
    budget = dict(
        backend_builds_upper_bound=1,
        generation_cpu_propagations_upper_bound=n,
        generation_fast_predictions_upper_bound=n,
        scaled_mean_rows_upper_bound=n,
        noise_draws_upper_bound=n * cfg.noisy_replicates,
        optimizer_attempts_upper_bound=attempts,
        optimization_forward_calls_upper_bound=attempts * cfg.max_forward_calls_per_attempt,
        endpoint_cpu_propagations_upper_bound=2 * n,
    )
    if (
        3 * n > cfg.maximum_cpu_propagations
        or attempts > cfg.maximum_optimizer_attempts
        or budget["optimization_forward_calls_upper_bound"] > cfg.maximum_optimization_forward_calls
    ):
        raise ValueError("configuration ceiling below worst-case budget")
    sources = merge_sources([*meta["source_bindings"], origin, parent_pin])
    check_sources(sources)
    return dict(
        config=cfg.model_dump(mode="json"),
        budget=budget,
        source_points=n,
        observation_slots=observations,
        branch_slots=2 * observations,
        metadata_only=True,
        preparation_scientific_calls=0,
        protected_directories=[str(parent), str(meta["task_directory"])],
    ), sources


class ScenarioBrowser:
    def __init__(self, config_path: str | Path):
        path = Path(config_path).absolute()
        no_links(path)
        origin = pin(path)
        self.config = ScenarioBrowserConfig.model_validate(yaml.safe_load(path.read_bytes()))
        self.recipes: dict[str, Path] = {}
        self.previews: dict[str, dict[str, Any]] = {}
        self.archives: dict[str, Path] = {}
        bindings: list[dict[str, Any]] = [origin]
        for recipe in self.config.recipes:
            child = path.parent / recipe.config_path
            no_links(child)
            if pin(child)["sha256"] != recipe.config_sha256:
                raise ValueError("registered recipe hash mismatch")
            preview, sources = preview_recipe(child)
            if pin(child)["sha256"] != recipe.config_sha256:
                raise ValueError("recipe changed while loading")
            self.recipes[recipe.recipe_key] = child.resolve()
            self.previews[recipe.recipe_key] = preview
            bindings.extend(sources)
        for archive in self.config.archives:
            root = path.parent / archive.directory
            no_links(root)
            root = root.resolve()
            if (
                pin(root / pipeline.INPUTS)["sha256"] != archive.inputs_sha256
                or pin(root / pipeline.STATE)["sha256"] != archive.state_sha256
            ):
                raise ValueError("registered archive hash mismatch")
            state = pipeline.inspect_pipeline(root)
            if state["status"] not in TERMINAL:
                raise ValueError("archive must be terminal, never executable")
            spec = read_json(root / pipeline.INPUTS)
            self._spec_check(spec)
            bindings.extend(spec["source_bindings"])
            bindings.extend(pin(root / name) for name in state["output_hashes"])
            bindings.append(pin(root / pipeline.STATE))
            self.archives[archive.archive_key] = root
        self.comparisons: dict[str, SavedComparison] = {}
        self.saved_routes: dict[str, tuple[str, str, str]] = {}
        for registration in self.config.comparisons:
            saved = SavedComparison(registration, path.parent, self.archives)
            self.comparisons[saved.key] = saved
            bindings.extend(saved.sources)
            routes = {
                saved.url(name): ("comparison", saved.key, name) for name in COMPARISON_DOWNLOADS
            }
            routes.update(
                {
                    url: ("archive", key, name)
                    for url, (key, name) in saved.aliases(DOWNLOADS).items()
                }
            )
            for url, target in routes.items():
                if url in self.saved_routes and self.saved_routes[url] != target:
                    raise ValueError("ambiguous saved report URL")
                self.saved_routes[url] = target
        workspace = Path(__file__).resolve().parents[3]
        bindings.extend(
            pin(p)
            for p in (
                Path(__file__),
                Path(assets.__file__),
                workspace / "src/arspectwin/platform/m1_saved_comparison.py",
                Path(pipeline.__file__),
                workspace / "src/arspectwin/simulate/m1_scenario_pipeline_report.py",
                workspace / "workflows/run_scenario_pipeline.py",
                workspace / "workflows/serve_scenario_browser.py",
                workspace / "scripts/legacy/Start-ArSpecTwin-Scenarios.ps1",
            )
        )
        self.sources = merge_sources(bindings)
        self.lock = RLock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="arspec-scenario")
        self.futures: dict[str, Future[None]] = {}
        self.tasks: dict[str, dict[str, Any]] = {}
        self.requests: dict[str, tuple[str, str]] = {}
        self.output: Path | None = None
        self.accepting = True
        self.closed = False
        self.check()

    @staticmethod
    def _spec_check(spec: dict[str, Any]) -> None:
        if spec["content_sha256"] != digest(
            {k: v for k, v in spec.items() if k != "content_sha256"}
        ):
            raise ValueError("pipeline specification hash mismatch")

    def check(self) -> None:
        if self.closed:
            raise ValueError("scenario entry closed")
        for record in self.sources:
            no_links(Path(record["path"]))
        check_sources(self.sources)

    def reserve(self, directory: str | Path) -> None:
        with self.lock:
            self.check()
            if self.output is not None:
                raise ValueError("one fresh session per entry; no automatic resume")
            raw = Path(directory).absolute()
            no_links(raw)
            root = raw.resolve()
            protected = [*self.archives.values(), *self.recipes.values()]
            protected.extend(saved.root for saved in self.comparisons.values())
            protected.extend(
                Path(p)
                for preview in self.previews.values()
                for p in preview["protected_directories"]
            )
            safe_output(root, protected)
            root.mkdir(parents=True, exist_ok=False)
            (root / "runs").mkdir()
            (root / "records").mkdir()
            atomic_json(
                root / "session.inputs.json",
                dict(
                    browser_id=self.config.browser_id,
                    source_bindings=self.sources,
                    created_utc=now(),
                    startup_execution_requested=False,
                    automatic_retry=False,
                    automatic_resume=False,
                ),
            )
            self.output = root

    def busy(self) -> bool:
        return any(not future.done() for future in self.futures.values())

    def _persist(self, key: str) -> None:
        if self.output is None:
            raise ValueError("fresh session required")
        value = dict(self.tasks[key], directory=str(self.tasks[key]["directory"]))
        value["content_sha256"] = digest(value)
        no_links(self.output / "records" / f"{key}.json")
        atomic_json(self.output / "records" / f"{key}.json", value)

    def _record(self, key: str, root: Path, *, archive: bool) -> dict[str, Any]:
        task = {} if archive else self.tasks[key]
        live = key in self.futures and not self.futures[key].done()
        try:
            if task and task["error"] is not None:
                return dict(
                    task_key=key,
                    recipe_key=task["recipe_key"],
                    status=task["status"],
                    error=task["error"],
                    can_run=False,
                    archive=False,
                    reports=[],
                    counters={},
                )
            if live:
                # Full inventory is transient during writes. Only a sealed checkpoint is read.
                no_links(root / pipeline.STATE)
                state = read_json(root / pipeline.STATE)
                if (
                    state["content_sha256"]
                    != digest({k: v for k, v in state.items() if k != "content_sha256"})
                    or state["inputs_sha256"] != task["inputs_sha256"]
                ):
                    raise ValueError("active checkpoint binding mismatch")
                status, verified = "running", False
            else:
                state = pipeline.inspect_pipeline(root)
                spec = read_json(root / pipeline.INPUTS)
                self._spec_check(spec)
                if task and state["inputs_sha256"] != task["inputs_sha256"]:
                    raise ValueError("prepared task identity changed")
                check_sources(spec["source_bindings"])
                status, verified = state["status"], True
            reports = [
                name
                for name in DOWNLOADS
                if name in state["output_hashes"] or name == pipeline.STATE
            ]
            source_config, outcome = None, None
            if verified:
                config = spec["config"]
                source_config = {
                    k: config[k]
                    for k in (
                        "source_state",
                        "velocity_sigmas_m_s",
                        "reference_exposure_s",
                        "noisy_replicates",
                        "noise_mode",
                        "execution_policy_id",
                        "random_seed",
                    )
                }
                if status in TERMINAL and pipeline.RESULT in state["output_hashes"]:
                    saved = read_json(root / pipeline.RESULT)
                    slots = saved["slots"]
                    selected = [s for s in slots if s["endpoint_CPU_selected"]]
                    outcome = dict(
                        source_points=len(saved["generation_rows"]),
                        declared_observations=len(saved["observations"]),
                        ready_observations=sum(
                            r["status"] == "ready" for r in saved["observations"]
                        ),
                        declared_branches=len(slots),
                        branch_status_counts=state.get("status_counts", {}),
                        selected_CPU_endpoints=len(selected),
                        selected_CPU_passes=sum(
                            s["endpoint_CPU_status"] == "within_tolerance" for s in selected
                        ),
                        exposure_plans=[
                            dict(
                                point_index=p["point_index"],
                                policy_id=p["policy_id"],
                                status=p["status"],
                                execution_selected=p["selected_for_execution"],
                                selected_exposure_s=(p["plan"] or {}).get("selected_exposure_s"),
                            )
                            for p in saved["plans"]
                        ],
                        metadata_only=True,
                    )
            return dict(
                task_key=key,
                recipe_key=None if archive else task["recipe_key"],
                status=status,
                checkpoint_status=state["status"],
                phase=state["phase"],
                error=state["error"],
                archive=archive,
                inventory_verified=verified,
                can_run=(
                    not archive
                    and verified
                    and status == "prepared"
                    and not self.busy()
                    and not task["claimed"]
                    and not (root / pipeline.CLAIM).exists()
                ),
                budget=state["budget"],
                counters={k: state[k] for k in pipeline.COUNTERS},
                inputs_sha256=state["inputs_sha256"],
                duration_s=state["duration_s"],
                source_config=source_config,
                outcome_summary=outcome,
                reports=sorted(reports) if verified and status in TERMINAL else [],
            )
        except (OSError, ValueError, KeyError, TypeError) as error:
            return dict(
                task_key=key,
                status="failed_integrity",
                error=dict(message=str(error)),
                can_run=False,
                archive=archive,
                reports=[],
                counters={},
            )

    def catalog(self) -> dict[str, Any]:
        with self.lock:
            self.check()
            value = dict(
                browser_id=self.config.browser_id,
                source_binding_count=len(self.sources),
                busy=self.busy(),
                automatic_retry=False,
                automatic_resume=False,
                recipes=[
                    dict(
                        recipe_key=key,
                        preview=preview,
                        can_prepare=self.output is not None and not self.busy(),
                    )
                    for key, preview in self.previews.items()
                ],
                tasks=[
                    self._record(key, task["directory"], archive=False)
                    for key, task in self.tasks.items()
                ],
                archives=[
                    self._record(key, root, archive=True) for key, root in self.archives.items()
                ],
                comparisons=[saved.record() for saved in self.comparisons.values()],
            )
            self.check()
            return value

    def _duplicate(self, request: PrepareRequest | RunRequest, action: str) -> str | None:
        key = str(request.request_key)
        fingerprint = digest(dict(action=action, request=request.model_dump()))
        if key in self.requests:
            old, task_key = self.requests[key]
            if fingerprint != old:
                raise ValueError("idempotency key payload/action conflict")
            return task_key
        return None

    def prepare(self, request: PrepareRequest) -> dict[str, Any]:
        with self.lock:
            self.check()
            if self.output is None or not self.accepting:
                raise ValueError("fresh session required")
            duplicate = self._duplicate(request, "prepare")
            if duplicate is not None:
                return self._record(duplicate, self.tasks[duplicate]["directory"], archive=False)
            if request.recipe_key not in self.recipes or self.busy():
                raise ValueError("registered recipe and idle worker required")
            key = "task-" + uuid4().hex
            root = self.output / "runs" / key
            self.tasks[key] = dict(
                directory=root,
                recipe_key=request.recipe_key,
                status="preparing",
                error=None,
                claimed=False,
                prepare_request=request.model_dump(),
                created_utc=now(),
            )
            self.requests[request.request_key] = (
                digest(dict(action="prepare", request=request.model_dump())),
                key,
            )
            self._persist(key)
            try:
                pipeline.prepare_pipeline(self.recipes[request.recipe_key], root)
                spec = read_json(root / pipeline.INPUTS)
                if spec["budget"] != self.previews[request.recipe_key]["budget"]:
                    raise ValueError("preparation/preview budget drift")
                self.check()
                self.tasks[key].update(
                    status="prepared", inputs_sha256=pin(root / pipeline.INPUTS)["sha256"]
                )
            except BaseException as error:
                self.tasks[key].update(
                    status="preparation_failed",
                    error=dict(type=type(error).__name__, message=str(error)),
                )
                self._persist(key)
                if isinstance(error, (KeyboardInterrupt, SystemExit)):
                    raise
            self._persist(key)
            return self._record(key, root, archive=False)

    def submit(self, request: RunRequest) -> dict[str, Any]:
        with self.lock:
            self.check()
            if not self.accepting:
                raise ValueError("entry shutting down; no new admissions")
            duplicate = self._duplicate(request, "run")
            if duplicate is not None:
                return self._record(duplicate, self.tasks[duplicate]["directory"], archive=False)
            if request.task_key not in self.tasks:
                raise ValueError("registered prepared task required; archives never run")
            key = request.task_key
            task = self.tasks[key]
            if not self._record(key, task["directory"], archive=False)["can_run"]:
                raise ValueError("unclaimed prepared task and idle worker required")
            self.requests[request.request_key] = (
                digest(dict(action="run", request=request.model_dump())),
                key,
            )
            task.update(claimed=True, status="queued", run_request=request.model_dump())
            self._persist(key)
            self.futures[key] = self.executor.submit(self._run, key)
            return self._record(key, task["directory"], archive=False)

    def _run(self, key: str) -> None:
        # Submission owns the reservation before a Future is returned; no auto retry.
        try:
            self.check()
            pipeline.run_pipeline(self.tasks[key]["directory"])
            state = pipeline.inspect_pipeline(self.tasks[key]["directory"])
            if state["status"] not in TERMINAL:
                raise ValueError("runner returned nonterminal state")
            with self.lock:
                self.tasks[key].update(status=state["status"], finished_utc=now())
                self._persist(key)
        except BaseException as error:
            with self.lock:
                self.tasks[key].update(
                    status="execution_failed",
                    finished_utc=now(),
                    error=dict(type=type(error).__name__, message=str(error)),
                )
                self._persist(key)

    def artifact(self, key: str, name: str) -> bytes:
        with self.lock:
            self.check()
            if name not in DOWNLOADS:
                raise ValueError("allowlisted report file required")
            archive = key in self.archives
            if not archive and key not in self.tasks:
                raise ValueError("registered report identity required")
            root = self.archives[key] if archive else self.tasks[key]["directory"]
            record = self._record(key, root, archive=archive)
            if name not in record["reports"]:
                raise ValueError("verified terminal report required")
            state = pipeline.inspect_pipeline(root)
            expected = (
                pin(root / pipeline.STATE)["sha256"]
                if name == pipeline.STATE
                else state["output_hashes"][name]
            )
            path = root / name
            no_links(path)
            body = path.read_bytes()
            import hashlib

            if "sha256:" + hashlib.sha256(body).hexdigest() != expected:
                raise ValueError("report bytes changed while reading")
            self.check()
            return body

    def close(self) -> None:
        # Never cancel an admitted scientific run; wait for its retained terminal record.
        with self.lock:
            self.accepting = False
        self.executor.shutdown(wait=True, cancel_futures=False)
        self.closed = True

    def saved_artifact(self, url: str) -> bytes:
        with self.lock:
            self.check()
            if url not in self.saved_routes:
                raise ValueError("registered saved report URL required")
            kind, key, name = self.saved_routes[url]
            body = (
                self.comparisons[key].artifact(name)
                if kind == "comparison"
                else self.artifact(key, name)
            )
            self.check()
            return body


def create_server(app: ScenarioBrowser, *, port: int = 0) -> ThreadingHTTPServer:
    token = token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def reply(self, code: int, body: bytes, mime: str, *, report: bool = False) -> None:
            if code >= 400:
                discard_request_body(self)
            self.send_response(code)
            for key, value in {
                "Content-Type": mime,
                "Content-Length": str(len(body)),
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; script-src 'self'; "
                + ("style-src 'self' 'unsafe-inline'; " if report else "style-src 'self'; ")
                + "img-src 'self'; connect-src 'self'; "
                + "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*; "
                "base-uri 'none'; form-action 'none'",
            }.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def allowed(self, mutation: bool = False) -> bool:
            origin = f"http://127.0.0.1:{cast(ThreadingHTTPServer, self.server).server_port}"
            valid = (
                self.headers.get("Host") == origin.removeprefix("http://")
                and self.headers.get("Origin", origin) == origin
                and self.headers.get("Sec-Fetch-Site", "none") in {"none", "same-origin"}
            )
            if mutation:
                valid = (
                    valid
                    and self.headers.get("Origin") == origin
                    and hmac.compare_digest(self.headers.get("X-ArSpec-Scenario", ""), token)
                )
            if not valid:
                self.reply(
                    403,
                    canonical(dict(error="loopback origin/capability required")),
                    "application/json",
                )
            return valid

        def do_GET(self) -> None:
            if not self.allowed():
                return
            path = unquote(urlsplit(self.path).path)
            try:
                if path in {"/", "/index.zh.html", "/index.en.html", "/app.js", "/app.css"}:
                    app.check()
                    name = (
                        "JS" if path.endswith("js") else "CSS" if path.endswith("css") else "HTML"
                    )
                    mime = {"JS": "text/javascript", "CSS": "text/css", "HTML": "text/html"}[name]
                    self.reply(200, getattr(assets, name).encode("utf-8"), mime + "; charset=utf-8")
                elif path == "/api/catalog":
                    self.reply(
                        200, canonical(dict(app.catalog(), capability=token)), "application/json"
                    )
                elif path.startswith("/saved-reports/"):
                    body = app.saved_artifact(path)
                    self.reply(
                        200,
                        body,
                        mimetypes.guess_type(path)[0] or "application/octet-stream",
                        report=True,
                    )
                elif path.startswith("/reports/"):
                    key, separator, name = path.removeprefix("/reports/").partition("/")
                    if not separator:
                        raise ValueError("bounded report route required")
                    body = app.artifact(key, name)
                    self.reply(
                        200,
                        body,
                        mimetypes.guess_type(name)[0] or "application/octet-stream",
                        report=True,
                    )
                else:
                    self.reply(404, canonical(dict(error="unknown route")), "application/json")
            except (ValueError, OSError, KeyError, TypeError) as error:
                self.reply(
                    409,
                    canonical(dict(error=str(error), status="failed_source_or_artifact")),
                    "application/json",
                )

        def do_POST(self) -> None:
            if not self.allowed(mutation=True):
                return
            path = urlsplit(self.path).path
            if path not in {"/api/prepare", "/api/run"}:
                self.reply(404, canonical(dict(error="unknown mutation route")), "application/json")
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if (
                    self.headers.get("Transfer-Encoding")
                    or self.headers.get("Content-Type") != "application/json"
                    or not 0 < length <= 2048
                ):
                    raise ValueError("bounded non-chunked JSON required")
                payload = json.loads(read_request_body(self, length))
                result = (
                    app.prepare(PrepareRequest.model_validate(payload))
                    if path == "/api/prepare"
                    else app.submit(RunRequest.model_validate(payload))
                )
                self.reply(
                    201 if path == "/api/prepare" else 202, canonical(result), "application/json"
                )
            except (ValueError, OSError, KeyError, TypeError) as error:
                self.reply(
                    409,
                    canonical(dict(error=str(error), status="submission_rejected")),
                    "application/json",
                )

    class OwnedServer(ThreadingHTTPServer):
        allow_reuse_address = False
        allow_reuse_port = False

        def server_bind(self) -> None:
            exclusive_bind(self)

    return OwnedServer(("127.0.0.1", port), Handler)
