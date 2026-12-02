"""Loopback-only submission/status UI over the immutable single-job CPU interface."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import re
import secrets
from concurrent.futures import Future, ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from threading import Lock
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

import numpy as np
import yaml
from pydantic import Field, StrictFloat, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.learn import m1_job_prediction as inference
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_instrument_job as instrument_jobs
from arspectwin.simulate import m1_instrument_scan as instrument_scans
from arspectwin.simulate import m1_job_components as components
from arspectwin.simulate import m1_job_summary as summaries
from arspectwin.simulate import m1_parameter_scan as scans
from arspectwin.simulate import m1_scan_comparison as comparison
from arspectwin.simulate import m1_width_response as widths
from arspectwin.simulate.m1_operating_sweep import M1OperatingScenario
from arspectwin.simulate.m1_simulation_job import (
    SPEC_NAME,
    STATE_NAME,
    M1SimulationJobRequest,
    _canonical,
    inspect_m1_simulation_job,
    run_m1_simulation_job,
    submit_m1_simulation_job,
)

TEMPLATES = Path(__file__).parent / "templates"
JOB_ID = re.compile(r"web-[0-9a-f]{20}\Z")
MAX_BODY_BYTES = 8192
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; "
    "form-action 'self'"
)


class M1WorkbenchInstrumentProfile(StrictModel):
    profile_id: str = Field(pattern=instrument_jobs.PROFILE_PATTERN)
    label_zh: str = Field(min_length=1, max_length=120)
    label_en: str = Field(min_length=1, max_length=120)
    workbench_config: Path


class M1WorkbenchConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(ge=1024, le=65535)
    request_template: Path
    jobs_directory: Path
    library_directory: Path | None = None
    model_registry: Path | None = None
    simulation_instrument: Path | None = None
    instrument_profiles: tuple[M1WorkbenchInstrumentProfile, ...] = Field(default=(), max_length=8)

    @model_validator(mode="after")
    def profiles_are_isolated(self) -> M1WorkbenchConfig:
        ids = [r.profile_id for r in self.instrument_profiles]
        if "reference" in ids or len(ids) != len(set(ids)):
            raise ValueError("instrument profile IDs must be unique and not reference")
        if self.simulation_instrument is not None and (
            self.instrument_profiles
            or self.model_registry is not None
            or self.library_directory is not None
        ):
            raise ValueError("instrument variants cannot borrow models/library or nest profiles")
        return self


class M1WorkbenchCaseParameters(StrictModel):
    temperature_factor: StrictFloat = Field(default=1.0, ge=0.8, le=1.2, allow_inf_nan=False)
    column_density_factor: StrictFloat = Field(default=1.0, ge=0.5, le=2.0, allow_inf_nan=False)
    width_factor: StrictFloat = Field(default=1.0, ge=0.75, le=2.0, allow_inf_nan=False)
    background_amplitude_factor: StrictFloat = Field(
        default=1.0, ge=0.5, le=1.5, allow_inf_nan=False
    )
    exposure_factor: StrictFloat = Field(default=1.25, ge=0.6, le=1.6, allow_inf_nan=False)
    response_tilt_fraction: StrictFloat | None = Field(default=None, ge=-0.15, le=0.15)
    background_slope_fraction: StrictFloat | None = Field(default=None, ge=-0.25, le=0.35)


class M1WorkbenchParameters(M1WorkbenchCaseParameters):
    noisy_replicates: int = Field(default=1, ge=0, le=3, strict=True)
    random_seed: int = Field(default=202610031, ge=0, le=2**32 - 1, strict=True)


class M1WorkbenchBatch(StrictModel):
    cases: tuple[M1WorkbenchCaseParameters, ...] = Field(min_length=1, max_length=6)
    noisy_replicates: int = Field(default=1, ge=0, le=3, strict=True)
    random_seed: int = Field(default=202610031, ge=0, le=2**32 - 1, strict=True)

    @model_validator(mode="after")
    def unique_requests(self) -> M1WorkbenchBatch:
        values = [_canonical(c.model_dump(mode="json")) for c in self.cases]
        if len(values) != len(set(values)):
            raise ValueError("duplicate normalized case requests")
        return self


def _scenarios(params: M1WorkbenchParameters | M1WorkbenchBatch) -> tuple[M1OperatingScenario, ...]:
    batch = isinstance(params, M1WorkbenchBatch)
    cases = params.cases if isinstance(params, M1WorkbenchBatch) else (params,)
    rows = [M1OperatingScenario(scenario_id="reference", group="reference")]
    for i, case in enumerate(cases):
        fields = case.model_dump(exclude={"noisy_replicates", "random_seed"})
        changed = [
            key
            for key, value in fields.items()
            if (key.endswith("_factor") and value != 1.0)
            or (key.endswith("_fraction") and value is not None)
        ]
        groups = {
            "temperature_factor": "temperature",
            "column_density_factor": "column_density",
            "width_factor": "width",
            "exposure_factor": "exposure",
        }
        group = groups.get(changed[0], "joint") if len(changed) == 1 else "joint"
        rows.append(
            M1OperatingScenario.model_validate(
                dict(
                    scenario_id=f"case_{i + 1:03d}" if batch else "requested", group=group, **fields
                )
            )
        )
    return tuple(rows)


class WorkbenchError(ValueError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _safe_file(root: Path, relative: str) -> Path:
    parts = PurePosixPath(relative)
    if not relative or parts.is_absolute() or ".." in parts.parts or "\\" in relative:
        raise WorkbenchError(404, "unknown artifact")
    path = root / relative
    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
        raise WorkbenchError(404, "unknown artifact")
    return path


def _nullable(array: Any) -> Any:
    if isinstance(array, np.ndarray):
        return _nullable(array.tolist())
    if isinstance(array, list):
        return [_nullable(value) for value in array]
    return None if isinstance(array, float) and not np.isfinite(array) else array


def workbench_source_paths(config_path: Path, template_path: Path) -> tuple[Path, ...]:
    """One ordered startup identity shared with the local preparation launcher."""
    paths = (
        config_path,
        template_path,
        Path(__file__).resolve(),
        Path(summaries.__file__).resolve(),
        Path(scans.__file__).resolve(),
        Path(components.__file__).resolve(),
        Path(widths.__file__).resolve(),
        Path(comparison.__file__).resolve(),
        *(TEMPLATES / f"m1_workbench.{extension}" for extension in ("html", "css", "js")),
        Path(instrument_jobs.__file__).resolve(),
        Path(instrument_scans.__file__).resolve(),
    )
    config = M1WorkbenchConfig.model_validate(yaml.safe_load(config_path.read_text("utf-8")))
    extra = []
    if config.simulation_instrument is not None:
        extra.append((config_path.parent / config.simulation_instrument).resolve())
    for profile in config.instrument_profiles:
        child = (config_path.parent / profile.workbench_config).resolve()
        child_config = M1WorkbenchConfig.model_validate(yaml.safe_load(child.read_text("utf-8")))
        if child_config.instrument_profiles or child_config.simulation_instrument is None:
            raise ValueError("child profile requires one instrument and cannot nest profiles")
        extra.extend(
            (
                child,
                (child.parent / child_config.request_template).resolve(),
                (child.parent / child_config.simulation_instrument).resolve(),
            )
        )
    return (*paths, *extra)


def workbench_source_identity(records: list[dict[str, str]]) -> dict[str, str]:
    return {
        "config_sha256": records[0]["sha256"],
        "request_template_sha256": records[1]["sha256"],
        "entry_sha256": "sha256:"
        + hashlib.sha256(_canonical([r["sha256"] for r in records[2:]])).hexdigest(),
    }


class M1Workbench:
    """One CPU worker per process; persisted jobs are listed, never auto-resumed."""

    def __init__(self, config_path: str | Path) -> None:
        self.config_path = Path(config_path).resolve()
        self.config = M1WorkbenchConfig.model_validate(
            yaml.safe_load(self.config_path.read_text(encoding="utf-8")),
        )
        self.template_path = (self.config_path.parent / self.config.request_template).resolve()
        self.template = M1SimulationJobRequest.model_validate(
            yaml.safe_load(self.template_path.read_text(encoding="utf-8")),
        )
        source = self.template_path.parent / self.template.operating_sweep.source_demo_directory
        self.template = self.template.model_copy(
            update={
                "operating_sweep": self.template.operating_sweep.model_copy(
                    update={
                        "source_demo_directory": source.resolve(),
                    }
                ),
            }
        )
        self.jobs_directory = (self.config_path.parent / self.config.jobs_directory).resolve()
        if self.jobs_directory.is_relative_to(source.resolve()) or source.resolve().is_relative_to(
            self.jobs_directory
        ):
            raise ValueError("managed jobs must not contain the source demo")
        self.library: Path | None = None
        self.library_hashes: dict[str, str] = {}
        if self.config.library_directory is not None:
            self.library = (self.config_path.parent / self.config.library_directory).resolve()
            if self.jobs_directory.is_relative_to(self.library) or self.library.is_relative_to(
                self.jobs_directory,
            ):
                raise ValueError("managed jobs must not overlap the frozen library")
            self.library_hashes = _read(self.library / "expanded-portal.manifest.json")[
                "output_hashes"
            ]
            self.library_hashes["expanded-portal.manifest.json"] = file_sha256(
                self.library / "expanded-portal.manifest.json",
            )
        self.source_bindings = [
            {"path": str(path), "sha256": file_sha256(path)}
            for path in workbench_source_paths(self.config_path, self.template_path)
        ]
        self.workbench_identity = workbench_source_identity(self.source_bindings)
        self.predictors = (
            inference.FrozenJobPredictors(
                (self.config_path.parent / self.config.model_registry).resolve()
            )
            if self.config.model_registry is not None
            else None
        )
        if self.predictors is not None:
            self.source_bindings.append(
                {"path": str(self.predictors.path), "sha256": file_sha256(self.predictors.path)}
            )
        self.jobs_directory.mkdir(parents=True, exist_ok=True)
        (self.jobs_directory / "requests").mkdir(exist_ok=True)
        if not (self.jobs_directory / "requests").resolve().is_relative_to(self.jobs_directory):
            raise ValueError("request staging directory escapes managed jobs")
        self.token = secrets.token_urlsafe(32)
        self._lock = Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="arspec-cpu")
        self._active: Future[dict[str, Any]] | None = None
        self._futures: dict[str, Future[dict[str, Any]]] = {}
        self._prediction_futures: dict[str, Future[dict[str, Any]]] = {}
        self._component_futures: dict[str, Future[dict[str, Any]]] = {}
        self._width_futures: dict[str, Future[dict[str, Any]]] = {}
        self.prefix = ""
        self.profile_id = "reference"
        self.instrument = None
        if self.config.simulation_instrument is not None:
            path = (self.config_path.parent / self.config.simulation_instrument).resolve()
            self.instrument = instrument_jobs._instrument(
                instrument_jobs.M1InstrumentJobRequest(
                    schema_version="1.0.0",
                    job_id="profile-configuration",
                    backend="m1_instrument_profile_cpu",
                    profile_id="profile",
                    instrument_config=path,
                    operating_sweep=self.template.operating_sweep,
                )
            )
        self._contexts: dict[str, M1Workbench] = {"reference": self}
        self.reference_instrument = None
        if self.instrument is None:
            parent = _read(source.resolve() / "m1-simulation-demo.manifest.json")
            records = [r for r in parent["source_records"] if r["role"] == "instrument_config"]
            if len(records) == 1:
                self.reference_instrument = load_general_spectrometer_config(records[0]["path"])
        self.profile_choices = [
            dict(
                profile_id="reference",
                label_zh="来源绑定基准（8192 像素）",
                label_en="Source-bound reference (8192 pixels)",
                prefix="",
            )
        ]
        try:
            for profile in self.config.instrument_profiles:
                child_path = (self.config_path.parent / profile.workbench_config).resolve()
                child_config = M1WorkbenchConfig.model_validate(
                    yaml.safe_load(child_path.read_text("utf-8"))
                )
                child_jobs = (child_path.parent / child_config.jobs_directory).resolve()
                if child_config.port != self.config.port:
                    raise ValueError("instrument profiles must share the loopback port")
                protected_models = (
                    []
                    if self.predictors is None
                    else [
                        (self.predictors.path.parent / row.directory).resolve()
                        for row in self.predictors.config.models
                    ]
                )
                for context in self._contexts.values():
                    protected = [
                        context.jobs_directory,
                        context.library,
                        context.template.operating_sweep.source_demo_directory,
                        *protected_models,
                    ]
                    if any(
                        p is not None
                        and (child_jobs.is_relative_to(p) or p.is_relative_to(child_jobs))
                        for p in protected
                    ):
                        raise ValueError("instrument profile jobs must not overlap managed sources")
                child = M1Workbench(child_path)
                child._executor.shutdown(wait=True)
                child._executor = self._executor
                child._lock = self._lock
                child.token = self.token
                child.prefix = f"/instruments/{profile.profile_id}"
                child.profile_id = profile.profile_id
                self._contexts[profile.profile_id] = child
                self.profile_choices.append(
                    dict(
                        profile_id=profile.profile_id,
                        label_zh=profile.label_zh,
                        label_en=profile.label_en,
                        prefix=child.prefix,
                    )
                )
            for context in self._contexts.values():
                context._contexts = self._contexts
                context.profile_choices = self.profile_choices
        except BaseException:
            self.close()
            raise

    @property
    def busy(self) -> bool:
        return any(c._active is not None and not c._active.done() for c in self._contexts.values())

    def close(self) -> None:
        self._executor.shutdown(wait=True, cancel_futures=False)

    def wait_for_active(self, timeout: float) -> None:
        """A bounded synchronization helper for callers/tests, not an HTTP wait endpoint."""
        for context in self._contexts.values():
            if context._active is not None:
                context._active.result(timeout=timeout)

    def metadata(self) -> dict[str, Any]:
        loaded = self.instrument or self.reference_instrument
        return {
            "schema_version": "1.0.0",
            "workbench_identity": dict(self.workbench_identity),
            "busy": self.busy,
            "profile_id": self.profile_id,
            "instrument_profiles": self.profile_choices,
            "instrument": instrument_jobs.instrument_metadata(self.profile_id, loaded)
            if loaded is not None
            else None,
            "scan_available": True,
            "defaults": M1WorkbenchParameters().model_dump(mode="json"),
            "parameter_schema": M1WorkbenchParameters.model_json_schema(),
            "batch_schema": M1WorkbenchBatch.model_json_schema(),
            "batch_max_requested_cases": 6,
            "scan_presets": scans.PRESETS,
            "scan_schema": scans.M1ScanRequest.model_json_schema(),
            "source_case_id": self.template.operating_sweep.source_case_id,
            "plot_wavelength_bounds_m": self.template.operating_sweep.plot_wavelength_bounds_m,
            "focus_wavelength_bounds_m": self.template.operating_sweep.focus_wavelength_bounds_m,
            "library_available": self.library is not None,
            "prediction_available": self.predictors is not None,
            "component_decomposition_available": self.instrument is None,
            "width_response_available": self.instrument is None,
            "scan_comparison": self.comparison_status(),
            "model_order": [r.model_id for r in self.predictors.config.models]
            if self.predictors is not None
            else [],
            "scope": (
                "simulation assumptions only; excitation temperature is not electron temperature"
            ),
        }

    def _root(self, job_id: str) -> Path:
        if not JOB_ID.fullmatch(job_id):
            raise WorkbenchError(404, "unknown job")
        root = self.jobs_directory / job_id
        if (
            root.is_symlink()
            or not root.resolve().is_relative_to(self.jobs_directory)
            or not root.is_dir()
        ):
            raise WorkbenchError(404, "unknown job")
        return root

    def status(self, job_id: str) -> dict[str, Any]:
        state = (
            inspect_m1_simulation_job(self._root(job_id))
            if self.instrument is None
            else instrument_jobs.inspect_instrument_job(self._root(job_id))
        )
        if self.instrument is not None:
            instrument_request = instrument_jobs.load_request(self._root(job_id))
            if instrument_request.profile_id != self.profile_id or (
                instrument_request.instrument_config != self.instrument.path
            ):
                raise ValueError("instrument profile/job identity mismatch")
        state = dict(state)
        future = self._futures.get(job_id)
        if future is not None and future.done() and future.exception() is not None:
            state["dispatch_error"] = str(future.exception())
        admission = _read(self._root(job_id) / "web-submission.manifest.json")
        clean = {key: value for key, value in admission.items() if key != "content_sha256"}
        kind = admission.get("request_kind", "single")
        if kind not in {"single", "batch", "scan"}:
            raise ValueError("unknown web request kind")
        params = (
            M1WorkbenchBatch.model_validate(admission["parameters"])
            if kind in {"batch", "scan"}
            else M1WorkbenchParameters.model_validate(admission["parameters"])
        )
        operating = _read(self._root(job_id) / "operating.config.json")
        if kind == "scan":
            request = scans.M1ScanRequest.model_validate(admission["scan_request"])
            if params.model_dump(mode="json") != M1WorkbenchBatch.model_validate(
                scans.scan_batch(request)
            ).model_dump(mode="json"):
                raise ValueError("scan preset/request replay mismatch")
        if (
            admission["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest()
            or admission["job_id"] != job_id
            or admission["job_input_manifest_sha256"] != state["input_manifest_sha256"]
            or operating["random_seed"] != params.random_seed
            or operating["noisy_replicates"] != params.noisy_replicates
            or operating["scenarios"] != [r.model_dump(mode="json") for r in _scenarios(params)]
        ):
            raise ValueError("web submission/request replay mismatch")
        state["web_submission"] = admission
        state["prediction"] = self.prediction_status(job_id)
        state["summaries"] = self.summary_status(job_id)
        state["scan_response"] = self.scan_response_status(job_id)
        state["components"] = self.component_status(job_id)
        state["width_response"] = self.width_response_status(job_id)
        workers = [
            self._futures.get(job_id),
            self._prediction_futures.get(job_id),
            self._component_futures.get(job_id),
            self._width_futures.get(job_id),
        ]
        state["worker_active"] = any(f is not None and not f.done() for f in workers)
        return state

    def comparison_status(self) -> dict[str, Any]:
        root = self.jobs_directory / comparison.DIRECTORY
        if not root.exists():
            return {"status": "not_requested"}
        try:
            return comparison.inspect_scan_comparison(root)
        except (OSError, ValueError, KeyError) as error:
            return dict(status="inspection_failed", error={"message": str(error)})

    def summary_status(self, job_id: str) -> dict[str, Any]:
        result = {}
        job = self._root(job_id)
        for phase, directory in (
            ("simulation", summaries.SIMULATION_DIRECTORY),
            ("prediction", summaries.PREDICTION_DIRECTORY),
        ):
            root = job / directory
            if not root.exists():
                result[phase] = {"status": "not_requested"}
                continue
            if root.is_symlink() or not root.resolve().is_relative_to(job.resolve()):
                raise WorkbenchError(409, "summary directory escapes job")
            record = summaries.inspect_job_summary(root)
            if record["job_id"] != job_id:
                raise WorkbenchError(409, "summary/job identity mismatch")
            result[phase] = record
        return result

    def summary(self, job_id: str) -> dict[str, Any]:
        state = self.status(job_id)
        for phase, directory in (
            ("prediction", summaries.PREDICTION_DIRECTORY),
            ("simulation", summaries.SIMULATION_DIRECTORY),
        ):
            if state["summaries"][phase]["status"] == "completed":
                return dict(
                    summaries.read_job_summary(self._root(job_id) / directory),
                    summary_phase=phase,
                    summary_directory=directory,
                )
        raise WorkbenchError(409, "completed saved summary required")

    def scan_response_status(self, job_id: str) -> dict[str, Any]:
        job = self._root(job_id)
        root = job / scans.DIRECTORY
        if not root.exists():
            return {"status": "not_requested"}
        if root.is_symlink() or not root.resolve().is_relative_to(job):
            raise WorkbenchError(409, "scan response directory escapes job")
        state = (
            scans.inspect_scan_response(root)
            if self.instrument is None
            else instrument_scans.inspect_instrument_scan(root)
        )
        if state["job_id"] != job_id:
            raise WorkbenchError(409, "scan response/job identity mismatch")
        if self.instrument is not None and state.get("profile_id") not in {None, self.profile_id}:
            raise WorkbenchError(409, "scan response/instrument identity mismatch")
        return state

    def scan_response(self, job_id: str) -> dict[str, Any]:
        if self.status(job_id)["scan_response"]["status"] != "completed":
            raise WorkbenchError(409, "completed saved scan response required")
        root = self._root(job_id) / scans.DIRECTORY
        return (
            scans.read_scan_response(root)
            if self.instrument is None
            else instrument_scans.read_instrument_scan(root)
        )

    def _run_simulation(self, root: Path, batch: bool, scan: bool = False) -> dict[str, Any]:
        if self.instrument is not None:
            state = instrument_jobs.run_instrument_job(root)
            if scan:
                instrument_scans.save_instrument_scan(root)
            return state
        state = run_m1_simulation_job(root)
        if batch:
            summaries.save_job_summary(root, root / summaries.SIMULATION_DIRECTORY)
        if scan:
            scans.save_scan_response(root)
        return state

    def _run_prediction(self, job: Path, output: Path) -> dict[str, Any]:
        assert self.predictors is not None
        state = inference.run_reserved_job_prediction(job, self.predictors, output)
        if _read(job / "web-submission.manifest.json").get("request_kind") in {"batch", "scan"}:
            summaries.save_job_summary(
                job, job / summaries.PREDICTION_DIRECTORY, prediction_directory=output
            )
        return state

    def prediction_status(self, job_id: str) -> dict[str, Any]:
        root = self._root(job_id) / inference.SIDECAR
        if not root.exists():
            return {"status": "not_requested"}
        if root.is_symlink() or not root.resolve().is_relative_to(self._root(job_id)):
            raise WorkbenchError(409, "prediction directory escapes job")
        state = inference.inspect_job_prediction(root)
        inputs = _read(root / inference.INPUTS)
        if state["job_id"] != job_id or inputs["job_directory"] != str(
            self._root(job_id).resolve()
        ):
            raise WorkbenchError(409, "prediction/job binding mismatch")
        future = self._prediction_futures.get(job_id)
        if future is not None and future.done() and future.exception() is not None:
            state["dispatch_error"] = str(future.exception())
        return state

    def predict(self, job_id: str, payload: Any) -> dict[str, str]:
        if payload != {} or not isinstance(payload, dict):
            raise WorkbenchError(
                422, "prediction request must be an empty object; models are fixed"
            )
        with self._lock:
            if self.predictors is None:
                raise WorkbenchError(409, "model registry not configured")
            if self.busy:
                raise WorkbenchError(409, "worker busy; retry after completion")
            for r in self.source_bindings:
                if file_sha256(r["path"]) != r["sha256"]:
                    raise WorkbenchError(409, "workbench source changed; restart before prediction")
            state = self.status(job_id)
            if state["status"] != "completed":
                raise WorkbenchError(409, "completed simulation required")
            if state["prediction"]["status"] != "not_requested":
                raise WorkbenchError(409, "prediction already reserved; no automatic overwrite")
            job = self._root(job_id)
            output = inference.reserve_job_prediction(job, self.predictors, job / inference.SIDECAR)
            self._active = self._executor.submit(self._run_prediction, job, output)
            self._prediction_futures[job_id] = self._active
            return {"job_id": job_id, "status_url": f"/api/jobs/{job_id}"}

    def predictions(self, job_id: str) -> dict[str, Any]:
        if self.status(job_id)["prediction"]["status"] != "completed":
            raise WorkbenchError(409, "completed predictions required")
        return inference.read_job_prediction(self._root(job_id) / inference.SIDECAR)

    def component_status(self, job_id: str) -> dict[str, Any]:
        job = self._root(job_id)
        root = job / components.DIRECTORY
        if not root.exists():
            return {"status": "not_requested"}
        if root.is_symlink() or not root.resolve().is_relative_to(job):
            raise WorkbenchError(409, "component directory escapes job")
        state = components.inspect_job_components(root)
        if state["job_id"] != job_id or state["job_directory"] != str(job.resolve()):
            raise WorkbenchError(409, "component/job binding mismatch")
        future = self._component_futures.get(job_id)
        if future is not None and future.done() and future.exception() is not None:
            state["dispatch_error"] = str(future.exception())
        return state

    def decompose(self, job_id: str, payload: Any) -> dict[str, str]:
        if self.instrument is not None:
            raise WorkbenchError(409, "instrument-profile component interface not enabled")
        if not isinstance(payload, dict) or payload != {}:
            raise WorkbenchError(422, "component request must be empty; source terms are fixed")
        with self._lock:
            if self.busy:
                raise WorkbenchError(409, "worker busy; retry after completion")
            for r in self.source_bindings:
                if file_sha256(r["path"]) != r["sha256"]:
                    raise WorkbenchError(
                        409, "workbench source changed; restart before decomposition"
                    )
            state = self.status(job_id)
            if state["status"] != "completed":
                raise WorkbenchError(409, "completed simulation required")
            if state["components"]["status"] != "not_requested":
                raise WorkbenchError(409, "components already reserved; no overwrite")
            job = self._root(job_id)
            output = components.reserve_job_components(job)
            self._active = self._executor.submit(
                components.run_reserved_job_components, job, output
            )
            self._component_futures[job_id] = self._active
            return {"job_id": job_id, "status_url": f"/api/jobs/{job_id}"}

    def component_data(self, job_id: str) -> dict[str, Any]:
        if self.status(job_id)["components"]["status"] != "completed":
            raise WorkbenchError(409, "completed saved components required")
        return components.read_job_components(self._root(job_id) / components.DIRECTORY)

    def width_response_status(self, job_id: str) -> dict[str, Any]:
        job = self._root(job_id)
        root = job / widths.DIRECTORY
        if not root.exists():
            return {"status": "not_requested"}
        if root.is_symlink() or not root.resolve().is_relative_to(job):
            raise WorkbenchError(409, "width response directory escapes job")
        state = widths.inspect_width_response(root)
        if state["job_id"] != job_id or state["job_directory"] != str(job.resolve()):
            raise WorkbenchError(409, "width response/job identity mismatch")
        future = self._width_futures.get(job_id)
        if future is not None and future.done() and future.exception() is not None:
            state["dispatch_error"] = str(future.exception())
        return state

    def make_width_response(self, job_id: str, payload: Any) -> dict[str, str]:
        if self.instrument is not None:
            raise WorkbenchError(409, "instrument-profile width interface not enabled")
        if not isinstance(payload, dict) or payload != {}:
            raise WorkbenchError(422, "width request must be empty; no fitting parameters")
        with self._lock:
            if self.busy:
                raise WorkbenchError(409, "worker busy; retry after completion")
            for record in self.source_bindings:
                if file_sha256(record["path"]) != record["sha256"]:
                    raise WorkbenchError(
                        409, "workbench source changed; restart before width analysis"
                    )
            state = self.status(job_id)
            if state["status"] != "completed" or state["components"]["status"] != "completed":
                raise WorkbenchError(409, "completed simulation and source components required")
            if state["web_submission"].get("scan_request", {}).get("axis") != "width":
                raise WorkbenchError(409, "pure preset width scan required")
            if state["width_response"]["status"] != "not_requested":
                raise WorkbenchError(409, "width response already reserved; no overwrite")
            job = self._root(job_id)
            output = widths.reserve_width_response(job)
            self._active = self._executor.submit(widths.run_reserved_width_response, job, output)
            self._width_futures[job_id] = self._active
            return {"job_id": job_id, "status_url": f"/api/jobs/{job_id}"}

    def width_response_data(self, job_id: str) -> dict[str, Any]:
        if self.status(job_id)["width_response"]["status"] != "completed":
            raise WorkbenchError(409, "completed saved width response required")
        return widths.read_width_response(self._root(job_id) / widths.DIRECTORY)

    def list_jobs(self) -> list[dict[str, Any]]:
        records = []
        for root in sorted(self.jobs_directory.glob("web-*"), reverse=True):
            if not JOB_ID.fullmatch(root.name):
                continue
            try:
                state = self.status(root.name)
                records.append(
                    {key: state[key] for key in ("job_id", "status", "duration_s", "error")}
                )
            except (OSError, ValueError, KeyError) as error:
                records.append(
                    {
                        "job_id": root.name,
                        "status": "inspection_failed",
                        "duration_s": None,
                        "error": {"message": str(error)},
                    }
                )
        return records

    def submit(self, payload: Any) -> dict[str, str]:
        params = M1WorkbenchParameters.model_validate(payload)
        return self._submit(params)

    def submit_batch(self, payload: Any) -> dict[str, str]:
        return self._submit(M1WorkbenchBatch.model_validate(payload))

    def submit_scan(self, payload: Any) -> dict[str, str]:
        request = scans.M1ScanRequest.model_validate(payload)
        return self._submit(M1WorkbenchBatch.model_validate(scans.scan_batch(request)), request)

    def _submit(
        self,
        params: M1WorkbenchParameters | M1WorkbenchBatch,
        scan_request: scans.M1ScanRequest | None = None,
    ) -> dict[str, str]:
        with self._lock:
            if self.busy:
                raise WorkbenchError(
                    409, "CPU worker busy; current job is retained, retry after completion"
                )
            for record in self.source_bindings:
                if file_sha256(record["path"]) != record["sha256"]:
                    raise WorkbenchError(409, "workbench source changed; restart before submission")
            job_id = "web-" + secrets.token_hex(10)
            request = self.template.model_copy(
                update={
                    "job_id": job_id,
                    "operating_sweep": self.template.operating_sweep.model_copy(
                        update={
                            "sweep_id": job_id,
                            "random_seed": params.random_seed,
                            "noisy_replicates": params.noisy_replicates,
                            "scenarios": _scenarios(params),
                        }
                    ),
                }
            )
            normalized = request.model_dump(mode="json")
            if self.instrument is not None:
                normalized.update(
                    backend="m1_instrument_profile_cpu",
                    profile_id=self.profile_id,
                    instrument_config=str(self.instrument.path),
                )
                instrument_jobs.M1InstrumentJobRequest.model_validate(normalized)
            else:
                M1SimulationJobRequest.model_validate(normalized)
            origin = self.jobs_directory / "requests" / f"{job_id}.yaml"
            with origin.open("xb") as stream:
                stream.write(_canonical(normalized) + b"\n")
            root = (
                submit_m1_simulation_job(origin, self.jobs_directory / job_id)
                if self.instrument is None
                else instrument_jobs.submit_instrument_job(origin, self.jobs_directory / job_id)
            )
            admission = {
                "schema_version": "1.0.0",
                "job_id": job_id,
                "parameters": params.model_dump(mode="json"),
                "request_kind": "scan"
                if scan_request is not None
                else "batch"
                if isinstance(params, M1WorkbenchBatch)
                else "single",
                "source_bindings": self.source_bindings,
                "job_input_manifest_sha256": file_sha256(root / SPEC_NAME),
                "scope": "bounded local simulation request; no fitting or retraining",
            }
            if scan_request is not None:
                admission["scan_request"] = scan_request.model_dump(mode="json")
            admission["content_sha256"] = (
                "sha256:" + hashlib.sha256(_canonical(admission)).hexdigest()
            )
            (root / "web-submission.manifest.json").write_bytes(_canonical(admission) + b"\n")
            self._active = self._executor.submit(
                self._run_simulation,
                root,
                isinstance(params, M1WorkbenchBatch),
                scan_request is not None,
            )
            self._futures[job_id] = self._active
            return {"job_id": job_id, "status_url": f"{self.prefix}/api/jobs/{job_id}"}

    def spectra(self, job_id: str) -> dict[str, Any]:
        state = self.status(job_id)
        if state["status"] != "completed":
            raise WorkbenchError(409, "spectra available only for completed, checked artifacts")
        root = self._root(job_id) / "outputs"
        manifest = _read(root / "m1-operating-sweep.manifest.json")
        with np.load(root / "m1-operating-sweep.npz", allow_pickle=False) as arrays:
            data = {
                key: _nullable(arrays[key])
                for key in (
                    "pixel_centers_m",
                    "cpu_expected_counts",
                    "sampled_counts",
                    "usable_mask",
                    "saturated_mask",
                )
            }
        return dict(
            data,
            case_records=manifest["case_records"],
            sample_records=manifest["sample_records"],
            plot_wavelength_bounds_m=manifest["config"]["plot_wavelength_bounds_m"],
            focus_wavelength_bounds_m=manifest["config"]["focus_wavelength_bounds_m"],
        )

    def file(self, route: str) -> tuple[bytes, str]:
        if route.startswith("/scan-comparison/"):
            root = self.jobs_directory / comparison.DIRECTORY
            if not root.exists():
                raise WorkbenchError(404, "saved scan comparison not available")
            state = comparison.inspect_scan_comparison(root)
            name = route.removeprefix("/scan-comparison/")
            if name not in {comparison.STATE, *state["artifacts"]}:
                raise WorkbenchError(404, "unknown comparison artifact")
            path = _safe_file(root, name)
            return path.read_bytes(), mimetypes.guess_type(path.name)[
                0
            ] or "application/octet-stream"
        if route in {"/", "/index.zh.html", "/index.en.html"}:
            language = "en" if route.endswith("en.html") else "zh"
            text = (TEMPLATES / "m1_workbench.html").read_text(encoding="utf-8")
            return text.replace("{{LANG}}", language).replace("{{TOKEN}}", self.token).replace(
                "{{PREFIX}}", self.prefix
            ).encode(), "text/html"
        if route in {"/assets/workbench.css", "/assets/workbench.js"}:
            extension = route.rsplit(".", 1)[1]
            return (TEMPLATES / f"m1_workbench.{extension}").read_bytes(), (
                "text/css" if extension == "css" else "text/javascript"
            )
        if route.startswith("/library/") and self.library is not None:
            relative = route.removeprefix("/library/")
            if relative not in self.library_hashes:
                raise WorkbenchError(404, "unknown library artifact")
            path = _safe_file(self.library, relative)
            if file_sha256(path) != self.library_hashes[relative]:
                raise WorkbenchError(409, "library artifact hash mismatch")
        elif route.startswith("/jobs/"):
            pieces = route.removeprefix("/jobs/").split("/", 1)
            if len(pieces) != 2:
                raise WorkbenchError(404, "unknown artifact")
            job_id, relative = pieces
            state = self.status(job_id)
            allowed = {"request.yaml", STATE_NAME, SPEC_NAME, "web-submission.manifest.json"}
            allowed.update(row["path"] for row in state["artifacts"])
            if state["width_response"]["status"] != "not_requested":
                allowed.update(
                    f"{widths.DIRECTORY}/{name}"
                    for name in (widths.STATE, widths.INPUTS, *state["width_response"]["artifacts"])
                )
            if state["components"]["status"] != "not_requested":
                allowed.update(
                    f"{components.DIRECTORY}/{name}"
                    for name in (
                        components.STATE,
                        components.INPUTS,
                        *state["components"]["artifacts"],
                    )
                )
            if state["scan_response"]["status"] != "not_requested":
                allowed.update(
                    f"{scans.DIRECTORY}/{name}"
                    for name in (scans.STATE, *state["scan_response"]["artifacts"])
                )
            for phase, directory in (
                ("simulation", summaries.SIMULATION_DIRECTORY),
                ("prediction", summaries.PREDICTION_DIRECTORY),
            ):
                if state["summaries"][phase]["status"] != "not_requested":
                    allowed.update(
                        f"{directory}/{name}"
                        for name in (summaries.STATE, *state["summaries"][phase]["artifacts"])
                    )
            if state["prediction"]["status"] != "not_requested":
                allowed.update(
                    f"{inference.SIDECAR}/{name}"
                    for name in (
                        inference.STATE,
                        inference.INPUTS,
                        *state["prediction"]["artifacts"],
                    )
                )
            if relative not in allowed:
                raise WorkbenchError(404, "unknown job artifact")
            path = _safe_file(self._root(job_id), relative)
        else:
            raise WorkbenchError(404, "unknown route")
        return path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream"


class WorkbenchHTTPServer(ThreadingHTTPServer):
    app: M1Workbench
    daemon_threads = True


class _Handler(BaseHTTPRequestHandler):
    server: WorkbenchHTTPServer

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(10.0)

    def log_message(self, format: str, *args: Any) -> None:
        # Do not log capabilities, submitted data or arbitrary request paths.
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

    def _route(self, *, write: bool) -> str:
        authority = f"127.0.0.1:{self.server.server_address[1]}"
        if self.headers.get_all("Host") != [authority]:
            raise WorkbenchError(403, "exact loopback Host required")
        if self.headers.get("Sec-Fetch-Site", "none") not in {"none", "same-origin"}:
            raise WorkbenchError(403, "cross-site requests blocked")
        if write and (
            self.headers.get_all("Origin") != [f"http://{authority}"]
            or not secrets.compare_digest(
                self.headers.get("X-ArSpec-Token", ""), self.server.app.token
            )
        ):
            raise WorkbenchError(403, "same-origin capability required")
        split = urlsplit(self.path)
        if split.query or split.fragment or split.scheme or split.netloc:
            raise WorkbenchError(404, "unknown route")
        return unquote(split.path, errors="strict")

    def _context(self, route: str) -> tuple[M1Workbench, str]:
        app = self.server.app
        if route.startswith("/instruments/"):
            pieces = route.removeprefix("/instruments/").split("/", 1)
            if len(pieces) != 2 or pieces[0] == "reference" or pieces[0] not in app._contexts:
                raise WorkbenchError(404, "unknown instrument profile")
            return app._contexts[pieces[0]], "/" + pieces[1]
        return app, route

    def do_GET(self) -> None:
        try:
            app, route = self._context(self._route(write=False))
            if route == "/api/meta":
                result: Any = app.metadata()
            elif route == "/api/jobs":
                result = app.list_jobs()
            elif route == "/api/scan-comparison":
                result = app.comparison_status()
            elif route.startswith("/api/jobs/"):
                pieces = route.removeprefix("/api/jobs/").split("/")
                if len(pieces) == 1:
                    result = app.status(pieces[0])
                elif len(pieces) == 2 and pieces[1] == "spectra":
                    result = app.spectra(pieces[0])
                elif len(pieces) == 2 and pieces[1] == "predictions":
                    result = app.predictions(pieces[0])
                elif len(pieces) == 2 and pieces[1] == "summary":
                    result = app.summary(pieces[0])
                elif len(pieces) == 2 and pieces[1] == "scan-response":
                    result = app.scan_response(pieces[0])
                elif len(pieces) == 2 and pieces[1] == "components":
                    result = app.component_data(pieces[0])
                elif len(pieces) == 2 and pieces[1] == "width-response":
                    result = app.width_response_data(pieces[0])
                else:
                    raise WorkbenchError(404, "unknown route")
            else:
                body, mime = app.file(route)
                self._send(200, body, mime)
                return
            self._send(200, _canonical(result))
        except (OSError, ValueError, KeyError) as error:
            self._send(getattr(error, "status", 422), _canonical({"error": str(error)}))

    def do_POST(self) -> None:
        consumed = False
        try:
            app, route = self._context(self._route(write=True))
            parts = route.removeprefix("/api/jobs/").split("/")
            prediction_route = (
                route.startswith("/api/jobs/") and len(parts) == 2 and parts[1] == "predict"
            )
            component_route = (
                route.startswith("/api/jobs/") and len(parts) == 2 and parts[1] == "components"
            )
            width_route = (
                route.startswith("/api/jobs/") and len(parts) == 2 and parts[1] == "width-response"
            )
            if route not in {"/api/jobs", "/api/batches", "/api/scans"} and not (
                prediction_route or component_route or width_route
            ):
                raise WorkbenchError(404, "unknown route")
            if self.headers.get("Content-Type") != "application/json" or self.headers.get(
                "Transfer-Encoding"
            ):
                raise WorkbenchError(415, "plain application/json required")
            if len(self.headers.get_all("Content-Length", [])) != 1:
                raise WorkbenchError(411, "one Content-Length required")
            size = int(self.headers["Content-Length"])
            if not 0 < size <= MAX_BODY_BYTES:
                raise WorkbenchError(413, "request body too large or empty")
            body = self.rfile.read(size)
            consumed = True

            def reject_constant(value: str) -> None:
                raise WorkbenchError(422, "nonfinite JSON numbers forbidden")

            payload = json.loads(body, parse_constant=reject_constant)
            result = (
                app.predict(parts[0], payload)
                if prediction_route
                else app.decompose(parts[0], payload)
                if component_route
                else app.make_width_response(parts[0], payload)
                if width_route
                else app.submit_batch(payload)
                if route == "/api/batches"
                else app.submit_scan(payload)
                if route == "/api/scans"
                else app.submit(payload)
            )
            self._send(202, _canonical(result))
        except (OSError, ValueError, KeyError) as error:
            # Closing a Windows socket with unread small request bytes can reset the
            # connection before the client receives the rejection. Drain only a bounded,
            # plainly framed body; never parse or admit rejected content.
            if not consumed and not self.headers.get("Transfer-Encoding"):
                lengths = self.headers.get_all("Content-Length", [])
                if len(lengths) == 1:
                    try:
                        pending = int(lengths[0])
                        if 0 < pending <= 2 * MAX_BODY_BYTES:
                            self.rfile.read(pending)
                    except (OSError, ValueError):
                        pass
            self._send(getattr(error, "status", 422), _canonical({"error": str(error)}))


def create_workbench_server(app: M1Workbench, *, port: int | None = None) -> WorkbenchHTTPServer:
    server = WorkbenchHTTPServer(("127.0.0.1", app.config.port if port is None else port), _Handler)
    server.app = app
    return server


def serve_m1_workbench(config_path: str | Path) -> None:
    app = M1Workbench(config_path)
    try:
        server = create_workbench_server(app)
        print(
            f"ArSpecTwin local workbench: http://127.0.0.1:{server.server_address[1]}/index.zh.html",
            flush=True,
        )
        print("Loopback only; Ctrl+C stops admission and waits for the active CPU job.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Stopping admission; preserving and finishing the active job.", flush=True)
        finally:
            server.server_close()
    finally:
        app.close()
