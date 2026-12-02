"""Tests for bounded atomic-replacement retries."""

import os
from pathlib import Path

import pytest

from arspectwin import atomic_io


def test_replace_with_retry_handles_transient_permission_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.json"
    target = tmp_path / "target.json"
    source.write_text("new", encoding="utf-8")
    target.write_text("old", encoding="utf-8")
    real_replace = os.replace

    calls = 0

    def flaky_replace(
        source_path: str | os.PathLike[str], target_path: str | os.PathLike[str]
    ) -> None:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise PermissionError(5, "locked")
        real_replace(source_path, target_path)

    monkeypatch.setattr(atomic_io.os, "replace", flaky_replace)
    atomic_io.replace_with_retry(source, target, attempts=5, delay_s=0)
    assert calls == 3
    assert target.read_text(encoding="utf-8") == "new"


def test_replace_with_retry_reraises_after_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.json"
    target = tmp_path / "target.json"
    source.write_text("new", encoding="utf-8")
    target.write_text("old", encoding="utf-8")

    def locked(source_path: object, target_path: object) -> None:
        raise PermissionError(5, "locked")

    monkeypatch.setattr(atomic_io.os, "replace", locked)
    with pytest.raises(PermissionError):
        atomic_io.replace_with_retry(source, target, attempts=3, delay_s=0)
    assert target.read_text(encoding="utf-8") == "old"


def test_replace_with_retry_rejects_nonpositive_budget(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="attempts"):
        atomic_io.replace_with_retry(tmp_path / "a", tmp_path / "b", attempts=0)
