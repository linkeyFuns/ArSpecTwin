"""Explicit native recovery preparation/execution/pairing, with saved-only browsing."""

from __future__ import annotations

import re
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from threading import RLock
from typing import Any, Literal
from uuid import uuid4

import yaml
from pydantic import Field

from arspectwin.infer.m1_native_job_pairing import export_native_pairing
from arspectwin.infer.m1_native_recovery_bridge import (
    INPUTS,
    NativeRecoveryBridge,
    inspect_recovery_bridge,
    real_path,
    run_recovery_bridge,
)
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m1_recovery_view import snapshot_native_results
from arspectwin.schemas import StrictModel

DOWNLOADS = {
    "native-view.json": "native-view.json",
    "native-recovery.inputs.json": "recovery/native-recovery.inputs.json",
    "fit-results-SI.csv": "recovery/task/fit-results-SI.csv",
    "physical-results.json": "recovery/task/observation-recovery.manifest.json",
    "native-fit.png": "recovery/task/native-fit.png",
    "task-result.zh.md": "recovery/task/task-result.zh.md",
    "task-result.en.md": "recovery/task/task-result.en.md",
    "paired-parameters-SI.csv": "pairing/paired-parameters-SI.csv",
    "paired-parameters.json": "pairing/paired-parameters.json",
    "pairing.zh.md": "pairing/pairing.zh.md",
    "pairing.en.md": "pairing/pairing.en.md",
}


class RecoveryBrowserConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    browser_id: str = Field(min_length=1)
    recovery_bridge_config: Path
    existing_recovery_directories: list[Path] = Field(default_factory=list, max_length=16)
    saved_learning_directories: list[Path] = Field(default_factory=list, max_length=32)


class ExecuteRequest(StrictModel):
    request_key: str = Field(pattern=r"^[A-Za-z0-9_-]{3,96}$")


class PrepareRequest(ExecuteRequest):
    job_key: str = Field(min_length=1, max_length=96)


class PairRequest(ExecuteRequest):
    learning_key: str = Field(min_length=1, max_length=96)


def inventory(root: Path) -> dict[str, str]:
    hashes = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("recovery run inventory escape")
        if path.is_file() and path.name != "run.state.json":
            hashes[path.relative_to(root).as_posix()] = pin(path)["sha256"]
    return hashes


class NativeRecoveryBrowser:
    def __init__(self, config: str | Path):
        self.path = real_path(config)
        cfg = RecoveryBrowserConfig.model_validate(yaml.safe_load(self.path.read_text("utf-8")))
        self.config = cfg
        self.bridge = NativeRecoveryBridge(real_path(self.path.parent / cfg.recovery_bridge_config))
        self.saved = {
            "saved-" + digest(str(real_path(self.path.parent / p)))[7:31]: real_path(
                self.path.parent / p
            )
            for p in cfg.existing_recovery_directories
        }
        self.learning = {
            digest(str(real_path(self.path.parent / p)))[7:31]: real_path(self.path.parent / p)
            for p in cfg.saved_learning_directories
        }
        if len(self.saved) != len(cfg.existing_recovery_directories) or len(self.learning) != len(
            cfg.saved_learning_directories
        ):
            raise ValueError("duplicate recovery or learning allowlist directory")
        self.sources = merge_sources(
            [
                *self.bridge.sources,
                pin(self.path),
                pin(Path(__file__)),
                pin(Path(__file__).with_name("m1_recovery_view.py")),
                *(pin(p / INPUTS) for p in self.saved.values()),
                *(pin(p / "bridge.manifest.json") for p in self.learning.values()),
            ]
        )
        self.native: Any = None
        self.output: Path | None = None
        self.lock = RLock()
        self.executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="arspec-native-recovery"
        )
        self.futures: dict[str, Future[Any]] = {}
        self.requests: dict[str, tuple[str, str]] = {}
        self.can_start: Callable[[], bool] = lambda: True
        self.closed = False
        self.check()

    def check(self) -> None:
        check_sources(self.sources)

    def attach_native(self, native: Any) -> None:
        self.native = native

    def reserve(self, output: str | Path) -> None:
        root = real_path(output)
        workspace = Path(__file__).resolve().parents[3]
        protected = [
            *self.saved.values(),
            *self.learning.values(),
            self.bridge.native.predictors.root,
            *(workspace / n for n in ("src", "tests", "configs", "workflows", "data", "docs")),
        ]
        if self.output is not None or any(
            root.is_relative_to(p) or p.is_relative_to(root) for p in protected
        ):
            raise ValueError("independent recovery browser session required")
        self.check()
        (root / "runs").mkdir(parents=True, exist_ok=False)
        self.output = root
        atomic_json(
            root / "browser.inputs.json",
            dict(
                schema_version="1.0.0",
                source_bindings=self.sources,
                startup_physical_execution_requested=False,
                saved_recoveries={k: str(p) for k, p in self.saved.items()},
            ),
        )

    @property
    def busy(self) -> bool:
        with self.lock:
            return any(not f.done() for f in self.futures.values())

    def directory(self, run_id: str) -> Path:
        if self.output is None or not re.fullmatch(r"[0-9a-f]{32}", run_id):
            raise ValueError("registered recovery run ID required")
        root = self.output / "runs" / run_id
        if root.is_symlink() or not root.is_dir():
            raise ValueError("unknown recovery run")
        return root

    def state(self, run_id: str) -> dict[str, Any]:
        state = read_json(self.directory(run_id) / "run.state.json")
        expected = digest({k: v for k, v in state.items() if k != "content_sha256"})
        if state.get("content_sha256") != expected or state["run_id"] != run_id:
            raise ValueError("recovery run state identity/hash mismatch")
        return state

    def _write_state(self, run_id: str, state: dict[str, Any], seal: bool = False) -> None:
        state.pop("content_sha256", None)
        if seal:
            state["output_hashes"] = inventory(self.directory(run_id))
        state["content_sha256"] = digest(state)
        atomic_json(self.directory(run_id) / "run.state.json", state)

    def runs(self) -> list[dict[str, Any]]:
        return (
            []
            if self.output is None
            else [
                self.state(p.name) for p in sorted((self.output / "runs").iterdir()) if p.is_dir()
            ]
        )

    def learning_candidates(self) -> dict[str, Path]:
        candidates = dict(self.learning)
        if self.native is not None and self.native.output is not None:
            for run in self.native.runs():
                if run["status"].startswith("completed"):
                    path = self.native.directory(run["run_id"]) / "bridge"
                    candidates[digest(str(path.resolve()))[7:31]] = path
        return candidates

    def catalog(self) -> dict[str, Any]:
        self.check()
        jobs = [] if self.native is None else self.native.catalog()["jobs"]
        jobs = [
            dict(row, available=row["available"] and row.get("profile_id") in self.bridge.presets)
            for row in jobs
        ]
        learning = []
        for key, path in self.learning_candidates().items():
            row: dict[str, Any] = dict(
                learning_key=key,
                directory=str(path),
                status="unavailable",
                source_jobs=[],
                error=None,
            )
            try:
                manifest = read_json(path / "bridge.manifest.json")
                check_sources(manifest["source_bindings"])
                row.update(
                    status=manifest["status"],
                    source_jobs=read_json(path / "bridge.inputs.json")["source_jobs"],
                )
            except (ValueError, OSError, KeyError) as error:
                row["error"] = str(error)
            learning.append(row)
        saved = []
        for key, path in self.saved.items():
            row = dict(
                run_id=key,
                status="unavailable",
                readonly=True,
                source_job_directory=None,
                error=None,
            )
            try:
                state = inspect_recovery_bridge(path)
                row.update(
                    status=state["status"],
                    source_job_directory=read_json(path / INPUTS)["source_job_directory"],
                )
            except (ValueError, OSError, KeyError) as error:
                row["error"] = str(error)
            saved.append(row)
        return dict(
            browser_id=self.config.browser_id,
            jobs=jobs,
            learning=learning,
            saved=saved,
            busy=self.busy,
            scientific_execution_from_browsing=False,
        )

    def _known(self, request_key: str, fingerprint: str) -> dict[str, Any] | None:
        if request_key not in self.requests:
            return None
        previous, run_id = self.requests[request_key]
        if previous != fingerprint:
            raise ValueError("idempotency key payload conflict")
        return self.state(run_id)

    def _ready(self) -> None:
        if self.output is None or self.closed:
            raise ValueError("recovery browser is not accepting actions")
        if self.busy:
            raise ValueError("one recovery action is already active")
        if not self.can_start():
            raise ValueError("other owned scientific work is active")
        self.check()

    def prepare(self, request: PrepareRequest) -> dict[str, Any]:
        payload = dict(operation="prepare", **request.model_dump())
        fingerprint = digest(payload)
        with self.lock:
            known = self._known(request.request_key, fingerprint)
            if known is not None:
                return known
            self._ready()
            catalog = {r["job_key"]: r for r in self.catalog()["jobs"]}
            if request.job_key not in catalog or not catalog[request.job_key]["available"]:
                raise ValueError("registered supported native job required")
            path = self.native.candidates()[request.job_key]
            sources = merge_sources(
                [
                    *self.sources,
                    *(pin(path / name) for name in ("job.state.json", "job.inputs.manifest.json")),
                ]
            )
            check_sources(sources)
            run_id = uuid4().hex
            assert self.output is not None
            (self.output / "runs" / run_id).mkdir(exist_ok=False)
            state: dict[str, Any] = dict(
                run_id=run_id,
                request_key=request.request_key,
                status="queued_preparation",
                source_job_directory=str(path),
                created_utc=now(),
                counts=None,
                error=None,
                output_hashes={},
            )
            self._write_state(run_id, state)
            return self._queue(
                run_id,
                "prepare",
                request,
                payload,
                fingerprint,
                dict(job_directory=str(path), source_bindings=sources),
            )

    def execute(self, run_id: str, request: ExecuteRequest) -> dict[str, Any]:
        return self._action(run_id, "run", request)

    def pair(self, run_id: str, request: PairRequest) -> dict[str, Any]:
        return self._action(run_id, "pair", request)

    def _action(self, run_id: str, operation: str, request: ExecuteRequest) -> dict[str, Any]:
        payload = dict(operation=operation, run_id=run_id, **request.model_dump())
        fingerprint = digest(payload)
        with self.lock:
            known = self._known(request.request_key, fingerprint)
            if known is not None:
                return known
            self._ready()
            view = self.view(run_id)
            status = view["state"]["status"]
            if (
                operation == "run"
                and status != "prepared"
                or operation == "pair"
                and not status.startswith("completed")
            ):
                raise ValueError(
                    "physical run requires prepared state; pairing requires completed state"
                )
            extra: dict[str, Any] = {}
            if operation == "pair":
                assert isinstance(request, PairRequest)
                choices = self.learning_candidates()
                if request.learning_key not in choices:
                    raise ValueError("registered saved learning result required")
                extra["learning_directory"] = str(choices[request.learning_key])
            return self._queue(run_id, operation, request, payload, fingerprint, extra)

    def _queue(
        self,
        run_id: str,
        operation: str,
        request: ExecuteRequest,
        payload: dict[str, Any],
        fingerprint: str,
        extra: dict[str, Any],
    ) -> dict[str, Any]:
        root = self.directory(run_id)
        receipt = dict(
            payload=payload,
            payload_sha256=fingerprint,
            created_utc=now(),
            extra=extra,
            auto_retry=False,
        )
        atomic_json(root / (operation + ".request.json"), receipt)
        state = self.state(run_id)
        state.update(
            status="queued_" + operation,
            operation=operation,
            error=None,
            action_request_sha256=pin(root / (operation + ".request.json"))["sha256"],
            last_request_key=request.request_key,
        )
        self._write_state(run_id, state)
        self.requests[request.request_key] = fingerprint, run_id
        self.futures[run_id] = self.executor.submit(self._work, run_id, operation, extra)
        return state

    def _work(self, run_id: str, operation: str, extra: dict[str, Any]) -> None:
        root = self.directory(run_id)
        state = self.state(run_id)
        try:
            state.update(
                status={"prepare": "preparing", "run": "running", "pair": "pairing"}[operation],
                started_utc=now(),
            )
            self._write_state(run_id, state)
            self.check()
            if operation == "prepare":
                check_sources(extra["source_bindings"])
                self.bridge.prepare(Path(extra["job_directory"]), root / "recovery")
                inputs = read_json(root / "recovery" / INPUTS)
                state.update(status="prepared", execution_budget=inputs["execution_budget"])
            elif operation == "run":
                result = run_recovery_bridge(root / "recovery")
                state.update(status=result["status"], counts=result["execution_counts"])
            else:
                result = export_native_pairing(
                    root / "recovery", extra["learning_directory"], root / "pairing"
                )
                state.update(status="paired", pairing_counts=result["counts"])
            if operation != "pair":
                snapshot = snapshot_native_results(root / "recovery")
                atomic_json(root / "native-view.json", snapshot)
            self.check()
        except BaseException as error:
            state.update(
                status="failed_"
                + {"prepare": "preparation", "run": "execution", "pair": "pairing"}[operation],
                error=dict(type=type(error).__name__, message=str(error)),
            )
        finally:
            state["finished_utc"] = now()
            self._write_state(run_id, state, seal=True)

    def view(self, run_id: str) -> dict[str, Any]:
        self.check()
        if run_id in self.saved:
            path = self.saved[run_id]
            state = inspect_recovery_bridge(path)
            snapshot = snapshot_native_results(path)
            return dict(
                state=dict(state, run_id=run_id, readonly=True),
                **{k: v for k, v in snapshot.items() if k not in {"status", "curves"}},
                downloads=[],
                paired_parameters=[],
                verified_outputs=True,
            )
        root, state = self.directory(run_id), self.state(run_id)
        active = state["status"].startswith("queued_") or state["status"] in {
            "preparing",
            "running",
            "pairing",
        }
        if not active and state["output_hashes"] != inventory(root):
            raise ValueError("recovery output inventory hash mismatch")
        snapshot = (
            read_json(root / "native-view.json")
            if not active and (root / "native-view.json").is_file()
            else dict(observations=[], physical_records=[])
        )
        if not active and (root / "recovery" / INPUTS).is_file():
            check_sources(read_json(root / "recovery" / INPUTS)["source_bindings"])
        paired = (
            read_json(root / "pairing/paired-parameters.json")["records"]
            if not active and (root / "pairing/paired-parameters.json").is_file()
            else []
        )
        if not active and (root / "pairing/pairing.manifest.json").is_file():
            check_sources(read_json(root / "pairing/pairing.manifest.json")["source_bindings"])
        return dict(
            state=state,
            **{k: v for k, v in snapshot.items() if k not in {"status", "curves"}},
            downloads=[]
            if active
            else [name for name, p in DOWNLOADS.items() if (root / p).is_file()],
            paired_parameters=paired,
            verified_outputs=not active,
        )

    def curve(self, run_id: str, observation_id: str) -> dict[str, Any]:
        view = self.view(run_id)
        if not view["verified_outputs"]:
            raise ValueError("terminal verified recovery result required for native curve")
        snapshot = (
            snapshot_native_results(self.saved[run_id])
            if run_id in self.saved
            else read_json(self.directory(run_id) / "native-view.json")
        )
        rows = [r for r in snapshot["curves"] if r["observation_id"] == observation_id]
        if len(rows) != 1:
            raise ValueError("registered native observation required")
        return dict(rows[0], fit_wavelength_bounds_m=snapshot["fit_wavelength_bounds_m"])

    def artifact(self, run_id: str, name: str) -> Path:
        if name not in DOWNLOADS or name not in self.view(run_id)["downloads"]:
            raise ValueError("unregistered or unverified recovery download")
        return self.directory(run_id) / DOWNLOADS[name]

    def close(self) -> None:
        with self.lock:
            if self.busy:
                raise ValueError("recovery action is active; finish before closing")
            self.closed = True
        self.executor.shutdown(wait=True, cancel_futures=False)
