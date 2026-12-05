"""Shared pytest configuration for local-artifact isolation.

`reports/` and `data/raw/` are intentionally excluded from version control, so a
fresh clone cannot run tests that read them. These markers let CI and other
machines distinguish "local artifact missing" from a real code regression.
"""

import os
import shutil
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
REPORTS = REPO_ROOT / "reports"
RAW = REPO_ROOT / "data" / "raw"
PROCESSED = REPO_ROOT / "data" / "processed"
PREPARED_VENV = REPO_ROOT / ".venv-engineering-20261023"


def pytest_configure(config: pytest.Config) -> None:
    """Give every pytest process its own ``basetemp``.

    The system temp root is unusable on this machine (WinError 5) and project-internal
    temp dirs hit a sandbox rmtree defect, so the run must stay in a repo-sibling
    directory. A single shared sibling directory made two concurrent runs delete each
    other's ``tmp_path`` (one full-suite run ended in FileExistsError); a per-process
    suffix keeps the machine workaround while making concurrent runs independent.
    An explicit ``--basetemp`` on the command line still wins.
    """

    if config.option.basetemp:
        return
    config.option.basetemp = str(REPO_ROOT.parent / f"pytest-tmp-arspectwin-{os.getpid()}")


def _has_payload(path: Path) -> bool:
    """Placeholder-only directories do not count as usable local artifacts."""
    if not path.is_dir():
        return False
    try:
        return any(
            child.is_file() and child.name != ".gitkeep" for child in path.rglob("*")
        )
    except OSError:
        return False


def _prepared_python_available(venv: Path) -> bool:
    """The legacy workflows invoke ``Scripts/python.exe`` verbatim on every OS."""
    return (venv / "Scripts" / "python.exe").is_file()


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
        _prepared_python_available(PREPARED_VENV),
        f"prepared environment is absent: {PREPARED_VENV}",
    )
