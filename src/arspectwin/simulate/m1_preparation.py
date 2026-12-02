"""Repository-local delivery readiness and startup; no physics or task replay."""

from __future__ import annotations

import hashlib
import http.client
import json
import socket
import sys
from collections import Counter
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import yaml

from arspectwin.atomic import file_sha256
from arspectwin.learn.m1_job_prediction import JobModelRegistry
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_scan_comparison import DIRECTORY, read_scan_comparison
from arspectwin.simulate.m1_simulation_demo import MANIFEST_NAME as DEMO_MANIFEST
from arspectwin.simulate.m1_simulation_job import M1SimulationJobRequest, _canonical
from arspectwin.simulate.m1_workbench import (
    JOB_ID,
    TEMPLATES,
    M1WorkbenchConfig,
    serve_m1_workbench,
    workbench_source_identity,
    workbench_source_paths,
)

PAGE_STEMS = ("m1_expanded_portal", "m1_workbench", "m1_scan_comparison")
MODEL_MANIFESTS = {
    "pixel_ridge": "m1-ridge.manifest.json",
    "summary_ridge": "m1-summary-ridge.manifest.json",
    "branch_ablation": "m1-branch-ablation.manifest.json",
}


class M1PreparationConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    workbench_config: Path
    require_saved_comparison: bool = True


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def _bind(path: Path, records: dict[str, dict[str, str]], expected: str | None = None) -> None:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or symlink input: {path}")
    path = path.resolve()
    digest = file_sha256(path)
    prior = records.get(str(path))
    if (expected is not None and digest != expected) or (
        prior is not None and prior["sha256"] != digest
    ):
        raise ValueError(f"hash mismatch: {path}")
    records[str(path)] = dict(path=str(path), sha256=digest)


def check_manifest_tree(
    manifest: Path,
    bindings: dict[str, dict[str, str]],
    _visited: set[str] | None = None,
) -> None:
    """Check recorded file identities only; never load arrays or run model validators."""
    visited = set() if _visited is None else _visited
    _bind(manifest, bindings)
    key = str(manifest.resolve())
    if key in visited:
        return
    visited.add(key)
    payload = _read(manifest)
    for relative, digest in payload.get("output_hashes", {}).items():
        name = PurePosixPath(relative)
        target = manifest.parent / relative
        if (
            name.is_absolute()
            or ".." in name.parts
            or "\\" in relative
            or not target.resolve().is_relative_to(manifest.parent.resolve())
        ):
            raise ValueError("manifest output escape")
        _bind(target, bindings, digest)
    records = [*payload.get("source_records", []), *payload.get("ablation_figures", [])]
    for record in records:
        path = Path(record.get("path", record.get("source_path", "")))
        _bind(path, bindings, record["sha256"])
        if path.name.endswith(".manifest.json"):
            check_manifest_tree(path, bindings, visited)


def _runtime() -> dict[str, Any]:
    if not (3, 12) <= sys.version_info[:2] < (3, 14):
        raise ValueError("Python >=3.12,<3.14 required")
    return dict(
        python=sys.version.split()[0],
        executable=sys.executable,
        packages={
            name: version(name)
            for name in (
                "arspectwin",
                "numpy",
                "scipy",
                "matplotlib",
                "pydantic",
                "PyYAML",
                "typer",
            )
        },
    )


def _inventory(root: Path) -> list[dict[str, Any]]:
    rows = []
    for job in sorted(root.glob("web-*")):
        row: dict[str, Any] = dict(job_id=job.name, path=str(job.resolve()))
        try:
            if job.is_symlink() or not JOB_ID.fullmatch(job.name):
                raise ValueError("invalid or symlink job directory")
            state = _read(job / "job.state.json")
            clean = {k: v for k, v in state.items() if k != "content_sha256"}
            if (
                state["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest()
                or state["job_id"] != job.name
            ):
                raise ValueError("job state checksum/identity mismatch")
            row.update(status=state["status"], error=state.get("error"), result=state.get("result"))
        except (OSError, ValueError, KeyError, TypeError) as error:
            row.update(status="inspection_failed", error=dict(message=str(error)))
        rows.append(row)
    return rows


def inspect_m1_preparation(config_path: str | Path) -> dict[str, Any]:
    """Return all preparation checks without creating directories or claiming any job."""
    origin = Path(config_path).resolve()
    report: dict[str, Any] = dict(
        schema_version="1.0.0",
        method="local_saved_result_preparation_not_release",
        created_utc=datetime.now(UTC).isoformat(),
        config_path=str(origin),
        checks=[],
        jobs=[],
        protected_directories=[],
        source_bindings=[],
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
        scope=(
            "Local simulation preparation only; not a portable data package or scientific release"
        ),
    )
    bindings: dict[str, dict[str, str]] = {}

    def check(check_id: str, action: Any) -> Any:
        try:
            value = action()
            report["checks"].append(dict(check_id=check_id, status="ready"))
            return value
        except (OSError, ValueError, KeyError, TypeError, LookupError) as error:
            report["checks"].append(
                dict(
                    check_id=check_id,
                    status="blocked",
                    error=dict(type=type(error).__name__, message=str(error)),
                )
            )
            return None

    report["runtime"] = check("runtime", _runtime)

    def configuration() -> tuple[M1PreparationConfig, Path, M1WorkbenchConfig]:
        _bind(origin, bindings)
        config = M1PreparationConfig.model_validate(yaml.safe_load(origin.read_text("utf-8-sig")))
        web_path = origin.parent / config.workbench_config
        _bind(web_path, bindings)
        web = M1WorkbenchConfig.model_validate(yaml.safe_load(web_path.read_text("utf-8-sig")))
        return config, web_path.resolve(), web

    configured = check("configuration", configuration)
    if configured is None:
        report.update(status="blocked", source_bindings=list(bindings.values()))
        return report
    config, web_path, web = configured
    jobs = (web_path.parent / web.jobs_directory).resolve()
    request_path = (web_path.parent / web.request_template).resolve()
    report.update(
        workbench_config_path=str(web_path),
        jobs_directory=str(jobs),
        urls={
            name: f"http://127.0.0.1:{web.port}/{relative}"
            for name, relative in (
                ("workbench_zh", "index.zh.html"),
                ("workbench_en", "index.en.html"),
                ("comparison_zh", "scan-comparison/index.zh.html"),
                ("comparison_en", "scan-comparison/index.en.html"),
            )
        },
        workbench_identity=dict(config_sha256=file_sha256(web_path), request_template_sha256=None),
        port=web.port,
    )
    protected = [jobs]

    def request_source() -> None:
        _bind(request_path, bindings)
        report["workbench_identity"]["request_template_sha256"] = file_sha256(request_path)
        request = M1SimulationJobRequest.model_validate(
            yaml.safe_load(request_path.read_text("utf-8-sig")),
        )
        source = (request_path.parent / request.operating_sweep.source_demo_directory).resolve()
        protected.append(source)
        if jobs.is_relative_to(source) or source.is_relative_to(jobs):
            raise ValueError("managed jobs/source overlap")
        report["source_demo_directory"] = str(source)
        check_manifest_tree(source / DEMO_MANIFEST, bindings)

    check("source_demo", request_source)

    def entry() -> None:
        _bind(Path(__file__), bindings)
        records = []
        for path in workbench_source_paths(web_path, request_path):
            _bind(path, bindings)
            records.append(bindings[str(path.resolve())])
        report["workbench_identity"] = workbench_source_identity(records)

    check("entry_implementation", entry)

    def resources() -> None:
        for stem in PAGE_STEMS:
            for ext in ("html", "css", "js"):
                _bind(TEMPLATES / f"{stem}.{ext}", bindings)

    check("page_resources", resources)
    if web.library_directory is not None:

        def library() -> None:
            root = (web_path.parent / web.library_directory).resolve()
            protected.append(root)
            if jobs.is_relative_to(root) or root.is_relative_to(jobs):
                raise ValueError("managed jobs/library overlap")
            report["library_directory"] = str(root)
            check_manifest_tree(root / "expanded-portal.manifest.json", bindings)

        check("saved_library", library)
    if web.model_registry is not None:

        def models() -> None:
            registry = (web_path.parent / web.model_registry).resolve()
            _bind(registry, bindings)
            registered = JobModelRegistry.model_validate(
                yaml.safe_load(registry.read_text("utf-8"))
            )
            rows = []
            for model in registered.models:
                root = (registry.parent / model.directory).resolve()
                protected.append(root)
                manifest = root / MODEL_MANIFESTS[model.kind]
                check_manifest_tree(manifest, bindings)
                payload = _read(manifest)
                arm = model.arm or payload.get("selected_arm")
                weight = (
                    "model.npz"
                    if model.kind == "pixel_ridge"
                    else "summary-model.npz"
                    if model.kind == "summary_ridge"
                    else f"model-{arm}.npz"
                )
                if weight not in payload["output_hashes"]:
                    raise ValueError("selected model weights not hash-listed")
                rows.append(
                    dict(
                        model_id=model.model_id,
                        kind=model.kind,
                        directory=str(root),
                        arm=arm,
                        readiness="saved_files_only_not_prediction_replay",
                    )
                )
            report["models"] = rows

        check("saved_models", models)

    def comparison() -> None:
        root = jobs / DIRECTORY
        if not root.exists() and not config.require_saved_comparison:
            report["comparison"] = dict(status="not_requested")
            return
        payload = read_scan_comparison(root)
        manifest = _read(root / "scan-comparison.manifest.json")
        _bind(root / "scan-comparison.state.json", bindings)
        _bind(root / "scan-comparison.manifest.json", bindings)
        for record in manifest["source_bindings"]:
            _bind(Path(record["path"]), bindings, record["sha256"])
        for relative, digest in manifest["output_hashes"].items():
            _bind(root / relative, bindings, digest)
        report["comparison"] = dict(
            status="completed",
            directory=str(root),
            **{
                key: payload[key] for key in ("case_count", "window_count", "recorded_sample_count")
            },
            atomic_sources=[
                dict(
                    axis=s["axis"],
                    sources=s["atomic_sources"],
                    selection_review_status=s["selection_review_status"],
                )
                for s in payload["scans"]
            ],
        )

    check("saved_comparison", comparison)
    if web.instrument_profiles:

        def profiles() -> None:
            from arspectwin.simulate.m1_instrument_job import (
                M1InstrumentJobRequest,
                _instrument,
                instrument_metadata,
            )

            rows = []
            for profile in web.instrument_profiles:
                child_path = (web_path.parent / profile.workbench_config).resolve()
                child = M1WorkbenchConfig.model_validate(
                    yaml.safe_load(child_path.read_text("utf-8"))
                )
                if (
                    child.instrument_profiles
                    or child.simulation_instrument is None
                    or child.port != web.port
                ):
                    raise ValueError("instrument profile must be a non-nested loopback context")
                child_jobs = (child_path.parent / child.jobs_directory).resolve()
                if any(
                    child_jobs.is_relative_to(p) or p.is_relative_to(child_jobs) for p in protected
                ):
                    raise ValueError("instrument profile jobs overlap protected directories")
                protected.append(child_jobs)
                template_path = (child_path.parent / child.request_template).resolve()
                template = M1SimulationJobRequest.model_validate(
                    yaml.safe_load(template_path.read_text("utf-8"))
                )
                source = (
                    template_path.parent / template.operating_sweep.source_demo_directory
                ).resolve()
                if child_jobs.is_relative_to(source) or source.is_relative_to(child_jobs):
                    raise ValueError("instrument profile jobs overlap their source demo")
                protected.append(source)
                check_manifest_tree(source / DEMO_MANIFEST, bindings)
                instrument_path = (child_path.parent / child.simulation_instrument).resolve()
                _bind(instrument_path, bindings)
                loaded = _instrument(
                    M1InstrumentJobRequest(
                        schema_version="1.0.0",
                        job_id="preparation-profile",
                        backend="m1_instrument_profile_cpu",
                        profile_id=profile.profile_id,
                        instrument_config=instrument_path,
                        operating_sweep=template.operating_sweep,
                    )
                )
                rows.append(
                    dict(
                        **instrument_metadata(profile.profile_id, loaded),
                        jobs_directory=str(child_jobs),
                        jobs=_inventory(child_jobs),
                        prediction_available=False,
                    )
                )
            report["instrument_profiles"] = rows

        check("instrument_profiles", profiles)
    report["jobs"] = _inventory(jobs)
    report["job_status_counts"] = dict(Counter(r["status"] for r in report["jobs"]))
    report["protected_directories"] = [str(p) for p in protected]
    report["source_bindings"] = list(bindings.values())
    report["status"] = (
        "ready_to_start" if all(c["status"] == "ready" for c in report["checks"]) else "blocked"
    )
    return report


def write_preparation_report(report: dict[str, Any], path: str | Path) -> Path:
    """Save a new preparation snapshot, not inside scientific inputs/jobs and never overwrite."""
    target = Path(path).resolve()
    if any(target.is_relative_to(Path(p)) for p in report["protected_directories"]):
        raise ValueError("report target is inside protected scientific directory")
    for record in report["source_bindings"]:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("source changed since preparation inspection")
    target.parent.mkdir(parents=True, exist_ok=True)
    frozen = dict(report)
    frozen["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(frozen)).hexdigest()
    with target.open("xb") as stream:
        stream.write(_canonical(frozen) + b"\n")
    return target


def probe_workbench(report: dict[str, Any]) -> dict[str, Any]:
    """Probe only the configured numeric-loopback endpoint; never send a write request."""
    # Windows can time out a connection to an empty port before reporting refusal.
    # An exclusive bind avoids treating that timeout as an occupied service.
    try:
        with socket.socket() as listener:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind(("127.0.0.1", report["port"]))
        return dict(status="available")
    except OSError:
        pass
    connection = http.client.HTTPConnection("127.0.0.1", report["port"], timeout=2)
    try:
        connection.request("GET", "/api/meta")
        response = connection.getresponse()
        raw = response.read(65537)
        if response.status != 200 or len(raw) > 65536:
            return dict(status="unverified")
        metadata = json.loads(raw)
        if metadata.get("workbench_identity") != report["workbench_identity"]:
            return dict(status="unverified")
        return dict(status="matching", busy=bool(metadata.get("busy", False)))
    except (OSError, ValueError, http.client.HTTPException, AttributeError):
        return dict(status="unverified")
    finally:
        connection.close()


def start_m1_preparation(report: dict[str, Any]) -> dict[str, Any]:
    """Reuse a matching service or run the existing foreground server, without new jobs."""
    if report["status"] != "ready_to_start":
        raise ValueError("preparation blocked; inspect recorded checks")
    for record in report["source_bindings"]:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("source changed since preparation inspection")
    listener = probe_workbench(report)
    if listener["status"] == "matching":
        return dict(status="reused", busy=listener["busy"])
    if listener["status"] != "available":
        raise ValueError(
            "configured port occupied by an unverified listener; no process was stopped"
        )
    serve_m1_workbench(Path(report["workbench_config_path"]))
    return dict(status="stopped")
