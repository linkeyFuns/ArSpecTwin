"""Version-specific queue for exact saved noninteger-temperature coefficients."""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_saved_nodes import SavedTemperatureNodes
from arspectwin.platform.m2_simulation_jobs import M2SimulationJobs
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.noninteger_node import NonintegerNodeConfig

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = "configured-node.manifest.json"
ARTIFACTS = (
    "simulation.png",
    "simulation.svg",
    "spectra.npz",
    "population.csv",
    "lines.csv",
    "processes.csv",
    "diagnostics.json",
    "request.snapshot.json",
    "results.zh.md",
    "results.en.md",
    MANIFEST,
)


def verified_result(directory: Path) -> dict[str, Any]:
    no_links(directory.absolute())
    manifest = read_json(directory / MANIFEST)
    if manifest["status"] != "completed" or manifest.get("error") is not None:
        raise ValueError("completed configured node required")
    if manifest["content_sha256"] != digest(
        {k: v for k, v in manifest.items() if k != "content_sha256"}
    ):
        raise ValueError("configured result identity changed")
    inventory = {}
    for path in directory.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat configured result required")
        if path.name != MANIFEST:
            inventory[path.name] = pin(path)["sha256"]
    if inventory != manifest["output_hashes"] or set(inventory) != set(ARTIFACTS) - {MANIFEST}:
        raise ValueError("configured output inventory changed")
    check_sources(manifest["source_bindings"])
    return manifest


def run_configured(config: Path, directory: Path) -> None:
    with (directory.parent / "run.log").open("x", encoding="utf-8") as log:
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                "-m",
                "workflows.run_m2_noninteger_node",
                str(config),
                str(directory),
            ],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    if result.returncode:
        raise RuntimeError(f"Configured forward exited {result.returncode}; see run.log")


class ConfiguredNodeJobs(M2SimulationJobs):
    """Reuse queue lifecycle/catalog/download guards, with a distinct request/result contract."""

    # The inherited catalog only calls model_dump; the coordinate model differs.
    defaults: Any

    def __init__(
        self,
        output: Path,
        *,
        nodes: SavedTemperatureNodes | None = None,
        runner: Callable[[Path, Path], None] = run_configured,
    ):
        admitted = nodes if nodes is not None else SavedTemperatureNodes()
        self.defaults = NonintegerNodeConfig.model_validate(
            dict(
                schema_version="1.0.0",
                temperature_eV=2.5,
                electron_density_m3=1e16,
                beta_1s4=0.01,
                beta_1s2=0.1,
                onset_policy="zero_onset",
            )
        )
        self.sources = merge_sources(
            [
                *admitted.sources,
                *(pin(p) for p in admitted.artifacts.values()),
                pin(Path(__file__)),
                pin(ROOT / "src/arspectwin/simulate/noninteger_node.py"),
                pin(ROOT / "workflows/run_m2_noninteger_node.py"),
                pin(ROOT / "src/arspectwin/platform/m2_simulation_jobs.py"),
            ]
        )
        check_sources(self.sources)
        no_links(output.absolute())
        self.output = output.resolve()
        safe_output(self.output, list(admitted.artifacts.values()))
        if any(list(p.glob("*.manifest.json")) for p in self.output.parents):
            raise ValueError("job storage inside frozen artifacts forbidden")
        self.output.mkdir(parents=True, exist_ok=False)
        self.runner = runner
        self.lock = RLock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="arspec-node")
        self.future: Future[None] | None = None
        self.jobs: dict[str, dict[str, Any]] = {}
        self.closed = False

    def submit(self, values: dict[str, Any]) -> dict[str, Any]:
        config = NonintegerNodeConfig.model_validate(values).model_dump(mode="json")
        with self.lock:
            check_sources(self.sources)
            if self.closed or self.busy:
                raise ValueError("configured queue closed or busy")
            job_id = "job-" + uuid4().hex[:16]
            directory = self.output / job_id
            directory.mkdir(exist_ok=False)
            request = directory / "config.json"
            atomic_json(request, config)
            self.jobs[job_id] = dict(
                job_id=job_id,
                status="queued",
                created_utc=now(),
                config=config,
                request_sha256=pin(request)["sha256"],
                error=None,
            )
            self._save(job_id)
            self.future = self.executor.submit(self._run, job_id)
            return dict(self.jobs[job_id])

    def _run(self, job_id: str) -> None:
        directory = self.output / job_id
        try:
            with self.lock:
                self.jobs[job_id].update(status="running", started_utc=now())
                self._save(job_id)
            check_sources(self.sources)
            if pin(directory / "config.json")["sha256"] != self.jobs[job_id]["request_sha256"]:
                raise ValueError("queued configuration changed")
            self.runner(directory / "config.json", directory / "result")
            manifest = verified_result(directory / "result")
            saved = read_json(directory / "result/request.snapshot.json")["config"]
            if saved != self.jobs[job_id]["config"] or manifest["coordinates"] != saved:
                raise ValueError("result configuration differs from submitted request")
            check_sources(self.sources)
            with self.lock:
                self.jobs[job_id].update(
                    status="completed", result_sha256=manifest["content_sha256"]
                )
        except Exception as error:
            with self.lock:
                self.jobs[job_id].update(
                    status="failed",
                    error=dict(type=type(error).__name__, message=str(error)[:1000]),
                )
        finally:
            with self.lock:
                self.jobs[job_id]["finished_utc"] = now()
                self._save(job_id)

    def view(self, job_id: str) -> dict[str, Any]:
        if re.fullmatch(r"job-[0-9a-f]{16}", job_id) is None or job_id not in self.jobs:
            raise ValueError("unknown configured job")
        check_sources(self.sources)
        with self.lock:
            state = dict(self.jobs[job_id], artifacts=[], frames=[])
        if state["status"] == "completed":
            manifest = verified_result(self.output / job_id / "result")
            if manifest["content_sha256"] != state["result_sha256"]:
                raise ValueError("result identity changed")
            state.update(artifacts=list(ARTIFACTS), diagnostics=manifest["diagnostics"])
        return state
