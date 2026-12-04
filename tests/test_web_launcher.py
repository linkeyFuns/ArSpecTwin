from __future__ import annotations

from pathlib import Path

import pytest

from arspectwin import web


def test_ensure_frontend_skips_install_and_build_when_bundle_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frontend = tmp_path / "frontend"
    (frontend / "node_modules").mkdir(parents=True)
    (frontend / "dist").mkdir()
    (frontend / "package.json").write_text("{}", encoding="utf-8")
    (frontend / "dist" / "index.html").write_text("ok", encoding="utf-8")
    monkeypatch.setattr(web, "FRONTEND", frontend)
    monkeypatch.setattr(web.shutil, "which", lambda _: "npm")

    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("npm should not run when the bundle already exists")

    monkeypatch.setattr(web.subprocess, "run", unexpected)
    web.ensure_frontend()


def test_ensure_frontend_builds_missing_bundle(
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

    monkeypatch.setattr(web.subprocess, "run", run)
    web.ensure_frontend()
    assert calls == [["npm", "run", "build"]]


def test_ensure_frontend_requires_node_npm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "package.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(web, "FRONTEND", frontend)
    monkeypatch.setattr(web.shutil, "which", lambda _: None)
    with pytest.raises(RuntimeError, match="npm was not found"):
        web.ensure_frontend()
