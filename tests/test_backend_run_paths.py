"""The run service must only address directories inside ``runs/``.

``Path / absolute`` resets the base and ``..`` walks out, so an unvalidated ``run_id``
turned the D6 endpoints into "validate any directory and write a zip into it". These
tests pin both layers: the HTTP boundary (422) and the service guard (blocked).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from arspectwin.run import RunBlockedError
from backend import runs
from backend.main import app
from backend.schemas import SyntheticRunRequest

ESCAPES = [
    "../../etc",
    "..",
    "../outside",
    "C:/Windows",
    "C:\\Windows",
    "/tmp",
    "",
    "abcdefghijkl",  # right length, wrong alphabet
]


@pytest.mark.parametrize("run_id", ESCAPES)
def test_service_rejects_run_ids_that_leave_the_runs_directory(run_id: str) -> None:
    assert runs.validate_artifact(run_id).reason_code == "run_id_invalid"
    assert runs.backup(run_id).reason_code == "run_id_invalid"
    assert runs.restore(run_id).reason_code == "run_id_invalid"


@pytest.mark.parametrize("run_id", ESCAPES)
def test_http_rejects_non_canonical_run_ids_before_touching_disk(run_id: str) -> None:
    with TestClient(app) as client:
        for route in ("validate-artifact", "backup", "restore"):
            retired = client.post(f"/api/run/{route}", json={"run_id": run_id})
            assert retired.status_code in (404, 405), (route, run_id, retired.text)
        replay = client.post(f"/api/scene-lab/virtual/runs/{run_id}/replay")
        assert replay.status_code in (400, 404, 405, 422), (run_id, replay.text)
        diag = client.get(f"/api/diagnostics/runs/{run_id}/manifest.json")
        assert diag.status_code in (400, 404, 422), (run_id, diag.text)


def test_invalid_ids_leave_no_directory_behind() -> None:
    """Rejection must happen before ``mkdir``: a bad id may not create anything under runs/."""

    root = runs.RUNS_ROOT
    before = {child.name for child in root.iterdir()} if root.is_dir() else set()
    for run_id in ESCAPES:
        runs.validate_artifact(run_id)
        runs.backup(run_id)
        runs.restore(run_id)
    after = {child.name for child in root.iterdir()} if root.is_dir() else set()
    assert after - before == set()


@pytest.mark.skipif(sys.platform != "win32", reason="directory junctions are Windows-only")
def test_directory_junction_escape_is_rejected(tmp_path: Path) -> None:
    """A reparse point inside ``runs/`` must not redirect validation or writes outside it.

    Symlinks need elevation on this host, but junctions do not, and ``Path.resolve()``
    follows them the same way — so this is the reachable variant of the escape.
    """

    root = runs.RUNS_ROOT
    root.mkdir(parents=True, exist_ok=True)
    link = root / "0123456789ab"
    canary = tmp_path / "canary"
    canary.mkdir()
    created = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(canary)],
        capture_output=True,
        check=False,
    )
    if created.returncode != 0:
        detail = (created.stderr or created.stdout or b"").decode("utf-8", "replace").strip()
        pytest.skip(f"junction creation unavailable: {detail}")
    try:
        assert link.resolve() == canary.resolve()
        with pytest.raises(RunBlockedError):
            runs._run_dir(link.name)
        for operation in (runs.validate_artifact, runs.backup, runs.restore):
            outcome = operation(link.name)
            assert outcome.status == "blocked"
            assert outcome.reason_code == "run_id_invalid"
        assert not (canary / "run.zip").exists()
    finally:
        try:
            os.rmdir(link)
        except OSError:
            subprocess.run(["cmd", "/c", "rmdir", str(link)], capture_output=True, check=False)


def test_valid_run_id_cannot_be_redirected_outside_runs_root(tmp_path: Path) -> None:
    """A canonical id is still contained: the resolved path stays under ``runs/``."""

    resolved = runs._run_dir("0123456789ab")
    assert resolved.is_relative_to(runs.RUNS_ROOT.resolve())
    assert resolved.parent == runs.RUNS_ROOT.resolve()


def test_execute_round_trip_still_resolves_a_real_run() -> None:
    """Guard against over-tightening: an id issued by ``execute`` keeps working."""

    result = runs.execute(SyntheticRunRequest(sample_count=101, scan_center_count=3))
    assert result.status == "valid"
    assert runs.RUN_ID_PATTERN.fullmatch(result.run_id)
    assert runs.validate_artifact(result.run_id).status == "valid"
