"""Run actual PowerShell preflight from outside the project; never start a service here."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


pytestmark = [
    pytest.mark.requires_pwsh,
    pytest.mark.requires_prepared_venv,
    pytest.mark.local_reports,
]


def invoke(cwd, *arguments):
    shell = shutil.which("pwsh") or shutil.which("powershell")
    assert shell, "PowerShell required for the Windows launcher"
    return subprocess.run(
        [
            shell,
            "-NoProfile",
            "-File",
            str(ROOT / "scripts" / "legacy" / "Start-ArSpecTwin-Configured.ps1"),
            "-CheckOnly",
            *arguments,
        ],
        cwd=cwd,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )


def test_preflight_preserves_arguments_and_does_not_start_or_create(tmp_path):
    session = tmp_path / "configured session with spaces"
    result = invoke(tmp_path, "-SessionDirectory", str(session))
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    assert plan["status"] == "planned_only"
    assert plan["scientific_execution_requested"] is False
    assert Path(plan["working_directory"]) == ROOT
    assert plan["arguments"][4] == "workflows.serve_m2_configured_integrated"
    assert plan["arguments"][-1] == str(session) and not session.exists()
    assert plan["configured_page"] == "/configured/index.zh.html"


def test_default_preflight_selects_fresh_path_without_creating_it(tmp_path):
    result = invoke(tmp_path)
    assert result.returncode == 0, result.stderr
    path = json.loads(result.stdout)["arguments"][-1]
    assert path.startswith("reports/configured_session_") and not (ROOT / path).exists()


def test_existing_session_is_preserved(tmp_path):
    sentinel = tmp_path / "keep.txt"
    sentinel.write_text("keep")
    result = invoke(tmp_path, "-SessionDirectory", str(tmp_path))
    assert result.returncode != 0 and sentinel.read_text() == "keep"


def test_missing_inventory_cannot_create_session(tmp_path):
    session = tmp_path / "new"
    result = invoke(
        tmp_path,
        "-CompatibilityDirectory",
        str(tmp_path / "absent"),
        "-SessionDirectory",
        str(session),
    )
    assert result.returncode != 0 and not session.exists()
