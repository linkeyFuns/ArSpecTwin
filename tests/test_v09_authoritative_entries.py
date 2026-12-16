"""Executable task bindings and compatible REST/CLI scientific calls."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from arspectwin.cli import app as cli
from arspectwin.simulate.authoritative_entries import (
    AUTHORITATIVE_TASK_BY_ID,
    AUTHORITATIVE_TASK_ENTRIES,
    fit_synthetic_line,
)
from arspectwin.simulate.synthetic_line_fit import LineFitRequest
from backend.main import app as web


def test_research_task_operations_are_executable_and_unambiguous() -> None:
    for task in AUTHORITATIVE_TASK_ENTRIES:
        names = {operation.__name__ for operation in task.operations}
        assert len(names) == len(task.operations) > 0
        for operation in task.operations:
            assert task.operation(operation.__name__) is operation
        with pytest.raises(KeyError, match="Unknown operation"):
            task.operation("nonexistent_scientific_task")


@pytest.mark.parametrize("payload", [{}, {"line_center_nm": 751.52, "max_evaluations": 1}])
def test_synthetic_fit_rest_and_cli_reuse_same_use_case(
    payload: dict[str, float], tmp_path: Path,
) -> None:
    case = AUTHORITATIVE_TASK_BY_ID["line_id_and_fit"]
    assert case.operation("fit_synthetic_line") is fit_synthetic_line
    expected = fit_synthetic_line(LineFitRequest.model_validate(payload)).model_dump(mode="json")
    response = TestClient(web).post("/api/fit/line", json=payload)
    assert response.status_code == 200, response.text
    assert response.json() == expected

    request_file = tmp_path / "line-fit.json"
    request_file.write_text(json.dumps(payload), encoding="utf-8")
    result = CliRunner().invoke(cli, ["simulate", "fit-synthetic-line", str(request_file)])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output) == expected
