"""Real PowerShell launcher planning from outside the project and failure handling."""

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


def invoke(cwd, *args):
    shell = shutil.which("pwsh") or shutil.which("powershell")
    assert shell, "Windows PowerShell is required for this launcher test"
    return subprocess.run(
        [
            shell,
            "-NoProfile",
            "-File",
            str(ROOT / "scripts" / "legacy" / "Start-ArSpecTwin-Research-Demo.ps1"),
            "-CheckOnly",
            *args,
        ],
        cwd=cwd,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )


def test_preflight_preserves_spaced_arguments_and_does_not_create_session(tmp_path):
    target = tmp_path / "session with spaces"
    result = invoke(tmp_path, "-SessionDirectory", str(target))
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)
    assert plan["status"] == "planned_only" and plan["scientific_execution_requested"] is False
    assert Path(plan["working_directory"]) == ROOT
    assert plan["arguments"][4] == "workflows.serve_m2_pixel_residuals"
    assert plan["arguments"][-1] == str(target)
    assert not target.exists()


def test_existing_session_is_preserved(tmp_path):
    sentinel = tmp_path / "keep.txt"
    sentinel.write_text("keep")
    result = invoke(tmp_path, "-SessionDirectory", str(tmp_path))
    assert result.returncode != 0
    assert sentinel.read_text() == "keep"


def test_missing_inventory_fails_without_creating_session(tmp_path):
    target = tmp_path / "new-session"
    result = invoke(
        tmp_path,
        "-CompatibilityDirectory",
        str(tmp_path / "missing"),
        "-SessionDirectory",
        str(target),
    )
    assert result.returncode != 0 and not target.exists()
