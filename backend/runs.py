"""Run service: bridge HTTP requests to the D6 run/portable machinery.

The service owns a ``runs/`` directory under the repository root and writes each run's
``config.json`` + ``run.json`` there before invoking ``arspectwin.run``. It never reimplements
validation, hashing or the scientific computation itself.
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any, cast

import numpy as np

from arspectwin.atomic.io import file_sha256
from arspectwin.portable import backup_run, restore_run
from arspectwin.run import RunBlockedError, validate_run_artifact
from arspectwin.simulate.authoritative_entries import execute_synthetic_run
from backend.schemas import (
    RunArtifactResult,
    RunBackupResult,
    RunRestoreResult,
    RunResultResponse,
    SyntheticRunRequest,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUNS_ROOT = PROJECT_ROOT / "runs"
REPORTS_ROOT = PROJECT_ROOT / "reports"


def display_path(path: Path) -> str:
    """Repo-relative POSIX form for API payloads.

    Status endpoints used to echo absolute host paths (``C:\\Users\\...``); that leaks the local
    layout and is meaningless to another machine. Outside the repository only the file name is
    kept.
    """

    try:
        return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return path.name


_REL_PATH_TOKEN = re.compile(
    r"(?:reports|data|configs|runs|workflows)/[A-Za-z0-9._/\-]+"
)


def sanitize_paths(text: str) -> str:
    """Replace absolute repository prefixes in diagnostic text with repo-relative POSIX paths."""

    root_resolved = PROJECT_ROOT.resolve()
    raw_root = str(root_resolved)
    escaped_root = raw_root.replace("\\", "\\\\")
    posix_root = root_resolved.as_posix()
    cleaned = text
    for prefix in (
        escaped_root + "\\\\",
        raw_root + "\\",
        raw_root + "/",
        posix_root + "/",
        escaped_root,
        raw_root,
        posix_root,
    ):
        if prefix in cleaned:
            cleaned = cleaned.replace(prefix, "")
    # Normalize Windows path separators inside repo-relative segments (including repr-escaped \\).
    cleaned = re.sub(
        r"\b(reports|data|configs|runs|workflows)(?:\\\\|\\)([A-Za-z0-9._\-\\]+)",
        lambda match: match.group(1)
        + "/"
        + match.group(2).replace("\\\\", "/").replace("\\", "/"),
        cleaned,
    )
    return cleaned


def format_service_error(
    error: Exception, *, config: Path | None = None
) -> tuple[str, list[str]]:
    """Format a sanitized diagnostic message and extract repo-relative missing artifact paths."""

    body = sanitize_paths(str(error))
    missing: list[str] = []
    if isinstance(error, FileNotFoundError) and error.filename:
        candidate = display_path(Path(str(error.filename)))
        if candidate not in missing:
            missing.append(candidate)
    for token in _REL_PATH_TOKEN.findall(body):
        trimmed = token.rstrip(".,;:'\")")
        if trimmed and trimmed not in missing:
            missing.append(trimmed)
    message = f"{type(error).__name__}: {body}"
    if config is not None:
        message = f"{message} (config={display_path(config)})"
    return message, missing


# ``execute`` mints ``uuid4().hex[:12]``; every later route addresses a run by that id only.
RUN_ID_PATTERN = re.compile(r"^[0-9a-f]{12}$")


def _run_dir(run_id: str) -> Path:
    """Resolve one run directory inside ``runs/`` or fail closed.

    ``Path`` treats an absolute component as a reset and ``..`` as a parent hop, so an
    unvalidated id can address any directory on disk. Reject non-canonical ids first, then
    assert the resolved path is still contained by ``runs/``.
    """

    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise RunBlockedError(
            "run_id_invalid", "run_id must be the 12-character hexadecimal id issued by execute"
        )
    resolved = (RUNS_ROOT / run_id).resolve()
    if not resolved.is_relative_to(RUNS_ROOT.resolve()):
        raise RunBlockedError("run_id_invalid", "run_id resolves outside the runs directory")
    return resolved


def _contained(path: Path) -> Path:
    """Assert a path stays inside ``runs/`` after resolution."""

    resolved = path.resolve()
    if not resolved.is_relative_to(RUNS_ROOT.resolve()):
        raise RunBlockedError("run_path_invalid", "resolved run path escapes the runs directory")
    return resolved


def _write_config(run_id: str, request: SyntheticRunRequest) -> Path:
    config = {
        "schema_version": "1.0.0",
        "synthetic_test_only": True,
        "seed": request.seed,
        "wavelength_min_m": request.wavelength_min_nm * 1e-9,
        "wavelength_max_m": request.wavelength_max_nm * 1e-9,
        "sample_count": request.sample_count,
        "line_center_m": request.line_center_nm * 1e-9,
        "line_sigma_m": request.line_sigma_pm * 1e-12,
        "tau_scale": request.tau_scale,
        "scan_center_count": request.scan_center_count,
        "trigger_count": request.trigger_count,
        "repeat_count": request.repeat_count,
        "time_bin_count": request.time_bin_count,
        "time_bin_width_s": request.time_bin_width_s,
        "trigger_interval_s": request.trigger_interval_s,
    }
    path = _run_dir(run_id) / "config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(config, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path


def _write_spec(run_id: str, config: Path) -> Path:
    spec = {
        "schema_version": "1.0.0",
        "config": str(config),
        "output": str(_run_dir(run_id) / "output"),
        "reports_root": str(REPORTS_ROOT),
        "expected_sha256": file_sha256(config),
    }
    path = _run_dir(run_id) / "run.json"
    path.write_text(
        json.dumps(spec, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path


def _read_arrays(run_id: str) -> dict[str, Any]:
    output = _run_dir(run_id) / "output"
    with np.load(output / "result.npz", allow_pickle=False) as arrays:
        return {name: arrays[name] for name in arrays.files}


def execute(request: SyntheticRunRequest) -> RunResultResponse:
    """Write config + spec and run one synthetic pipeline."""

    run_id = uuid.uuid4().hex[:12]
    RUNS_ROOT.mkdir(parents=True, exist_ok=True)
    REPORTS_ROOT.mkdir(parents=True, exist_ok=True)
    try:
        config = _write_config(run_id, request)
        spec = _write_spec(run_id, config)
        validated = execute_synthetic_run(spec)
        arrays = _read_arrays(run_id)
        result = json.loads(
            (_run_dir(run_id) / "output" / "result.json").read_text(encoding="utf-8")
        )
        return RunResultResponse(
            run_id=run_id,
            status=cast(str, validated["status"]),
            reason_code=None,
            message=None,
            synthetic_test_only=True,
            artifact_count=cast(int, validated["artifact_count"]),
            manifest_sha256=cast(str, validated["manifest_sha256"]),
            receipt_sha256=cast(str, validated["receipt_sha256"]),
            wavelength_nm=(arrays["wavelength_m"] * 1e9).tolist(),
            emergent_spectral_radiance=arrays["emergent_spectral_radiance"].tolist(),
            optical_depth=arrays["optical_depth"].tolist(),
            scan_center_nm=(arrays["scan_centers_m"] * 1e9).tolist(),
            scan_time_bins_s=arrays["scan_time_bins_s"].tolist(),
            scan_trigger_times_s=arrays["scan_trigger_times_s"].tolist(),
            scan_counts=arrays["scan_counts"].tolist(),
            scan_expected_counts=arrays["scan_expected_counts"].tolist(),
            scan_accumulated_counts=arrays["scan_accumulated_counts"].tolist(),
            forward_audit=result.get("forward", {}),
        )
    except RunBlockedError as error:
        return RunResultResponse(
            run_id=run_id,
            status="blocked",
            reason_code=error.reason_code,
            message=sanitize_paths(str(error)),
            synthetic_test_only=True,
            artifact_count=None,
            manifest_sha256=None,
            receipt_sha256=None,
            wavelength_nm=[],
            emergent_spectral_radiance=[],
            optical_depth=[],
            scan_center_nm=[],
            scan_time_bins_s=[],
            scan_trigger_times_s=[],
            scan_counts=[],
            scan_expected_counts=[],
            scan_accumulated_counts=[],
            forward_audit={},
        )


def validate_artifact(run_id: str) -> RunArtifactResult:
    """Revalidate a completed run directory."""

    try:
        validated = validate_run_artifact(_run_dir(run_id) / "output")
        return RunArtifactResult(
            run_id=run_id,
            status=cast(str, validated["status"]),
            reason_code=None,
            message=None,
            artifact_count=cast(int, validated["artifact_count"]),
        )
    except RunBlockedError as error:
        return RunArtifactResult(
            run_id=run_id,
            status="blocked",
            reason_code=error.reason_code,
            message=sanitize_paths(str(error)),
            artifact_count=None,
        )


def backup(run_id: str) -> RunBackupResult:
    """Create a portable ZIP backup of a completed run."""

    try:
        archive = _contained(_run_dir(run_id) / "run.zip")
        outcome = backup_run(_run_dir(run_id) / "output", archive)
        return RunBackupResult(
            run_id=run_id,
            status="completed",
            reason_code=None,
            archive=display_path(Path(str(outcome["archive"]))),
            receipt=display_path(Path(str(outcome["receipt"]))),
        )
    except RunBlockedError as error:
        return RunBackupResult(
            run_id=run_id,
            status="blocked",
            reason_code=error.reason_code,
            archive=None,
            receipt=None,
        )


def restore(run_id: str) -> RunRestoreResult:
    """Restore a completed run from its portable archive."""

    try:
        archive = _contained(_run_dir(run_id) / "run.zip")
        target = _contained(_run_dir(run_id) / "restored")
        outcome = restore_run(archive, target)
        return RunRestoreResult(
            run_id=run_id,
            status="completed",
            reason_code=None,
            restored=display_path(Path(str(outcome["restored"]))),
        )
    except RunBlockedError as error:
        return RunRestoreResult(
            run_id=run_id, status="blocked", reason_code=error.reason_code, restored=None
        )
