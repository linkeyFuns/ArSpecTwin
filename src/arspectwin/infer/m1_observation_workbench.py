"""Allowlisted local observation tasks; no changes to frozen scientific kernels."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal, cast
from urllib.parse import unquote, urlsplit

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical, _now

ALIAS = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$"
WEB_ID = r"web-[0-9a-f]{20}"
ASSETS = Path(__file__).resolve().parents[1] / "datasets/templates"
STEM = "m1_dataset_browser.observation"
MAX_BODY = 4096
DOWNLOADS = {
    task.STATE,
    task.SPEC,
    task.RESULT,
    task.ADMISSION,
    inputs.ARRAYS,
    inputs.MANIFEST,
    "request.resolved.json",
    "results.npz",
    "fit-results-SI.csv",
    "native-fit.png",
    "task-result.zh.md",
    "task-result.en.md",
    "continuum-basis.npz",
    "admission-probes.npz",
}
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; "
    "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*; form-action 'self'"
)


class WorkbenchError(ValueError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class PacketEntry(StrictModel):
    alias: str = Field(pattern=ALIAS)
    directory: Path


class PresetEntry(StrictModel):
    alias: str = Field(pattern=ALIAS)
    path: Path


class WorkbenchConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(ge=1024, le=65535)
    workspace_directory: Path
    packets: tuple[PacketEntry, ...] = Field(min_length=1, max_length=16)
    request_presets: tuple[PresetEntry, ...] = Field(min_length=1, max_length=16)
    existing_tasks: tuple[PacketEntry, ...] = Field(default=(), max_length=16)
    max_tasks: int = Field(default=32, ge=1, le=128)

    @model_validator(mode="after")
    def unique_aliases(self) -> WorkbenchConfig:
        for entries in (self.packets, self.request_presets, self.existing_tasks):
            if len({p.alias for p in entries}) != len(entries):
                raise ValueError("duplicate allowlist alias")
        if any(re.fullmatch(WEB_ID, p.alias) for p in self.existing_tasks):
            raise ValueError("saved task aliases cannot use allocated web IDs")
        return self


class RegisterRequest(StrictModel):
    packet_alias: str = Field(pattern=ALIAS)


class SubmitRequest(RegisterRequest):
    preset_alias: str = Field(pattern=ALIAS)


class EmptyRequest(StrictModel):
    pass


def _json(path: Path) -> dict[str, Any]:
    value: Any = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError("JSON mapping required")
    return value


def _resolved_input(path: Path) -> Path:
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("symlinked input/workspace forbidden")
    return path.resolve()


def _safe(root: Path, relative: str) -> Path:
    path = root / relative
    if path.absolute() != path.resolve() or not path.resolve().is_relative_to(root):
        raise WorkbenchError(409, "symlink or path escape")
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise WorkbenchError(409, "symlink path forbidden")
    return path


def _nullable(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return _nullable(value.tolist())
    if isinstance(value, dict):
        return {key: _nullable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_nullable(item) for item in value]
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def _exclusive_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(_canonical(value) + b"\n")


class ObservationWorkbench:
    def __init__(self, config_path: str | Path) -> None:
        absolute = Path(config_path).absolute()
        if absolute != absolute.resolve():
            raise ValueError("symlinked configuration forbidden")
        self.config_path = absolute
        self.config = WorkbenchConfig.model_validate(yaml.safe_load(absolute.read_bytes()))
        self.workspace = _resolved_input(absolute.parent / self.config.workspace_directory)
        self.bindings: dict[str, str] = {}
        self.packets: dict[str, inputs.ObservationPacket] = {}
        self.presets: dict[str, task.ObservationTaskRequest] = {}
        self.saved: dict[str, Path] = {}
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        self.worker: threading.Thread | None = None
        self.active_job: str | None = None
        paths = [
            absolute,
            Path(__file__),
            *(ASSETS / f"{STEM}.{ext}" for ext in ("html", "js", "css")),
        ]
        workflow = Path(__file__).resolve().parents[3] / "workflows/serve_observation_workbench.py"
        if workflow.exists():
            paths.append(workflow)
        protected = [Path(__file__).resolve().parents[1]]
        for entry in self.config.packets:
            root = _resolved_input(absolute.parent / entry.directory)
            _safe(root, inputs.MANIFEST)
            packet = inputs.load_observation_packet(root)
            self.packets[entry.alias] = packet
            protected.append(root)
            paths.extend((root / inputs.MANIFEST, root / inputs.ARRAYS))
            for binding in packet.manifest.source_bindings:
                self._pin(binding.path, binding.sha256)
                if binding.role in {"native_observation_source", "source_manifest", "source_state"}:
                    protected.append(binding.path.parent)
        for preset_entry in self.config.request_presets:
            path = _resolved_input(absolute.parent / preset_entry.path)
            config = task.ObservationTaskRequest.model_validate(yaml.safe_load(path.read_bytes()))
            config = config.model_copy(
                update={
                    name: _resolved_input(path.parent / getattr(config, name))
                    for name in (
                        "observation_directory",
                        "instrument_config",
                        "atomic_snapshot",
                        "line_selection",
                        "preview_config",
                    )
                }
            )
            self.presets[preset_entry.alias] = config
            paths.append(path)
            paths.extend(
                getattr(config, name)
                for name in (
                    "instrument_config",
                    "atomic_snapshot",
                    "line_selection",
                    "preview_config",
                )
            )
            protected.extend(paths[-5:])
        for entry in self.config.existing_tasks:
            root = _resolved_input(absolute.parent / entry.directory)
            _safe(root, task.STATE)
            state = task.inspect_observation_task(root)
            if state["status"] not in {"completed", "completed_with_failures", "failed"}:
                raise ValueError("existing tasks must be terminal read-only results")
            self.saved[entry.alias] = root
            protected.append(root)
            paths.extend(root / name for name in [task.STATE, *state["output_hashes"]])
            for binding in _json(root / task.SPEC)["source_bindings"]:
                self._pin(Path(binding["path"]), binding["sha256"])
        if any(
            self.workspace.is_relative_to(p) or p.is_relative_to(self.workspace) for p in protected
        ):
            raise ValueError("workspace must stay outside frozen input/configuration/code roots")
        for path in paths:
            self._pin(path, file_sha256(path))
        self.identity = "sha256:" + hashlib.sha256(_canonical(self.bindings)).hexdigest()
        self._check()

    def _pin(self, path: Path, digest: str) -> None:
        if path.absolute() != path.resolve() or any(p.is_symlink() for p in (path, *path.parents)):
            raise ValueError("symlinked input forbidden")
        name = str(path)
        if name in self.bindings and self.bindings[name] != digest:
            raise ValueError("conflicting binding")
        self.bindings[name] = digest

    def _check(self) -> None:
        for name, digest in self.bindings.items():
            path = Path(name)
            if any(p.is_symlink() for p in (path, *path.parents)) or file_sha256(path) != digest:
                raise WorkbenchError(409, "source binding changed")
        _safe(self.workspace, "registry")

    def _registration(self, alias: str) -> dict[str, Any]:
        packet = self.packets[alias]
        return dict(
            packet_alias=alias,
            packet_id=packet.manifest.packet_id,
            manifest_sha256=packet.manifest_sha256,
            array_sha256=packet.manifest.array_sha256,
        )

    def _registered(self, alias: str) -> bool:
        path = _safe(self.workspace, f"registry/{alias}.json")
        if not path.exists():
            return False
        if _json(path) != self._registration(alias):
            raise WorkbenchError(409, "registered packet identity changed")
        return True

    def metadata(self) -> dict[str, Any]:
        self._check()
        return dict(
            schema_version="1.0.0",
            method="allowlisted_truth_free_observation_workbench",
            identity=self.identity,
            binding_count=len(self.bindings),
            packets=[
                dict(
                    **self._registration(alias),
                    registered=self._registered(alias),
                    observation_count=len(packet.manifest.records),
                    pixel_count=len(packet.arrays["pixel_centers_m"]),
                    source_kind=packet.manifest.source_kind,
                    observations=[r.model_dump(mode="json") for r in packet.manifest.records],
                )
                for alias, packet in self.packets.items()
            ],
            presets=[
                dict(
                    alias=alias,
                    fit_arms=config.fit_arms,
                    fit_wavelength_bounds_m=config.fit_wavelength_bounds_m,
                    lower_parameters_SI=config.lower_parameters_SI,
                    upper_parameters_SI=config.upper_parameters_SI,
                    initial_bound_fractions=config.initial_bound_fractions,
                    fixed_shapes=config.fixed_shapes,
                )
                for alias, config in self.presets.items()
            ],
            target_names=task.TARGET_NAMES,
            target_units=task.TARGET_UNITS,
            max_tasks=self.config.max_tasks,
            worker_policy="one_shared_workspace_lease_no_auto_resume",
        )

    def register(self, payload: Any) -> dict[str, Any]:
        request = RegisterRequest.model_validate(payload)
        self._check()
        if request.packet_alias not in self.packets:
            raise WorkbenchError(404, "unknown packet alias")
        with self.lock:
            if not self._registered(request.packet_alias):
                _exclusive_json(
                    _safe(self.workspace, f"registry/{request.packet_alias}.json"),
                    self._registration(request.packet_alias),
                )
        return dict(**self._registration(request.packet_alias), registered=True)

    def _new_roots(self) -> dict[str, Path]:
        folder = _safe(self.workspace, "jobs")
        if not folder.exists():
            return {}
        result = {}
        for path in folder.iterdir():
            if not re.fullmatch(WEB_ID, path.name):
                raise WorkbenchError(409, "unexpected task-directory entry")
            _safe(self.workspace, f"jobs/{path.name}")
            if not path.is_dir():
                raise WorkbenchError(409, "task directory required")
            result[path.name] = path
        return result

    def job_root(self, job_id: str) -> Path:
        if job_id in self.saved:
            return self.saved[job_id]
        if re.fullmatch(WEB_ID, job_id) and job_id in self._new_roots():
            return _safe(self.workspace, f"jobs/{job_id}")
        raise WorkbenchError(404, "unknown task")

    def status(self, job_id: str) -> dict[str, Any]:
        self._check()
        root = self.job_root(job_id)
        try:
            state = task.inspect_observation_task(root)
            inputs.check_sources(_json(root / task.SPEC)["source_bindings"])
        except (ValueError, OSError) as error:
            raise WorkbenchError(
                409, "task snapshot unavailable or changed: " + str(error)
            ) from error
        runner = _safe(self.workspace, f"events/{job_id}.error.json")
        started = _safe(self.workspace, f"events/{job_id}.started.json")
        return dict(
            **state,
            alias=job_id,
            read_only=job_id in self.saved,
            execution_started=started.exists(),
            worker_active=self.active_job == job_id,
            runner_error=_json(runner) if runner.exists() else None,
        )

    def jobs(self) -> list[dict[str, Any]]:
        self._check()
        ids = [*self.saved, *sorted(self._new_roots())]
        rows = []
        for job_id in ids:
            try:
                rows.append(self.status(job_id))
            except WorkbenchError as error:
                rows.append(
                    dict(
                        alias=job_id,
                        status="snapshot_unavailable",
                        error=str(error),
                        read_only=job_id in self.saved,
                    )
                )
        return rows

    def submit(self, payload: Any) -> dict[str, Any]:
        request = SubmitRequest.model_validate(payload)
        self._check()
        if request.packet_alias not in self.packets or request.preset_alias not in self.presets:
            raise WorkbenchError(404, "unknown packet or preset")
        with self.lock:
            if not self._registered(request.packet_alias):
                raise WorkbenchError(409, "packet must be registered before submission")
            if len(self._new_roots()) >= self.config.max_tasks:
                raise WorkbenchError(409, "task capacity reached; no files are deleted")
            config = self.presets[request.preset_alias].model_copy(
                update={"observation_directory": self.packets[request.packet_alias].directory}
            )
            task._geometry(
                config,
                self.packets[request.packet_alias],
                task._load_instrument(config.instrument_config),
            )
            job_id = "web-" + secrets.token_hex(10)
            config = config.model_copy(update={"task_id": job_id})
            path = _safe(self.workspace, f"requests/{job_id}.json")
            _exclusive_json(path, config.model_dump(mode="json"))
            task.submit_observation_task(path, _safe(self.workspace, f"jobs/{job_id}"))
        return self.status(job_id)

    def start(self, job_id: str, payload: Any) -> dict[str, Any]:
        EmptyRequest.model_validate(payload)
        self._check()
        if job_id in self.saved:
            raise WorkbenchError(409, "saved results are read-only")
        root = self.job_root(job_id)
        with self.lock:
            started = _safe(self.workspace, f"events/{job_id}.started.json")
            if started.exists() or task.inspect_observation_task(root)["status"] != "submitted":
                raise WorkbenchError(409, "run once; no automatic retry or resume")
            lease = _safe(self.workspace, "runner.lease.json")
            owner = dict(job_id=job_id, timestamp_utc=_now(), owner_nonce=secrets.token_hex(16))
            try:
                _exclusive_json(lease, owner)
            except FileExistsError as error:
                raise WorkbenchError(
                    409, "workspace worker busy or interrupted lease retained"
                ) from error
            try:
                _exclusive_json(started, dict(job_id=job_id, timestamp_utc=_now()))
                self.active_job = job_id
                self.worker = threading.Thread(
                    target=self._run, args=(job_id, root, lease, owner), daemon=True
                )
                self.worker.start()
            except Exception:
                if lease.exists() and _json(lease) == owner:
                    lease.unlink()
                self.active_job = None
                raise
        return dict(task_id=job_id, accepted=True, run_once=True)

    def _run(self, job_id: str, root: Path, lease: Path, owner: dict[str, Any]) -> None:
        try:
            task.run_observation_task(root)
        except Exception as error:
            _exclusive_json(
                _safe(self.workspace, f"events/{job_id}.error.json"),
                dict(error_type=type(error).__name__, message=str(error), timestamp_utc=_now()),
            )
        finally:
            with self.lock:
                if lease.exists() and _json(lease) == owner:
                    lease.unlink()  # Only this worker's ephemeral lease; no task/data removal.
                self.active_job = None

    def results(self, job_id: str) -> dict[str, Any]:
        state = self.status(job_id)
        if state["status"] not in {"completed", "completed_with_failures", "failed"}:
            raise WorkbenchError(409, "results available after terminal checkpoint")
        root = self.job_root(job_id)
        if not (root / task.RESULT).exists():
            raise WorkbenchError(409, "no recovery result saved; inspect runner error")
        result = _json(root / task.RESULT)
        config = _json(root / "request.resolved.json")
        packet = inputs.load_observation_packet(root, verify_sources=False)
        return dict(
            **result,
            config=config,
            observations=[r.model_dump(mode="json") for r in packet.manifest.records],
            downloads=[name for name in sorted(DOWNLOADS) if (root / name).is_file()],
        )

    def spectrum(self, job_id: str, index: int) -> dict[str, Any]:
        result = self.results(job_id)
        root = self.job_root(job_id)
        packet = inputs.load_observation_packet(root, verify_sources=False)
        if not 0 <= index < len(packet.manifest.records):
            raise WorkbenchError(404, "unknown observation index")
        observed = packet.arrays["observed_counts"][index]
        sigma = packet.arrays["sigma_counts"][index]
        with np.load(root / "results.npz", allow_pickle=False) as stored:
            mask = stored["fit_mask"][index]
            arms = {}
            for ai, arm in enumerate(result["config"]["fit_arms"]):
                predicted = stored["predicted_counts"][ai, index]
                valid = (
                    mask
                    & np.isfinite(observed)
                    & np.isfinite(predicted)
                    & np.isfinite(sigma)
                    & (sigma > 0)
                )
                residual = np.full_like(observed, np.nan)
                residual[valid] = (predicted[valid] - observed[valid]) / sigma[valid]
                row = result["sample_records"][ai * len(packet.manifest.records) + index]
                arms[arm] = dict(
                    record=row,
                    predicted_counts=predicted.copy(),
                    weighted_residual=residual,
                    displayed_data_chi_square=float(residual[valid] @ residual[valid])
                    if row["estimated_physical"] is not None and valid.any()
                    else None,
                    parameter_is_fixed=[False] * 4 + [arm == "fixed_shapes"] * 2,
                    attempts=[
                        a
                        for a in result["optimizer_attempts"]
                        if a["observation_index"] == index and a["arm"] == arm
                    ],
                )
        return cast(
            dict[str, Any],
            _nullable(
                dict(
                    observation=packet.manifest.records[index].model_dump(mode="json"),
                    pixel_centers_m=packet.arrays["pixel_centers_m"],
                    pixel_edges_m=packet.arrays["pixel_edges_m"],
                    observed_counts=observed,
                    sigma_counts=sigma,
                    usable_mask=packet.arrays["usable_mask"][index],
                    exposure_s=float(packet.arrays["exposure_s"][index]),
                    fit_mask=mask,
                    arms=arms,
                )
            ),
        )

    def download(self, job_id: str, name: str) -> tuple[bytes, str]:
        self.status(job_id)
        if name not in DOWNLOADS:
            raise WorkbenchError(404, "download not allowlisted")
        path = _safe(self.job_root(job_id), name)
        if not path.is_file():
            raise WorkbenchError(404, "artifact not saved")
        mime = (
            "image/png"
            if name.endswith(".png")
            else "text/csv"
            if name.endswith(".csv")
            else "text/markdown"
            if name.endswith(".md")
            else "application/json"
            if name.endswith(".json")
            else "application/octet-stream"
        )
        return path.read_bytes(), mime

    def asset(self, route: str) -> tuple[bytes, str]:
        self._check()
        if route in {"/", "/index.zh.html", "/index.en.html"}:
            lang = "en" if route.endswith("en.html") else "zh"
            html = (ASSETS / f"{STEM}.html").read_text("utf-8")
            return html.replace("{{LANG}}", lang).replace("{{TOKEN}}", self.token).encode(
                "utf-8"
            ), "text/html"
        for ext, mime in (("js", "text/javascript"), ("css", "text/css")):
            if route == f"/{STEM}.{ext}":
                return (ASSETS / f"{STEM}.{ext}").read_bytes(), mime
        raise WorkbenchError(404, "unknown route")


class ObservationWorkbenchHTTPServer(ThreadingHTTPServer):
    app: ObservationWorkbench
    daemon_threads = True


class _Handler(BaseHTTPRequestHandler):
    server: ObservationWorkbenchHTTPServer

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send(self, code: int, body: bytes, mime: str = "application/json") -> None:
        self.send_response(code)
        self.send_header(
            "Content-Type", mime + ("; charset=utf-8" if mime.startswith("text/") else "")
        )
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        self.wfile.write(body)

    def _route(self, write: bool) -> str:
        authority = f"127.0.0.1:{self.server.server_address[1]}"
        origins = self.headers.get_all("Origin", [])
        if (
            self.headers.get_all("Host") != [authority]
            or self.headers.get("Sec-Fetch-Site", "none") not in {"none", "same-origin"}
            or (origins and origins != [f"http://{authority}"])
        ):
            raise WorkbenchError(403, "exact loopback / same-origin required")
        tokens = self.headers.get_all("X-ArSpec-Token", [])
        if write and (
            origins != [f"http://{authority}"]
            or len(tokens) != 1
            or not secrets.compare_digest(tokens[0], self.server.app.token)
        ):
            raise WorkbenchError(403, "same-origin capability required")
        split = urlsplit(self.path)
        if split.query or split.fragment or split.scheme or split.netloc:
            raise WorkbenchError(404, "unknown route")
        return unquote(split.path, errors="strict")

    def do_GET(self) -> None:
        try:
            route, app = self._route(False), self.server.app
            if route == "/api/meta":
                value: Any = app.metadata()
            elif route == "/api/tasks":
                value = app.jobs()
            elif match := re.fullmatch(
                r"/api/tasks/([A-Za-z0-9_.-]+)(?:/(results|observations/[0-9]+))?", route
            ):
                job_id, suffix = match.groups()
                value = (
                    app.status(job_id)
                    if suffix is None
                    else app.results(job_id)
                    if suffix == "results"
                    else app.spectrum(job_id, int(suffix.split("/")[1]))
                )
            elif match := re.fullmatch(r"/downloads/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", route):
                body, mime = app.download(*match.groups())
                self._send(200, body, mime)
                return
            else:
                body, mime = app.asset(route)
                self._send(200, body, mime)
                return
            self._send(200, _canonical(_nullable(value)))
        except (OSError, ValueError, KeyError) as error:
            self._send(getattr(error, "status", 422), _canonical(dict(error=str(error))))

    def do_POST(self) -> None:
        consumed = False
        try:
            route, app = self._route(True), self.server.app
            match = re.fullmatch(r"/api/tasks/(web-[0-9a-f]{20})/run", route)
            if route not in {"/api/register", "/api/tasks"} and match is None:
                raise WorkbenchError(404, "unknown mutation route")
            if self.headers.get_all("Content-Type") != ["application/json"] or self.headers.get_all(
                "Transfer-Encoding"
            ):
                raise WorkbenchError(415, "plain JSON framing required")
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1:
                raise WorkbenchError(411, "one Content-Length required")
            if re.fullmatch(r"[0-9]+", lengths[0]) is None:
                raise WorkbenchError(411, "decimal Content-Length required")
            size = int(lengths[0])
            if not 0 < size <= MAX_BODY:
                raise WorkbenchError(413, "body limit")
            body = self.rfile.read(size)
            consumed = True
            if len(body) != size:
                raise WorkbenchError(422, "incomplete request body")

            def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
                result: dict[str, Any] = {}
                for key, value in items:
                    if key in result:
                        raise ValueError("duplicate JSON key")
                    result[key] = value
                return result

            def reject_constant(value: str) -> None:
                raise ValueError("nonfinite JSON forbidden")

            payload = json.loads(body, object_pairs_hook=pairs, parse_constant=reject_constant)
            result = (
                app.register(payload)
                if route == "/api/register"
                else app.submit(payload)
                if route == "/api/tasks"
                else app.start(match.group(1), payload)
                if match
                else None
            )
            self._send(200 if route == "/api/register" else 202, _canonical(result))
        except (OSError, ValueError, KeyError, RuntimeError) as error:
            if not consumed and not self.headers.get_all("Transfer-Encoding"):
                lengths = self.headers.get_all("Content-Length", [])
                if len(lengths) == 1:
                    try:
                        size = int(lengths[0])
                        if 0 < size <= MAX_BODY * 2:
                            self.rfile.read(size)
                    except (OSError, ValueError):
                        pass
            self.close_connection = True
            self._send(getattr(error, "status", 422), _canonical(dict(error=str(error))))

    def do_DELETE(self) -> None:
        self._send(405, _canonical(dict(error="method not allowed")))

    do_PUT = do_DELETE
    do_PATCH = do_DELETE


def create_observation_workbench_server(
    app: ObservationWorkbench, *, port: int | None = None
) -> ObservationWorkbenchHTTPServer:
    server = ObservationWorkbenchHTTPServer(
        ("127.0.0.1", app.config.port if port is None else port), _Handler
    )
    server.app = app
    return server


def serve_observation_workbench(config_path: str | Path) -> None:
    app = ObservationWorkbench(config_path)
    server = create_observation_workbench_server(app)
    print(
        f"Observation workbench: http://127.0.0.1:{server.server_address[1]}/index.zh.html",
        flush=True,
    )
    try:
        server.serve_forever()
    finally:
        server.server_close()
