"""Unit checks for the local-artifact isolation helpers in ``conftest.py``."""

import importlib.util
from pathlib import Path

import pytest

_CONFTEST = Path(__file__).with_name("conftest.py")
_SPEC = importlib.util.spec_from_file_location("_isolation_conftest", _CONFTEST)
assert _SPEC is not None and _SPEC.loader is not None
isolation = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(isolation)


class _FakeItem:
    def __init__(self, *markers: str) -> None:
        self.keywords = set(markers)
        self.added: list[object] = []

    def add_marker(self, marker: object) -> None:
        self.added.append(marker)


def test_has_payload_requires_a_real_file(tmp_path: Path) -> None:
    assert not isolation._has_payload(tmp_path / "missing")

    placeholder = tmp_path / "placeholder"
    placeholder.mkdir()
    (placeholder / ".gitkeep").touch()
    assert not isolation._has_payload(placeholder)

    empty_nested = placeholder / "nested"
    empty_nested.mkdir()
    assert not isolation._has_payload(placeholder)

    (empty_nested / "values.csv").write_text("x\n", encoding="utf-8")
    assert isolation._has_payload(placeholder)


def test_prepared_python_requires_the_legacy_windows_path(tmp_path: Path) -> None:
    posix = tmp_path / "venv"
    (posix / "bin").mkdir(parents=True)
    (posix / "bin" / "python").touch()
    assert not isolation._prepared_python_available(posix)

    (posix / "Scripts").mkdir()
    (posix / "Scripts" / "python.exe").touch()
    assert isolation._prepared_python_available(posix)


def test_skip_marked_only_touches_requested_items() -> None:
    marked = _FakeItem("local_reports")
    other = _FakeItem("local_raw_data")
    isolation._skip_marked([marked, other], "local_reports", False, "missing")
    assert len(marked.added) == 1
    assert not other.added

    available = _FakeItem("local_reports")
    isolation._skip_marked([available], "local_reports", True, "missing")
    assert not available.added


@pytest.mark.parametrize("available", [True, False])
def test_missing_requirements_do_not_change_collection_when_available(
    available: bool,
) -> None:
    item = _FakeItem("requires_pwsh")
    isolation._skip_marked([item], "requires_pwsh", available, "no shell")
    assert bool(item.added) is (not available)
