"""Read-only job history for the desktop client."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from arspectwin.desktop.m1_job import resolve_repo_path


@dataclass(frozen=True)
class JobSummary:
    directory: Path
    status: str
    job_name: str
    started_at: str
    finished_at: str
    error: str
    output_directory: str
    figure_path: str


def _read_json(path: Path) -> dict[str, object]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _summary(directory: Path) -> JobSummary | None:
    state = _read_json(directory / "job.state.json")
    if not state:
        return None
    request = _read_json(directory / "request.json")
    status = str(state.get("status", "unknown"))
    return JobSummary(
        directory=directory,
        status=status,
        job_name=str(request.get("job_name", "")),
        started_at=str(state.get("started_at", "")),
        finished_at=str(state.get("finished_at", "")),
        error=str(state.get("error", "")),
        output_directory=str(state.get("output_directory", "")),
        figure_path=str(state.get("figure_path", "")),
    )


def list_jobs(root: str | Path) -> list[JobSummary]:
    """List valid job directories under ``root``, newest first."""
    directory = resolve_repo_path(str(root))
    if not directory.is_dir():
        return []
    jobs = [
        summary
        for child in directory.iterdir()
        if child.is_dir() and (summary := _summary(child)) is not None
    ]
    return sorted(jobs, key=lambda job: (job.started_at, job.directory.name), reverse=True)
