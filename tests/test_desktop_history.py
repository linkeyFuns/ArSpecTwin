"""Tests for desktop job-history scanning."""

import json
from pathlib import Path

from arspectwin.desktop.history import list_jobs


def _job(root: Path, name: str, state: dict[str, object], request: dict[str, object]) -> None:
    directory = root / name
    directory.mkdir()
    (directory / "job.state.json").write_text(json.dumps(state), encoding="utf-8")
    (directory / "request.json").write_text(json.dumps(request), encoding="utf-8")


def test_lists_only_valid_jobs_newest_first(tmp_path: Path) -> None:
    _job(
        tmp_path,
        "20261203T010000_a_11111111",
        {
            "status": "completed",
            "started_at": "2026-12-03T01:00:00+00:00",
            "output_directory": "out-a",
            "figure_path": "out-a/spectrum-preview.png",
        },
        {"job_name": "a"},
    )
    _job(
        tmp_path,
        "20261203T020000_b_22222222",
        {
            "status": "failed",
            "started_at": "2026-12-03T02:00:00+00:00",
            "error": "boom",
        },
        {"job_name": "b"},
    )
    (tmp_path / "not-a-job").mkdir()
    (tmp_path / "loose-file.txt").write_text("x", encoding="utf-8")

    jobs = list_jobs(tmp_path)
    assert [job.job_name for job in jobs] == ["b", "a"]
    assert jobs[0].status == "failed"
    assert jobs[0].error == "boom"
    assert jobs[1].status == "completed"
    assert jobs[1].figure_path == "out-a/spectrum-preview.png"


def test_missing_root_returns_empty(tmp_path: Path) -> None:
    assert list_jobs(tmp_path / "absent") == []


def test_invalid_state_is_skipped(tmp_path: Path) -> None:
    directory = tmp_path / "broken"
    directory.mkdir()
    (directory / "job.state.json").write_text("{not json", encoding="utf-8")
    assert list_jobs(tmp_path) == []
