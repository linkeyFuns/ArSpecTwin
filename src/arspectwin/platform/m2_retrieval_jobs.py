"""One explicit retrieval queue for registered, completed simulation observations."""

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

from arspectwin.infer.m2_demo_observations import require_matching_spectrum_contract
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_simulation_jobs import M2SimulationJobs, verified_demo
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.retrieve_m2_simulation_demo import APERTURES, LIBRARY, ROOT, checked_library

SAVED_DEMO = (
    ROOT / "reports/m2_platform_ui_20261024_v0.1.1/m2-simulation/job-5591806c90634336/result"
)
REPORTS_ROOT = ROOT / "reports"
SAVED_DEMO_RELATIVE = SAVED_DEMO.relative_to(REPORTS_ROOT)
LIBRARY_RELATIVE = LIBRARY.relative_to(REPORTS_ROOT)
APERTURES_RELATIVE = APERTURES.relative_to(REPORTS_ROOT)
ARTIFACTS = (
    "retrieval.png",
    "retrieval.svg",
    "retrieval.npz",
    "parameters.json",
    "candidate-rankings.csv",
    "temperature-rankings.csv",
    "summary.json",
    "results.zh.md",
    "results.en.md",
    "retrieval.manifest.json",
)


def verified_retrieval(directory: Path) -> dict[str, Any]:
    no_links(directory.absolute())
    manifest = read_json(directory / "retrieval.manifest.json")
    if manifest.get("status") != "completed" or manifest.get("content_sha256") != digest(
        {k: v for k, v in manifest.items() if k != "content_sha256"}
    ):
        raise ValueError("completed intact retrieval required")
    inventory = {}
    for path in directory.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat retrieval inventory required")
        if path.name not in {"retrieval.manifest.json", "retrieval.state.json"}:
            inventory[path.name] = pin(path)["sha256"]
    if (
        inventory != manifest["output_hashes"]
        or set(inventory) != set(ARTIFACTS) - {"retrieval.manifest.json"}
        or read_json(directory / "retrieval.state.json").get("content_sha256")
        != manifest["content_sha256"]
        or read_json(directory / "retrieval.state.json").get("status") != "completed"
    ):
        raise ValueError("retrieval output/state changed")
    parallel_check(manifest["source_bindings"])
    return manifest


def run_retrieval(source: Path, output: Path, library: Path, apertures: Path) -> None:
    with (output.parent / "run.log").open("x", encoding="utf-8") as log:
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                "-m",
                "workflows.retrieve_m2_simulation_demo",
                str(source),
                str(output),
                "--library",
                str(library),
                "--apertures",
                str(apertures),
            ],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    if result.returncode:
        raise RuntimeError(f"M2 retrieval exited {result.returncode}; see saved run.log")


class M2RetrievalJobs:
    def __init__(
        self,
        output: Path,
        simulations: M2SimulationJobs | None = None,
        *,
        reports_root: Path | None = None,
        saved: tuple[Path, ...] | None = None,
        library: Path | None = None,
        apertures: Path | None = None,
        runner: Callable[[Path, Path, Path, Path], None] = run_retrieval,
    ):
        if reports_root is not None:
            no_links(reports_root.absolute())
        root = None if reports_root is None else reports_root.resolve()
        library_path = library or (LIBRARY if root is None else root / LIBRARY_RELATIVE)
        apertures_path = apertures or (APERTURES if root is None else root / APERTURES_RELATIVE)
        saved_paths = saved if saved is not None else (
            (SAVED_DEMO,) if root is None else (root / SAVED_DEMO_RELATIVE,)
        )
        if root is not None:
            missing = [
                str(path)
                for path in (library_path, apertures_path, *saved_paths)
                if not path.exists()
            ]
            if missing:
                raise ValueError("reports_root missing required artifacts: " + ", ".join(missing))
        for path in (output, library_path, apertures_path, *saved_paths):
            no_links(path.absolute())
        self.library, self.apertures = library_path.resolve(), apertures_path.resolve()
        lm, sources = checked_library(self.library)
        if not any(r["path"] == str(self.apertures) for r in sources):
            raise ValueError("apertures must be bound by library")
        self.library_sha = lm["content_sha256"]
        self.spectrum_contract = read_json(self.library / "request.snapshot.json")[
            "spectrum_request"
        ]
        self.saved = {f"saved-{i}": path.resolve() for i, path in enumerate(saved_paths, 1)}
        for path in self.saved.values():
            demo = verified_demo(path)
            sources = merge_sources(
                [
                    *sources,
                    *demo["source_bindings"],
                    *(pin(p) for p in path.iterdir()),
                ]
            )
        self.sources = merge_sources(
            [
                *sources,
                pin(Path(__file__)),
                pin(ROOT / "src/arspectwin/infer/m2_demo_observations.py"),
                pin(ROOT / "workflows/retrieve_m2_simulation_demo.py"),
            ]
        )
        self.output = output.resolve()
        safe_output(self.output, [self.library, self.apertures.parent, *self.saved.values()])
        if any(list(p.glob("*.manifest.json")) for p in self.output.parents):
            raise ValueError("retrieval storage inside frozen artifacts forbidden")
        self.output.mkdir(parents=True, exist_ok=False)
        self.simulations, self.runner = simulations, runner
        self.lock = RLock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="arspec-retrieval")
        self.future: Future[None] | None = None
        self.jobs: dict[str, dict[str, Any]] = {}
        self.closed = False

    @property
    def busy(self) -> bool:
        return self.future is not None and not self.future.done()

    def catalog(self) -> dict[str, Any]:
        parallel_check(self.sources)
        with self.lock:
            sources = [dict(source_id=key, status="completed") for key in self.saved]
            if self.simulations is not None:
                with self.simulations.lock:
                    sources += [
                        dict(source_id=key, status=row["status"])
                        for key, row in self.simulations.jobs.items()
                    ]
            return dict(busy=self.busy, sources=sources, runs=[dict(r) for r in self.jobs.values()])

    def source(self, source_id: str) -> Path:
        if source_id in self.saved:
            return self.saved[source_id]
        if self.simulations is not None and re.fullmatch(r"job-[0-9a-f]{16}", source_id):
            if self.simulations.view(source_id)["status"] != "completed":
                raise ValueError("completed simulation required")
            return self.simulations.output / source_id / "result"
        raise ValueError("unknown registered simulation")

    def submit(self, values: dict[str, Any]) -> dict[str, Any]:
        if (
            not isinstance(values, dict)
            or set(values) != {"source_id"}
            or not isinstance(values["source_id"], str)
        ):
            raise ValueError("only registered source_id accepted")
        with self.lock:
            if self.closed or self.busy:
                raise ValueError("retrieval queue closed or busy")
            parallel_check(self.sources)
            source = self.source(values["source_id"])
            demo = verified_demo(source)
            require_matching_spectrum_contract(
                read_json(source / "request.snapshot.json")["spectrum_request"],
                self.spectrum_contract,
            )
            job_id = "retrieval-" + uuid4().hex[:16]
            directory = self.output / job_id
            directory.mkdir(exist_ok=False)
            request = dict(
                source_id=values["source_id"],
                source_job=str(source),
                job_content_sha256=demo["content_sha256"],
                library_content_sha256=self.library_sha,
            )
            atomic_json(directory / "request.json", request)
            self.jobs[job_id] = dict(
                job_id=job_id,
                status="queued",
                created_utc=now(),
                source_id=values["source_id"],
                request_sha256=pin(directory / "request.json")["sha256"],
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
            parallel_check(self.sources)
            request = directory / "request.json"
            if pin(request)["sha256"] != self.jobs[job_id]["request_sha256"]:
                raise ValueError("queued request changed")
            values = read_json(request)
            source = self.source(values["source_id"])
            if (
                str(source) != values["source_job"]
                or verified_demo(source)["content_sha256"] != values["job_content_sha256"]
            ):
                raise ValueError("queued source identity changed")
            self.runner(source, directory / "result", self.library, self.apertures)
            result = verified_retrieval(directory / "result")
            for key in ("source_job", "job_content_sha256", "library_content_sha256"):
                if result[key] != values[key]:
                    raise ValueError("retrieval result input identity mismatch")
            if result["candidate_library"] != str(self.library):
                raise ValueError("retrieval library path changed")
            parallel_check(self.sources)
            with self.lock:
                self.jobs[job_id].update(status="completed", result_sha256=result["content_sha256"])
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
        if re.fullmatch(r"retrieval-[0-9a-f]{16}", job_id) is None or job_id not in self.jobs:
            raise ValueError("unknown retrieval job")
        parallel_check(self.sources)
        with self.lock:
            state = dict(self.jobs[job_id], artifacts=[])
        if state["status"] == "completed":
            result = verified_retrieval(self.output / job_id / "result")
            if result["content_sha256"] != state["result_sha256"]:
                raise ValueError("retrieval result identity changed")
            state.update(
                artifacts=list(ARTIFACTS),
                selected=result["selected"],
                temperature_ranking=result["temperature_ranking"],
                usable_measurements=result["usable_measurements"],
                unique_usable_pixels=result["unique_usable_pixels"],
            )
        return state

    def artifact(self, job_id: str, name: str) -> Path:
        if name not in ARTIFACTS:
            raise ValueError("non-allowlisted retrieval artifact")
        state = self.view(job_id)
        if name not in state["artifacts"]:
            raise ValueError("retrieval not completed")
        path = self.output / job_id / "result" / name
        no_links(path)
        return path

    def close(self) -> None:
        with self.lock:
            self.closed = True
        self.executor.shutdown(wait=True)
