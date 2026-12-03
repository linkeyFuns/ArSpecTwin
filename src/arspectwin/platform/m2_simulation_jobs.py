"""Single explicit M2 job queue; frozen forward code executes in a child process."""

from __future__ import annotations

import csv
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
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_simulation_demo import SimulationDemoConfig

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REFERENCE_RELATIVE = Path("m2_simulation_demo_20261024_v0.1.0")
ARTIFACTS = (
    "simulation.png",
    "simulation.svg",
    "spectra.npz",
    "population.csv",
    "lines.csv",
    "frames.csv",
    "diagnostics.json",
    "request.snapshot.json",
    "results.zh.md",
    "results.en.md",
    "demo.manifest.json",
)


def verified_demo(directory: Path) -> dict[str, Any]:
    no_links(directory.absolute())
    manifest = read_json(directory / "demo.manifest.json")
    if manifest["status"] != "completed" or manifest["content_sha256"] != digest(
        {k: v for k, v in manifest.items() if k != "content_sha256"}
    ):
        raise ValueError("completed intact demo required")
    inventory = {}
    for path in directory.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat demo inventory required")
        if path.name != "demo.manifest.json":
            inventory[path.name] = pin(path)["sha256"]
    if inventory != manifest["output_hashes"]:
        raise ValueError("saved demo output changed")
    check_sources(manifest["source_bindings"])
    return manifest


def run_forward(config: Path, directory: Path) -> None:
    with (directory.parent / "run.log").open("x", encoding="utf-8") as log:
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                "-m",
                "workflows.run_m2_simulation_demo",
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
        raise RuntimeError(f"M2 forward exited {result.returncode}; see saved run.log")


class M2SimulationJobs:
    def __init__(
        self,
        output: Path,
        *,
        reference: Path | None = None,
        reports_root: Path | None = None,
        runner: Callable[[Path, Path], None] = run_forward,
    ):
        if reports_root is not None:
            no_links(reports_root.absolute())
        reports = ROOT / "reports" if reports_root is None else reports_root.resolve()
        base = reference or reports / DEFAULT_REFERENCE_RELATIVE
        if reports_root is not None and not base.exists():
            raise ValueError(
                "reports_root missing required simulation reference: " + str(base)
            )
        manifest = verified_demo(base)
        self.defaults = SimulationDemoConfig.model_validate(
            read_json(base / "request.snapshot.json")["demo_config"]
        )
        self.sources = merge_sources(
            [*manifest["source_bindings"], *(pin(p) for p in base.iterdir()), pin(Path(__file__))]
        )
        no_links(output.absolute())
        self.output = output.resolve()
        safe_output(self.output, [base])
        if any(list(p.glob("*.manifest.json")) for p in self.output.parents):
            raise ValueError("job storage inside frozen artifacts forbidden")
        self.output.mkdir(parents=True, exist_ok=False)
        self.runner = runner
        self.lock = RLock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="arspec-m2")
        self.future: Future[None] | None = None
        self.jobs: dict[str, dict[str, Any]] = {}
        self.closed = False

    @property
    def busy(self) -> bool:
        return self.future is not None and not self.future.done()

    def catalog(self) -> dict[str, Any]:
        check_sources(self.sources)
        with self.lock:
            return dict(
                defaults=self.defaults.model_dump(mode="json"),
                busy=self.busy,
                runs=[dict(r) for r in self.jobs.values()],
            )

    def submit(self, values: dict[str, Any]) -> dict[str, Any]:
        config = SimulationDemoConfig.model_validate(values)
        with self.lock:
            check_sources(self.sources)
            if self.closed or self.busy:
                raise ValueError("M2 queue closed or busy")
            job_id = "job-" + uuid4().hex[:16]
            directory = self.output / job_id
            directory.mkdir(exist_ok=False)
            request = directory / "config.json"
            atomic_json(request, config.model_dump(mode="json"))
            self.jobs[job_id] = dict(
                job_id=job_id,
                status="queued",
                created_utc=now(),
                config=config.model_dump(mode="json"),
                request_sha256=pin(request)["sha256"],
                error=None,
            )
            self._save(job_id)
            self.future = self.executor.submit(self._run, job_id)
            return dict(self.jobs[job_id])

    def _save(self, job_id: str) -> None:
        atomic_json(self.output / job_id / "job.state.json", self.jobs[job_id])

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
            manifest = verified_demo(directory / "result")
            if set(manifest["output_hashes"]) != set(ARTIFACTS) - {"demo.manifest.json"}:
                raise ValueError("complete expected M2 artifact inventory required")
            check_sources(self.sources)
            saved = read_json(directory / "result/request.snapshot.json")["demo_config"]
            if saved != self.jobs[job_id]["config"]:
                raise ValueError("result configuration differs from submitted request")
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
            raise ValueError("unknown M2 job")
        check_sources(self.sources)
        with self.lock:
            state = dict(self.jobs[job_id], artifacts=[], frames=[])
        if state["status"] == "completed":
            result = self.output / job_id / "result"
            manifest = verified_demo(result)
            if manifest["content_sha256"] != state["result_sha256"]:
                raise ValueError("result identity changed")
            with (result / "frames.csv").open(encoding="utf-8", newline="") as stream:
                state["frames"] = list(csv.DictReader(stream))
            state["artifacts"] = list(ARTIFACTS)
        return state

    def artifact(self, job_id: str, name: str) -> Path:
        state = self.view(job_id)
        if name not in state["artifacts"]:
            raise ValueError("unavailable or non-allowlisted artifact")
        path = self.output / job_id / "result" / name
        no_links(path)
        return path

    def close(self) -> None:
        with self.lock:
            self.closed = True
        self.executor.shutdown(wait=True)
