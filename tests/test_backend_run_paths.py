"""The run service must only address directories inside ``runs/``.

``Path / absolute`` resets the base and ``..`` walks out, so an unvalidated ``run_id``
turned the D6 endpoints into "validate any directory and write a zip into it". These
tests pin both layers: the HTTP boundary (422) and the service guard (blocked).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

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
            response = client.post(f"/api/run/{route}", json={"run_id": run_id})
            assert response.status_code == 422, (route, run_id, response.text)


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
