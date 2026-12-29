"""Regression tests for backend hardening, path sanitization, and retired API enforcement."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from arspectwin import web
from arspectwin.run import RunBlockedError
from backend import runs
from backend.main import create_app
from backend.schemas import SyntheticRunRequest


def test_blocked_run_returns_empty_arrays(monkeypatch: pytest.MonkeyPatch) -> None:
    """M01: a rejected run must not leak partial arrays to the client."""

    def refuse(_: Path) -> object:
        raise RunBlockedError("run_result_invalid", "synthetic failure for the test")

    monkeypatch.setattr(runs, "execute_synthetic_run", refuse)
    outcome = runs.execute(SyntheticRunRequest(sample_count=51, scan_center_count=3))
    assert outcome.status == "blocked"
    assert outcome.reason_code == "run_result_invalid"
    assert outcome.wavelength_nm == []
    assert outcome.scan_counts == []
    assert outcome.scan_accumulated_counts == []
    assert outcome.forward_audit == {}


def test_half_built_frontend_answers_503_instead_of_crashing(tmp_path: Path) -> None:
    """M08: index.html without assets/ must not raise inside create_app."""

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><body>half</body></html>", encoding="utf-8")
    with TestClient(create_app(dist)) as client:
        response = client.get("/")
        assert response.status_code == 503
        assert response.json()["status"] == "frontend_not_built"
        assert client.get("/api/health").status_code == 200


def test_ensure_frontend_prefers_npm_ci(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """M09: a lockfile means the install must be reproducible (opt-in setup only)."""

    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    (tmp_path / "package-lock.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(web, "FRONTEND", tmp_path)
    monkeypatch.setattr(web, "_npm", lambda: "npm")
    calls: list[list[str]] = []

    def record(argv: list[str], **_kwargs: object) -> None:
        calls.append(argv)
        if argv == ["npm", "run", "build"]:
            (tmp_path / "dist" / "assets").mkdir(parents=True, exist_ok=True)
            (tmp_path / "dist" / "index.html").write_text("ok", encoding="utf-8")

    monkeypatch.setattr(web.subprocess, "run", record)
    web.ensure_frontend(allow_install=True, allow_build=True)
    assert calls[0] == ["npm", "ci"]
    assert calls[1] == ["npm", "run", "build"]


def test_ensure_frontend_falls_back_without_lockfile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(web, "FRONTEND", tmp_path)
    monkeypatch.setattr(web, "_npm", lambda: "npm")
    calls: list[list[str]] = []

    def record(argv: list[str], **_kwargs: object) -> None:
        calls.append(argv)
        if argv == ["npm", "run", "build"]:
            (tmp_path / "dist" / "assets").mkdir(parents=True, exist_ok=True)
            (tmp_path / "dist" / "index.html").write_text("ok", encoding="utf-8")

    monkeypatch.setattr(web.subprocess, "run", record)
    web.ensure_frontend(allow_install=True, allow_build=True)
    assert calls[0] == ["npm", "install"]


def test_active_status_endpoints_sanitize_paths_and_retired_routes_return_404() -> None:
    """Active read-only status routes never leak absolute paths; retired routes return 404."""

    active_status_paths = [
        "/api/health",
        "/api/diagnostics/status",
        "/api/experiment/status",
        "/api/history/archives",
        "/api/run/workbench-index",
    ]
    retired_paths = [
        "/api/workbench-v07/status",
        "/api/broadband/ar-i/status",
        "/api/portals",
        "/api/m1/research/status",
        "/api/m2/retrieval/status",
        "/api/m2/simulator/status",
        "/api/scene-lab/status",
        "/api/fit/line",
        "/api/spectrum/preview",
    ]
    repo_root_str = str(runs.PROJECT_ROOT.resolve())
    with TestClient(create_app()) as client:
        for path in active_status_paths:
            response = client.get(path)
            assert response.status_code == 200, path
            serialized = str(response.json())
            assert repo_root_str not in serialized, path
            assert ":\\" not in serialized, path
            assert ":/" not in serialized, path
        for path in retired_paths:
            assert client.get(path).status_code in (404, 405), path
            assert client.post(path, json={}).status_code in (404, 405), path


def test_run_backup_and_restore_return_repo_relative_paths() -> None:
    """P2: D6 backup/restore core helpers keep repo-relative POSIX paths."""

    executed = runs.execute(SyntheticRunRequest(sample_count=101, scan_center_count=3))
    assert executed.status == "valid"
    backed_up = runs.backup(executed.run_id)
    assert backed_up.status == "completed"
    assert backed_up.archive is not None
    assert backed_up.receipt is not None
    assert not Path(backed_up.archive).is_absolute()
    assert not Path(backed_up.receipt).is_absolute()
    assert "\\" not in backed_up.archive
    restored = runs.restore(executed.run_id)
    assert restored.status == "completed"
    assert restored.restored is not None
    assert not Path(restored.restored).is_absolute()
    assert "\\" not in restored.restored
