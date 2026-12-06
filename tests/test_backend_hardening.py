"""Regression tests for the review's remaining Minor items.

Each test pins one concrete failure mode that the earlier reviews recorded as Minor:

- M01: a blocked run must return empty arrays, not stale or zero-filled ones.
- M06: portal argument values may not become extra command-line flags.
- M07: a printed URL only counts once the port actually accepts connections.
- M08: a half-built frontend (index without assets) must answer 503, not crash at startup.
- M09: dependency installation prefers ``npm ci`` when a lockfile exists.
- M10: status payloads never echo absolute host paths.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from arspectwin import web
from arspectwin.run import RunBlockedError
from backend import m1_research, portal_manager, runs
from backend.main import create_app
from backend.schemas import SyntheticRunRequest


def _portal(name: str = "research_overview") -> portal_manager.PortalInfo:
    return next(portal for portal in portal_manager.PortalManager().list() if portal.name == name)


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


def test_status_reports_unavailable_for_really_missing_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """M01: the unavailable path is exercised through real construction, not a faked probe."""

    # Inside the workspace so the reader reaches its own "file missing" branch (a path outside
    # the workspace is rejected earlier, which would test a different check).
    missing = m1_research.PROJECT_ROOT / "configs/platform/absent-research-config.yaml"
    assert not missing.exists()
    monkeypatch.setattr(m1_research, "CONFIG", missing)
    payload = m1_research.M1ResearchService().status()
    assert payload["available"] is False
    assert "absent-research-config" in str(payload["message"])


def test_status_never_echoes_absolute_paths() -> None:
    """M10: payloads are repo-relative so another machine sees a meaningful path."""

    payload = m1_research.M1ResearchService().status()
    config = str(payload["config"])
    assert not Path(config).is_absolute()
    assert ":" not in config
    assert config.startswith("configs/")


@pytest.mark.parametrize("value", ["--language=en", "-o", "--port=1"])
def test_portal_argv_rejects_flag_like_text_values(value: str) -> None:
    """M06: a value that starts with '-' would become another option for the child."""

    manager = portal_manager.PortalManager()
    portal = _portal()
    text_argument = next(argument for argument in portal.arguments if argument.kind == "text")
    with pytest.raises(ValueError, match="must not start with"):
        manager._argv(portal, {text_argument.name: value})


def test_portal_argv_rejects_negative_integers() -> None:
    """M06: '-1' is parsed as an option by argparse, so negatives are refused explicitly."""

    manager = portal_manager.PortalManager()
    portal = _portal()
    integer = next(argument for argument in portal.arguments if argument.kind == "int")
    with pytest.raises(ValueError, match="negative"):
        manager._argv(portal, {integer.name: -1})


def test_portal_argv_accepts_ordinary_values() -> None:
    """Guard against over-tightening: normal paths/choices still build."""

    manager = portal_manager.PortalManager()
    portal = _portal()
    values: dict[str, object] = {}
    for argument in portal.arguments:
        if argument.kind == "int":
            values[argument.name] = 0
        elif argument.kind == "choice" and argument.choices:
            values[argument.name] = argument.choices[0]
        elif argument.kind == "text":
            values[argument.name] = "reports"
    argv = manager._argv(portal, values)
    assert argv[0].endswith("python.exe") or "python" in Path(argv[0]).name
    assert all(isinstance(token, str) for token in argv)


def test_port_open_rejects_closed_port() -> None:
    """M07: a printed URL is only accepted after the socket really listens."""

    assert portal_manager._port_open("http://127.0.0.1:1", timeout=0.2) is False
    assert portal_manager._port_open("not-a-url") is False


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
    """M09: a lockfile means the install must be reproducible."""

    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    (tmp_path / "package-lock.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(web, "FRONTEND", tmp_path)
    monkeypatch.setattr(web, "_npm", lambda: "npm")
    calls: list[list[str]] = []

    def record(argv: list[str], **_kwargs: object) -> None:
        calls.append(argv)

    monkeypatch.setattr(web.subprocess, "run", record)
    web.ensure_frontend()
    assert calls[0] == ["npm", "ci"]
    assert calls[1] == ["npm", "run", "build"]


def test_ensure_frontend_falls_back_without_lockfile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(web, "FRONTEND", tmp_path)
    monkeypatch.setattr(web, "_npm", lambda: "npm")
    calls: list[list[str]] = []
    monkeypatch.setattr(web.subprocess, "run", lambda argv, **_: calls.append(argv))
    web.ensure_frontend()
    assert calls[0] == ["npm", "install"]


def test_all_legacy_status_endpoints_sanitize_paths_and_expose_missing() -> None:
    """P2: status payloads never leak host absolute paths and always include ``missing``."""

    status_paths = [
        "/api/m1/demo/status",
        "/api/m1/research/status",
        "/api/m1/exposure/status",
        "/api/m1/prediction/status",
        "/api/m1/recovery/status",
        "/api/m2/retrieval/status",
        "/api/m2/mechanism/status",
        "/api/m2/mixing/status",
        "/api/m2/nodes/status",
        "/api/m2/saved/comparison/status",
        "/api/m2/saved/inversion/status",
        "/api/m2/saved/node_comparison/status",
        "/api/m2/saved/pixel_residuals/status",
    ]
    repo_root_str = str(runs.PROJECT_ROOT.resolve())
    with TestClient(create_app()) as client:
        for path in status_paths:
            response = client.get(path)
            assert response.status_code == 200, path
            payload = response.json()
            assert "available" in payload, path
            assert isinstance(payload.get("missing"), list), (path, payload)
            serialized = str(payload)
            assert repo_root_str not in serialized, (path, payload)
            assert ":\\" not in serialized, (path, payload)
            assert ":/" not in serialized, (path, payload)
            for item in payload["missing"]:
                assert isinstance(item, str)
                assert not Path(item).is_absolute(), (path, item)
                assert "\\" not in item, (path, item)


def test_run_backup_and_restore_return_repo_relative_paths() -> None:
    """P2: D6 backup/restore payloads keep repo-relative POSIX paths."""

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
