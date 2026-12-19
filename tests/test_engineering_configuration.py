"""Regression checks for existing CI intent and local test-output hygiene."""

import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_ci_uses_literal_event_key_and_retains_existing_checks():
    # BaseLoader avoids YAML1.1 converting unquoted `on` to a Python boolean.
    workflow = yaml.load(
        (ROOT / ".github/workflows/ci.yml").read_text("utf-8"), Loader=yaml.BaseLoader
    )
    assert "on" in workflow, "GitHub Actions requires the literal 'on' event key"
    assert set(workflow["on"]) == {"push", "pull_request", "workflow_dispatch"}
    job = workflow["jobs"]["quality"]
    assert job["strategy"]["matrix"]["python-version"] == ["3.12", "3.13"]
    assert [s["run"] for s in job["steps"] if "run" in s] == [
        'python -m pip install -e ".[dev,web]"',
        "python -m ruff check .",
        "python -m mypy src backend",
        "python -m scripts.audit_package_imports --check",
        "python -m pytest tests/test_backend_*.py -q",
        'python -m pytest -m "not local_reports and not local_raw_data and not '
        'local_processed_data and not requires_pwsh and not requires_prepared_venv" '
        "--cov=arspectwin --cov=backend --cov-report=term-missing "
        "--cov-report=json:v09-coverage.json",
        "python -m scripts.check_architecture_compliance --coverage-json v09-coverage.json",
        "python docs/textbook/verify_textbook.py",
    ]
    frontend = workflow["jobs"]["frontend"]
    assert frontend["runs-on"] == "ubuntu-latest"
    assert [s["run"] for s in frontend["steps"] if "run" in s] == [
        "npm ci",
        "npm run lint",
        "npm run build",
        "npm test",
        'python -m pip install -e ".[web]"',
        "npx playwright install --with-deps --only-shell chromium",
        "npm run test:e2e",
    ]
    full = workflow["jobs"]["full"]
    assert full["if"] == "github.event_name == 'workflow_dispatch'"
    assert [s["run"] for s in full["steps"] if "run" in s] == [
        'python -m pip install -e ".[dev,web]"',
        "python -m pytest -ra",
    ]


@pytest.mark.parametrize(
    "directory", [".pytest-stage999-check", ".pytest-step999-check", ".pytest_tmp_response999"]
)
def test_local_test_output_families_are_ignored_by_git(directory):
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", f"{directory}/probe.txt"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr or f"unignored test output: {directory}"
