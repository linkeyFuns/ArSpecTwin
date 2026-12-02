"""Shared pytest configuration for local-artifact isolation.

`reports/` and `data/raw/` are intentionally excluded from version control, so a
fresh clone cannot run tests that read them. These markers let CI and other
machines distinguish "local artifact missing" from a real code regression.
"""

import shutil
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
REPORTS = REPO_ROOT / "reports"
RAW = REPO_ROOT / "data" / "raw"
PROCESSED = REPO_ROOT / "data" / "processed"
PREPARED_VENV = REPO_ROOT / ".venv-engineering-20261023"
PREPARED_PYTHON = PREPARED_VENV / "Scripts" / "python.exe"
PREPARED_PYTHON_POSIX = PREPARED_VENV / "bin" / "python"


def _has_payload(path: Path) -> bool:
    """Directory placeholders such as .gitkeep do not count as local artifacts."""
    if not path.is_dir():
        return False
    try:
        return any(child.name != ".gitkeep" for child in path.iterdir())
    except OSError:
        return False


def _skip_marked(items, marker: str, available: bool, reason: str) -> None:
    if available:
        return
    for item in items:
        if marker in item.keywords:
            item.add_marker(pytest.mark.skip(reason=reason))


def pytest_collection_modifyitems(config, items) -> None:
    _skip_marked(
        items,
        "local_reports",
        _has_payload(REPORTS),
        f"local reports directory is empty or absent: {REPORTS}",
    )
    _skip_marked(
        items,
        "local_raw_data",
        _has_payload(RAW),
        f"local raw-data directory is empty or absent: {RAW}",
    )
    _skip_marked(
        items,
        "local_processed_data",
        _has_payload(PROCESSED),
        f"local processed-data directory is empty or absent: {PROCESSED}",
    )
    _skip_marked(
        items,
        "requires_pwsh",
        bool(shutil.which("pwsh") or shutil.which("powershell")),
        "PowerShell is not available",
    )
    _skip_marked(
        items,
        "requires_prepared_venv",
        PREPARED_PYTHON.is_file() or PREPARED_PYTHON_POSIX.is_file(),
        f"prepared environment is absent: {PREPARED_VENV}",
    )
