"""Runtime code identity hashing shared by run manifests and provenance ledgers."""

from __future__ import annotations

import subprocess

from arspectwin.atomic import file_sha256
from arspectwin.run import _digest
from backend.runs import PROJECT_ROOT

UNIFIED_RUN_MANIFEST_SCHEMA = "v091_run_manifest/1"


def _commit() -> str | None:
    try:
        git = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return git.stdout.strip() if git.returncode == 0 else None


def _code_hashes() -> dict[str, str]:
    paths = (
        "backend/virtual_lab.py",
        "src/arspectwin/instrument/general.py",
        "src/arspectwin/instrument/sr430.py",
        "src/arspectwin/simulate/broadband_forward.py",
        "src/arspectwin/simulate/scene.py",
        "src/arspectwin/simulate/scene_observation.py",
        "src/arspectwin/spectra/contract_v2.py",
    )
    return {path: file_sha256(PROJECT_ROOT / path) for path in paths}


def _source_tree_digest() -> str:
    """Fingerprint the application source files present at server startup."""
    paths = [PROJECT_ROOT / "pyproject.toml"]
    for package in ("backend", "src/arspectwin"):
        paths.extend((PROJECT_ROOT / package).rglob("*.py"))
    return _digest({
        path.relative_to(PROJECT_ROOT).as_posix(): file_sha256(path) for path in paths
    })


CODE_IDENTITY = {
    "git_commit": _commit(),
    "code_sha256": _code_hashes(),
    "source_tree_sha256": _source_tree_digest(),
}
