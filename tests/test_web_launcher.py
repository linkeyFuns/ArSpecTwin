from __future__ import annotations

from pathlib import Path

import pytest

from arspectwin import web


def test_ensure_frontend_skips_install_and_build_when_bundle_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frontend = tmp_path / "frontend"
    (frontend / "node_modules").mkdir(parents=True)
    (frontend / "dist" / "assets").mkdir(parents=True)
    (frontend / "package.json").write_text("{}", encoding="utf-8")
    (frontend / "dist" / "index.html").write_text("ok", encoding="utf-8")
    monkeypatch.setattr(web, "FRONTEND", frontend)
    monkeypatch.setattr(web.shutil, "which", lambda _: "npm")

    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("npm should not run when the bundle already exists")

    monkeypatch.setattr(web.subprocess, "run", unexpected)
    web.ensure_frontend()


def test_ensure_frontend_rejects_missing_or_incomplete_bundle_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frontend = tmp_path / "frontend"
    (frontend / "dist").mkdir(parents=True)
    (frontend / "package.json").write_text("{}", encoding="utf-8")
    (frontend / "dist" / "index.html").write_text("half", encoding="utf-8")
    monkeypatch.setattr(web, "FRONTEND", frontend)

    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("default startup must not invoke npm")

    monkeypatch.setattr(web.subprocess, "run", unexpected)
    with pytest.raises(RuntimeError, match="missing or incomplete"):
        web.ensure_frontend()


def test_ensure_frontend_builds_missing_bundle_when_opted_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frontend = tmp_path / "frontend"
    (frontend / "node_modules").mkdir(parents=True)
    (frontend / "package.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(web, "FRONTEND", frontend)
    monkeypatch.setattr(web.shutil, "which", lambda _: "npm")
    calls: list[list[str]] = []

    def run(command: list[str], *, cwd: Path, check: bool) -> None:
        assert cwd == frontend and check is True
        calls.append(command)
        (frontend / "dist" / "assets").mkdir(parents=True, exist_ok=True)
        (frontend / "dist" / "index.html").write_text("ok", encoding="utf-8")

    monkeypatch.setattr(web.subprocess, "run", run)
    web.ensure_frontend(allow_build=True)
    assert calls == [["npm", "run", "build"]]


def test_ensure_frontend_requires_node_npm_when_building(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "package.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(web, "FRONTEND", frontend)
    monkeypatch.setattr(web.shutil, "which", lambda _: None)
    with pytest.raises(RuntimeError, match="npm was not found"):
        web.ensure_frontend(allow_install=True, allow_build=True)

