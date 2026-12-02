"""Durable, run-once CPU jobs around the unchanged M1 operating-sweep backend."""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import yaml
from pydantic import Field

from arspectwin import __version__
from arspectwin.atomic import file_sha256
from arspectwin.atomic_io import replace_with_retry
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_operating_sweep as operating_module
from arspectwin.simulate.m1_operating_sweep import (
    MANIFEST_NAME as SWEEP_MANIFEST,
)
from arspectwin.simulate.m1_operating_sweep import (
    M1OperatingSweepConfig,
    build_m1_operating_sweep,
    validate_m1_operating_sweep,
    write_m1_operating_sweep,
)
from arspectwin.simulate.m1_simulation_demo import MANIFEST_NAME as DEMO_MANIFEST

STATE_NAME = "job.state.json"
SPEC_NAME = "job.inputs.manifest.json"
CLAIM_NAME = "runner.claim.json"
METHOD = "durable_run_once_m1_operating_sweep_cpu"
SNAPSHOTS = ("request.yaml", "request.resolved.json", "operating.config.json")


class M1SimulationJobRequest(StrictModel):
    schema_version: Literal["1.0.0"]
    job_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    backend: Literal["m1_operating_sweep_cpu"]
    operating_sweep: M1OperatingSweepConfig


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _read(path: Path) -> dict[str, Any]:
    value: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("job JSON must be a mapping")
    return value


def _write_state(root: Path, state: dict[str, Any]) -> None:
    """Atomic single-worker checkpoint; the previous committed state survives a short write."""
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    state["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest()
    temporary = root / "job.state.pending.json"
    # This fixed path is inside the claimed job. It is never a general cleanup target.
    with temporary.open("wb") as stream:
        stream.write(_canonical(state) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    replace_with_retry(temporary, root / STATE_NAME)


def _resolved(request: M1SimulationJobRequest, origin: Path) -> M1SimulationJobRequest:
    sweep = request.operating_sweep.model_copy(
        update={
            "source_demo_directory": (
                origin.parent / request.operating_sweep.source_demo_directory
            ).resolve(),
        }
    )
    return request.model_copy(update={"operating_sweep": sweep})


def _assert_sources(spec: dict[str, Any]) -> None:
    for record in spec["source_bindings"]:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError(f"job source hash mismatch: {record['role']}")


def submit_m1_simulation_job(request_path: str | Path, directory: str | Path) -> Path:
    """Freeze a request and current source identities; do not generate any spectrum."""
    root, origin = Path(directory).resolve(), Path(request_path).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite simulation job: {root}")
    raw = origin.read_bytes()
    request = M1SimulationJobRequest.model_validate(yaml.safe_load(raw.decode("utf-8-sig")))
    normalized = _resolved(request, origin)
    parent_path = normalized.operating_sweep.source_demo_directory / DEMO_MANIFEST
    parent = _read(parent_path)
    bindings = [
        {
            "role": "job_implementation",
            "path": str(Path(__file__).resolve()),
            "sha256": file_sha256(__file__),
        },
        {
            "role": "cpu_backend_implementation",
            "path": str(Path(operating_module.__file__).resolve()),
            "sha256": file_sha256(operating_module.__file__),
        },
        {
            "role": "source_demo_manifest",
            "path": str(parent_path),
            "sha256": file_sha256(parent_path),
        },
        *parent["source_records"],
    ]
    if len({r["role"] for r in bindings}) != len(bindings):
        raise ValueError("job source roles must be unique")
    _assert_sources({"source_bindings": bindings})
    root.mkdir(parents=True, exist_ok=False)
    (root / SNAPSHOTS[0]).write_bytes(raw)
    (root / SNAPSHOTS[1]).write_bytes(_canonical(normalized.model_dump(mode="json")) + b"\n")
    (root / SNAPSHOTS[2]).write_bytes(
        _canonical(normalized.operating_sweep.model_dump(mode="json")) + b"\n",
    )
    spec = {
        "schema_version": "1.0.0",
        "method": METHOD,
        "software_version": __version__,
        "job_id": request.job_id,
        "request_origin": {"path": str(origin), "sha256": file_sha256(root / SNAPSHOTS[0])},
        "snapshot_hashes": {name: file_sha256(root / name) for name in SNAPSHOTS},
        "source_bindings": bindings,
        "validation_status": "simulation_assumptions_only",
    }
    (root / SPEC_NAME).write_bytes(_canonical(spec) + b"\n")
    _write_state(
        root,
        {
            "schema_version": "1.0.0",
            "method": METHOD,
            "job_id": request.job_id,
            "input_manifest_sha256": file_sha256(root / SPEC_NAME),
            "status": "queued",
            "history": [{"status": "queued", "timestamp_utc": _now()}],
            "duration_s": None,
            "result": None,
            "error": None,
            "artifacts": [],
        },
    )
    return root


def _load_spec(root: Path, state: dict[str, Any]) -> dict[str, Any]:
    if file_sha256(root / SPEC_NAME) != state["input_manifest_sha256"]:
        raise ValueError("job input manifest hash mismatch")
    spec = _read(root / SPEC_NAME)
    if (
        spec["schema_version"] != "1.0.0"
        or spec["method"] != METHOD
        or spec["validation_status"] != "simulation_assumptions_only"
        or spec["job_id"] != state["job_id"]
        or set(spec["snapshot_hashes"]) != set(SNAPSHOTS)
    ):
        raise ValueError("job input identity mismatch")
    for name, digest in spec["snapshot_hashes"].items():
        if file_sha256(root / name) != digest:
            raise ValueError(f"job snapshot hash mismatch: {name}")
    raw = M1SimulationJobRequest.model_validate(
        yaml.safe_load((root / SNAPSHOTS[0]).read_text(encoding="utf-8-sig")),
    )
    normalized = _resolved(raw, Path(spec["request_origin"]["path"]))
    if (
        spec["request_origin"]["sha256"] != spec["snapshot_hashes"][SNAPSHOTS[0]]
        or raw.job_id != state["job_id"]
        or _read(root / SNAPSHOTS[1]) != normalized.model_dump(mode="json")
        or _read(root / SNAPSHOTS[2]) != normalized.operating_sweep.model_dump(mode="json")
    ):
        raise ValueError("job request snapshot replay mismatch")
    return spec


def _inventory(root: Path) -> list[dict[str, Any]]:
    output = root / "outputs"
    if output.is_symlink():
        raise ValueError("job outputs cannot be a symlink")
    files = []
    candidates = [output] if output.is_file() else sorted(output.rglob("*"))
    for path in candidates:
        if path.is_symlink() or not path.resolve().is_relative_to(output):
            raise ValueError("job artifact path escapes outputs")
        if path.is_file():
            files.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "sha256": file_sha256(path),
                    "size_bytes": path.stat().st_size,
                }
            )
    return files


def inspect_m1_simulation_job(directory: str | Path) -> dict[str, Any]:
    """Check local request/state/index integrity, without replaying external physics sources."""
    root = Path(directory).resolve()
    state = _read(root / STATE_NAME)
    expected_keys = {
        "schema_version",
        "method",
        "job_id",
        "input_manifest_sha256",
        "status",
        "history",
        "duration_s",
        "result",
        "error",
        "artifacts",
        "content_sha256",
    }
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    status = state.get("status")
    if (
        set(state) != expected_keys
        or state["schema_version"] != "1.0.0"
        or state["method"] != METHOD
        or status not in {"queued", "running", "completed", "failed"}
        or state["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest()
    ):
        raise ValueError("job state identity mismatch")
    _load_spec(root, state)
    expected = ["queued"] + ([] if status == "queued" else ["running"])
    if status in {"completed", "failed"}:
        expected.append(status)
    if [event["status"] for event in state["history"]] != expected:
        raise ValueError("job lifecycle topology mismatch")
    for event in state["history"]:
        if set(event) != {"status", "timestamp_utc"} or datetime.fromisoformat(
            event["timestamp_utc"],
        ).utcoffset() != UTC.utcoffset(None):
            raise ValueError("job history timestamps must be UTC")
    if status != "queued":
        claim = _read(root / CLAIM_NAME)
        if (
            set(claim) != {"job_id", "pid", "timestamp_utc"}
            or claim["job_id"] != state["job_id"]
            or type(claim["pid"]) is not int
            or claim["pid"] <= 0
            or claim["timestamp_utc"] != state["history"][1]["timestamp_utc"]
        ):
            raise ValueError("job runner claim mismatch")
    if status in {"queued", "running"}:
        if (
            any(state[k] is not None for k in ("duration_s", "result", "error"))
            or state["artifacts"]
        ):
            raise ValueError("nonterminal job must not claim a final result")
    else:
        duration = state["duration_s"]
        if not isinstance(duration, (int, float)) or duration < 0:
            raise ValueError("invalid job duration_s")
        if state["artifacts"] != _inventory(root):
            raise ValueError("job artifact inventory mismatch")
        if status == "completed" and (state["result"] is None or state["error"] is not None):
            raise ValueError("completed job result/error mismatch")
        if status == "failed" and (
            state["result"] is not None
            or not isinstance(state["error"], dict)
            or set(state["error"]) != {"type", "message"}
            or not state["error"]["type"]
        ):
            raise ValueError("failed job must preserve explicit error")
    return state


def _result(root: Path) -> dict[str, Any]:
    manifest = root / "outputs" / SWEEP_MANIFEST
    payload = _read(manifest)
    config = _read(root / "operating.config.json")
    if payload["config"] != config or not any(
        r["role"] == "operating_config"
        and Path(r["path"]).resolve() == root / "operating.config.json"
        and r["sha256"] == file_sha256(root / "operating.config.json")
        for r in payload["source_records"]
    ):
        raise ValueError("job result is not bound to the submitted operating config")
    case_counts = dict(sorted(Counter(r["status"] for r in payload["case_records"]).items()))
    sample_counts = dict(sorted(Counter(r["status"] for r in payload["sample_records"]).items()))
    if (
        len(payload["case_records"]) != len(config["scenarios"])
        or len(payload["sample_records"])
        != len(config["scenarios"]) * (1 + config["noisy_replicates"])
        or len(payload["sample_records"]) != payload["sample_count"]
    ):
        raise ValueError("job must retain every requested case/sample slot")
    return {
        "output_directory": "outputs",
        "manifest_sha256": file_sha256(manifest),
        "case_count": len(payload["case_records"]),
        "sample_count": payload["sample_count"],
        "new_noise_draw_count": payload["new_noise_draw_count"],
        "case_status_counts": case_counts,
        "sample_status_counts": sample_counts,
        "all_cases_ready": set(case_counts) == {"ready"},
        "all_sample_slots_sampled": set(sample_counts) == {"sampled"},
    }


def run_m1_simulation_job(directory: str | Path) -> dict[str, Any]:
    """Claim a queued job once, preserve partial outputs, and checkpoint a terminal outcome."""
    root = Path(directory).resolve()
    state = inspect_m1_simulation_job(root)
    if state["status"] != "queued":
        raise ValueError("only a queued job can run; submit a new directory for another attempt")
    claim = {"job_id": state["job_id"], "pid": os.getpid(), "timestamp_utc": _now()}
    try:
        with (root / CLAIM_NAME).open("xb") as stream:
            stream.write(_canonical(claim) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as error:
        raise FileExistsError(
            "job runner claim already exists; never steal or overwrite it"
        ) from error
    started = perf_counter()
    state["status"] = "running"
    state["history"].append({"status": "running", "timestamp_utc": claim["timestamp_utc"]})
    _write_state(root, state)
    try:
        spec = _load_spec(root, state)
        _assert_sources(spec)
        if (root / "outputs").exists() or (root / "outputs").is_symlink():
            raise FileExistsError("job outputs already exist; refusing to overwrite")
        built = build_m1_operating_sweep(root / "operating.config.json")
        _load_spec(root, state)
        _assert_sources(spec)
        write_m1_operating_sweep(built, root / "outputs")
        validate_m1_operating_sweep(root / "outputs")
        _load_spec(root, state)
        _assert_sources(spec)
        state["result"] = _result(root)
        state["status"] = "completed"
    except BaseException as error:
        state["status"] = "failed"
        state["result"] = None
        state["error"] = {"type": type(error).__name__, "message": str(error)}
        if not isinstance(error, Exception):
            raise
    finally:
        state["duration_s"] = perf_counter() - started
        state["artifacts"] = _inventory(root)
        state["history"].append({"status": state["status"], "timestamp_utc": _now()})
        _write_state(root, state)
    return state


def validate_m1_simulation_job(directory: str | Path) -> dict[str, Any]:
    """Read-only replay; completed jobs additionally validate CPU artifacts, not new CPU runs."""
    root = Path(directory).resolve()
    state = inspect_m1_simulation_job(root)
    # Failed jobs remain inspectable even when source drift caused the recorded failure.
    if state["status"] != "failed":
        _assert_sources(_load_spec(root, state))
    if state["status"] == "completed":
        validate_m1_operating_sweep(root / "outputs")
        if state["result"] != _result(root):
            raise ValueError("job result replay mismatch")
    return state
