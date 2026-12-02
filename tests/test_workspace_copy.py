"""Filesystem migration contracts; no physics or old-file writes."""

import hashlib
import json
from pathlib import Path

import pytest

from workflows.copy_project_workspace import copy_workspace, inventory


def sha(body):
    return "sha256:" + hashlib.sha256(body).hexdigest()


def tree(tmp_path):
    source, target = tmp_path / "old", tmp_path / "new"
    source.mkdir()
    target.mkdir()
    for relative, body in {
        "src/package/core.py": b"original code\n",
        "reports/saved/manifest.json": b'{"directory":"original/absolute/path"}',
        "data/raw/atomic.csv": b"original physical snapshot bytes",
        ".git/HEAD": b"old HEAD",
        "AGENTS.md": b"revoked instructions",
        "node_modules/cache.txt": b"unneeded dependency mirror",
        "reports/check/pytest-first/cache.txt": b"test cache",
        "reports/check/install-smoke/package.py": b"installed smoke environment",
        "reports/check/code-wheel/build.whl": b"reproducible build cache",
        "src/package/__pycache__/core.pyc": b"bytecode",
    }.items():
        path = source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    (target / ".git").mkdir()
    (target / ".git/HEAD").write_bytes(b"new HEAD")
    return source, target


def test_copy_exact_hashes_preserves_source_and_new_git(tmp_path):
    source, target = tree(tmp_path)
    before = {p: p.read_bytes() for p in source.rglob("*") if p.is_file()}
    receipt = copy_workspace(source, target, target / "migration.json")
    assert receipt["status"] == "copied_byte_identical"
    assert len(receipt["files"]) == 3
    for row in receipt["files"]:
        assert (target / row["relative_path"]).read_bytes() == (
            source / row["relative_path"]
        ).read_bytes()
        assert row["sha256"] == sha((target / row["relative_path"]).read_bytes())
    assert all(p.read_bytes() == body for p, body in before.items())
    assert (target / ".git/HEAD").read_bytes() == b"new HEAD"
    assert not (target / "AGENTS.md").exists()
    assert not (target / "src/package/__pycache__").exists()
    assert json.loads((target / "migration.json").read_text("utf-8"))["status"] == receipt["status"]


def test_different_existing_file_rejects_without_overwrite(tmp_path):
    source, target = tree(tmp_path)
    (target / "src/package").mkdir(parents=True)
    (target / "src/package/core.py").write_bytes(b"user edit")
    with pytest.raises(FileExistsError):
        copy_workspace(source, target, target / "migration.json")
    assert (target / "src/package/core.py").read_bytes() == b"user edit"
    assert json.loads((target / "migration.json").read_text("utf-8"))["status"] == "failed_retained"


def test_identical_existing_file_is_verified_not_replaced(tmp_path):
    source, target = tree(tmp_path)
    copied = target / "src/package/core.py"
    copied.parent.mkdir(parents=True)
    copied.write_bytes((source / "src/package/core.py").read_bytes())
    receipt = copy_workspace(source, target, target / "migration.json")
    assert (
        next(r for r in receipt["files"] if r["relative_path"] == "src/package/core.py")["action"]
        == "verified_existing"
    )


@pytest.mark.parametrize("kind", ["same", "child", "ancestor"])
def test_overlapping_roots_rejected(tmp_path, kind):
    source, target = tree(tmp_path)
    target = source if kind == "same" else source / "child" if kind == "child" else tmp_path
    with pytest.raises(ValueError, match="independent"):
        copy_workspace(source, target, target / "migration.json")


def test_receipt_must_be_new_and_inside_destination(tmp_path):
    source, target = tree(tmp_path)
    with pytest.raises(ValueError):
        copy_workspace(source, target, source / "unsafe.json")
    (target / "exists.json").write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError):
        copy_workspace(source, target, target / "exists.json")


def test_failed_io_retains_explicit_failure(tmp_path, monkeypatch):
    source, target = tree(tmp_path)
    original = Path.open

    def fail(path, *args, **kwargs):
        if path == source / "src/package/core.py":
            raise OSError("software migration read failure")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail)
    with pytest.raises(OSError):
        copy_workspace(source, target, target / "migration.json")
    receipt = json.loads((target / "migration.json").read_text("utf-8"))
    assert receipt["status"] == "failed_retained"
    assert "migration read failure" in receipt["error"]["message"]


def test_runtime_is_an_explicit_copy_option(tmp_path):
    source, _ = tree(tmp_path)
    (source / ".venv").mkdir()
    (source / ".venv/pyvenv.cfg").write_text("test environment", encoding="utf-8")
    files, _ = inventory(source, include_runtime=False)
    assert all(not r.relative_to(source).as_posix().startswith(".venv/") for r in files)
    files, _ = inventory(source, include_runtime=True)
    assert source / ".venv/pyvenv.cfg" in files
