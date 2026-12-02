"""Focused Python-entry handoff after a retained legacy PowerShell policy failure."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from workflows.copy_project_workspace import file_hash, no_links

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "migrations/20261007_v0.1.0"


def main() -> None:
    output = EVIDENCE / "handoff-receipt.json"
    no_links(output)
    if output.exists():
        raise FileExistsError("new handoff receipt required")
    audit = json.loads((EVIDENCE / "migration-and-recipe-audit-final.json").read_text("utf-8"))
    if audit["error"]["message"] != "migration wrapper CheckOnly failed":
        raise ValueError("only the recorded launcher failure can be handled here")
    task = audit["prepared_task"]
    if task["status"] != "prepared" or any(task["counters"].values()):
        raise ValueError("prepared metadata-only task required")
    directory = Path(task["directory"])
    for name, key in (
        ("scenario-pipeline.inputs.json", "inputs_sha256"),
        ("scenario-pipeline.state.json", "state_sha256"),
    ):
        no_links(directory / name)
        if file_hash(directory / name) != task[key]:
            raise ValueError("prepared checkpoint changed")
    checks = []
    value: dict[str, Any] = dict(
        status="checking",
        capability="stage131_workspace_copy_and_versioned_recipe",
        copy=audit["copy"],
        byte_preservation=audit["byte_preservation"],
        recipe=audit["recipe"],
        prepared_task=task,
        scientific_calls=0,
        array_decodes=0,
        historical_root_still_required=True,
        original_report_paths_rewritten=False,
        launcher_policy_changed=False,
        legacy_powershell_wrapper_status="restricted_policy_failure_retained",
        original_audit_sha256=file_hash(EVIDENCE / "migration-and-recipe-audit-final.json"),
        scoped_python_tests=48,
        strict_source_files=5,
    )
    try:
        for mode in ("demo", "scenarios"):
            completed = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    "-m",
                    "workflows.serve_migrated_workspace",
                    mode,
                    "--check-only",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="strict",
                timeout=180,
                check=False,
            )
            checks.append(
                dict(
                    mode=mode,
                    returncode=completed.returncode,
                    stdout=completed.stdout,
                    stderr=completed.stderr,
                )
            )
            if completed.returncode:
                raise RuntimeError("direct Python CheckOnly failed")
        value.update(
            status="passed_with_launcher_limitation",
            direct_python_checks=checks,
            supported_entry="destination Python -m workflows.serve_migrated_workspace",
            opened_listeners=0,
            owned_app_resources_closed=True,
        )
    except BaseException as error:
        value.update(
            status="failed_retained",
            direct_python_checks=checks,
            error=dict(type=type(error).__name__, message=str(error)),
        )
        raise
    finally:
        with output.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
    print(
        json.dumps(
            {
                k: value[k]
                for k in (
                    "status",
                    "copy",
                    "recipe",
                    "prepared_task",
                    "supported_entry",
                )
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
