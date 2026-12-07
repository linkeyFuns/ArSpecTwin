"""One metadata-only migration/recipe handoff. Refuse replay and retain failures."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import numpy as np

import arspectwin
from arspectwin.learn.m1_frozen_predictor import read_json
from arspectwin.platform.m1_demo_hub import DemoHub
from arspectwin.platform.m1_native_jobs import now
from arspectwin.platform.m1_scenario_browser import ScenarioBrowser
from arspectwin.simulate import m1_scenario_pipeline as pipeline
from arspectwin.simulate.m1_scenario_recipe_builder import (
    CONFIG,
    REGISTRATION,
    build_recipe,
    inspect_recipe,
)
from workflows import serve_migrated_workspace as entry
from workflows.copy_project_workspace import file_hash, no_links

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "migrations/20261007_v0.1.0"
RECIPE = ROOT / "reports/m1_scenario_recipe_20261008_v0.1.0"
TASK = ROOT / "reports/m1_scenario_prepared_20261008_v0.1.0"
REQUEST = ROOT / "configs/simulate/ar_i_m1_recipe_build_stage131_v0.1.0.yaml"


def forbidden(*args: Any, **kwargs: Any) -> Any:
    raise RuntimeError("migration metadata audit must not decode NPZ or run science")


def save_new(path: Path, value: dict[str, Any]) -> None:
    no_links(path)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def main() -> None:
    output = EVIDENCE / "migration-and-recipe-audit-final.json"
    if output.exists() or RECIPE.exists() or TASK.exists():
        raise FileExistsError("new handoff directories required; no replay/overwrite")
    receipt: dict[str, Any] = dict(
        schema_version="1.0.0",
        created_utc=now(),
        status="checking",
        scientific_calls=0,
        array_decodes=0,
        opened_listeners=0,
        old_report_paths_rewritten=False,
        historical_root_still_required=True,
    )
    try:
        links = entry.load_links(EVIDENCE / "legacy-links.json")
        entry.assert_local_package()
        receipt["python_executable"] = sys.executable
        receipt["package_source"] = arspectwin.__file__
        copied = read_json(EVIDENCE / "copy-receipt-final.json")
        if copied["status"] != "copied_byte_identical":
            raise ValueError("complete byte-copy receipt required")
        original = Path(links["source_root"])
        by_relative = {r["relative_path"]: r for r in copied["files"]}
        receipt["copy"] = dict(
            files=len(by_relative),
            bytes=copied["planned_bytes"],
            skipped_entries=len(copied["skipped"]),
        )
        # Verify critical historical originals AND their copied bytes, without repinning history.
        startup = read_json(
            original
            / "reports/m1_scenario_browser_evidence_20261007_v0.1.0/final-review/startup.json"
        )
        preserved = {}
        for group in ("protected_files", "science_files", "source_bindings"):
            records = startup[group]
            for row in records:
                path = Path(row["path"])
                no_links(path)
                relative = path.relative_to(original).as_posix()
                if (
                    file_hash(path) != row["sha256"]
                    or by_relative[relative]["sha256"] != row["sha256"]
                    or file_hash(ROOT / relative) != row["sha256"]
                ):
                    raise ValueError("historical/copy drift: " + relative)
            preserved[group] = len(records)
        receipt["byte_preservation"] = preserved
        pth = ".venv/Lib/site-packages/__editable__.arspectwin-0.1.0.pth"
        receipt["runtime_path_adaptation"] = dict(
            relative_path=pth,
            copied_sha256=by_relative[pth]["sha256"],
            current_sha256=file_hash(ROOT / pth),
            new_src=str(ROOT / "src"),
            console_executable_shims_relocated=False,
        )
        # Guard both array loading and the original scientific coordinator during all API checks.
        with patch.object(np, "load", forbidden), patch.object(pipeline, "run_pipeline", forbidden):
            with DemoHub(links["entries"]["demo"]["config_path"]) as demo:
                receipt["saved_demo"] = demo.metadata()
            app = ScenarioBrowser(links["entries"]["scenarios"]["config_path"])
            try:
                receipt["historical_scenario_entry"] = dict(
                    sources=len(app.sources), recipes=len(app.recipes), archives=len(app.archives)
                )
            finally:
                app.close()
            build_recipe(REQUEST, RECIPE)
            generated = inspect_recipe(RECIPE)
            receipt["recipe"] = {
                key: generated[key]
                for key in (
                    "directory",
                    "recipe_id",
                    "status",
                    "source_points",
                    "observation_slots",
                    "branch_slots",
                    "budget",
                    "inherited_budget_ceilings_raised",
                )
            }
            app = ScenarioBrowser(RECIPE / REGISTRATION)
            try:
                receipt["new_recipe_entry"] = dict(
                    sources=len(app.sources), recipes=len(app.recipes), archives=len(app.archives)
                )
            finally:
                app.close()
            task = pipeline.prepare_pipeline(RECIPE / CONFIG, TASK)
            state = pipeline.inspect_pipeline(task)
            if (
                state["status"] != "prepared"
                or (TASK / pipeline.CLAIM).exists()
                or any(state[k] != 0 for k in pipeline.COUNTERS)
                or state["budget"] != generated["budget"]
            ):
                raise ValueError("preparation must remain metadata-only within preview budget")
            receipt["prepared_task"] = dict(
                directory=str(task),
                status=state["status"],
                budget=state["budget"],
                counters={k: state[k] for k in pipeline.COUNTERS},
                inputs_sha256=file_hash(task / pipeline.INPUTS),
                state_sha256=file_hash(task / pipeline.STATE),
                runner_claim_exists=False,
            )
        wrapper_checks = []
        # Actual PowerShell wrapper called from outside the project; CheckOnly opens no listener.
        for mode in ("demo", "scenarios"):
            completed = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-File",
                    str(ROOT / "scripts/legacy/Start-ArSpecTwin-Migrated.ps1"),
                    "-Mode",
                    mode,
                    "-CheckOnly",
                ],
                cwd=ROOT.parent,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
                check=False,
            )
            wrapper_checks.append(
                dict(
                    mode=mode,
                    returncode=completed.returncode,
                    stdout=completed.stdout,
                    stderr=completed.stderr,
                )
            )
            if completed.returncode:
                receipt["wrapper_checks"] = wrapper_checks
                raise RuntimeError("migration wrapper CheckOnly failed")
        receipt["wrapper_checks"] = wrapper_checks
        receipt["owned_app_resources_closed"] = True
        receipt["status"] = "passed"
    except BaseException as error:
        receipt["status"] = "failed_retained"
        receipt["error"] = dict(type=type(error).__name__, message=str(error))
        save_new(output, receipt)
        raise
    save_new(output, receipt)
    print(
        json.dumps(
            {
                key: receipt[key]
                for key in (
                    "status",
                    "copy",
                    "byte_preservation",
                    "recipe",
                    "prepared_task",
                    "scientific_calls",
                    "array_decodes",
                )
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
