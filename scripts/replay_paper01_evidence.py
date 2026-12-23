"""Replay all Paper 1 milestones into fresh run IDs and link figures plus evidence index."""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

try:
    from .paper01_common import EVIDENCE_ROOT, ROOT, write_json_artifact
except ImportError:
    from paper01_common import EVIDENCE_ROOT, ROOT, write_json_artifact

MILESTONE_SPECS = (
    ("ATM-03R", "scripts/run_atm03r_audit.py", ()),
    ("ATM-04", "scripts/run_atm04_robust_inversion.py", ("--pixel-cases", "26")),
    ("ATM-05", "scripts/run_atm05_identifiability.py", ("--refined-points", "81")),
    ("ATM-06", "scripts/run_atm06_instrument_limits.py", ()),
    ("ATM-07", "scripts/run_atm07_mismatch_uncertainty.py", ("--draws", "100")),
)


def _fresh_run_id() -> str:
    return uuid4().hex[:12]


def _write_failure_json(run_dir: Path, payload: dict[str, Any]) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    failure_path = run_dir / "failure.json"
    if not failure_path.exists():
        write_json_artifact(failure_path, payload)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    arguments = parser.parse_args()
    replay_id = _fresh_run_id()
    replay_dir = EVIDENCE_ROOT / "replay-runs" / replay_id
    replay_dir.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    run_ids: dict[str, str] = {}
    steps: list[dict[str, Any]] = []

    for milestone, script, extra in MILESTONE_SPECS:
        fresh = _fresh_run_id()
        run_ids[milestone] = fresh
        cmd = [sys.executable, script, "--run-id", fresh, *extra]
        if milestone in ("ATM-04", "ATM-05", "ATM-06", "ATM-07"):
            cmd.extend(["--workers", str(arguments.workers)])
        if milestone == "ATM-04":
            cmd.extend(["--pixel-workers", str(arguments.workers)])
        step_started = time.perf_counter()
        completed = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        elapsed = time.perf_counter() - step_started
        (replay_dir / f"{milestone.replace('-', '_').lower()}.stdout.txt").write_text(
            completed.stdout,
            encoding="utf-8",
            newline="\n",
        )
        (replay_dir / f"{milestone.replace('-', '_').lower()}.stderr.txt").write_text(
            completed.stderr,
            encoding="utf-8",
            newline="\n",
        )
        record = {
            "milestone": milestone,
            "run_id": fresh,
            "script": script,
            "returncode": completed.returncode,
            "elapsed_s": elapsed,
            "stdout_log": (replay_dir / f"{milestone.replace('-', '_').lower()}.stdout.txt")
            .relative_to(ROOT)
            .as_posix(),
        }
        steps.append(record)
        write_json_artifact(
            replay_dir / "replay_summary.json",
            {
                "replay_id": replay_id,
                "status": "running",
                "steps": steps,
                "milestone_run_ids": run_ids,
            },
        )
        if completed.returncode != 0:
            record["status"] = "failed"
            _write_failure_json(
                EVIDENCE_ROOT / _run_subfolder(milestone) / fresh,
                {
                    "milestone": milestone,
                    "run_id": fresh,
                    "replay_id": replay_id,
                    "status": "failed",
                    "returncode": completed.returncode,
                    "stderr_tail": completed.stderr[-4000:],
                    "command": [str(x) for x in cmd],
                },
            )
            write_json_artifact(
                replay_dir / "replay_summary.json",
                {
                    "replay_id": replay_id,
                    "status": "failed",
                    "failed_milestone": milestone,
                    "steps": steps,
                    "milestone_run_ids": run_ids,
                },
            )
            print(json.dumps(record, ensure_ascii=False, indent=2))
            return 1
        record["status"] = "completed"
        print(f"[replay {replay_id}] {milestone} -> {fresh} ({elapsed:.1f} s)", flush=True)

    figures_id = _fresh_run_id()
    run_ids["FIGURES"] = figures_id
    fig_cmd = [
        sys.executable,
        "scripts/build_paper01_figures.py",
        "--run-id",
        figures_id,
        "--atm03r-run-id",
        run_ids["ATM-03R"],
        "--atm04-run-id",
        run_ids["ATM-04"],
        "--atm05-run-id",
        run_ids["ATM-05"],
        "--atm06-run-id",
        run_ids["ATM-06"],
        "--atm07-run-id",
        run_ids["ATM-07"],
    ]
    fig_step = _run_linked_step("FIGURES", figures_id, fig_cmd, replay_dir, ROOT)
    steps.append(fig_step)
    if fig_step["status"] != "completed":
        write_json_artifact(replay_dir / "replay_summary.json", {
            "replay_id": replay_id, "status": "failed", "failed_milestone": "FIGURES",
            "steps": steps, "milestone_run_ids": run_ids,
        })
        print(json.dumps({"replay_id": replay_id, "status": "failed", "failed_milestone": "FIGURES"}, ensure_ascii=False, indent=2))
        return 1

    evidence_id = _fresh_run_id()
    run_ids["EVIDENCE"] = evidence_id
    idx_cmd = [
        sys.executable,
        "scripts/build_paper01_evidence_index.py",
        "--run-id",
        evidence_id,
        "--atm03r-run-id",
        run_ids["ATM-03R"],
        "--atm04-run-id",
        run_ids["ATM-04"],
        "--atm05-run-id",
        run_ids["ATM-05"],
        "--atm06-run-id",
        run_ids["ATM-06"],
        "--atm07-run-id",
        run_ids["ATM-07"],
        "--figures-run-id",
        figures_id,
    ]
    steps.append(_run_linked_step("EVIDENCE", evidence_id, idx_cmd, replay_dir, ROOT))
    all_ok = all(step.get("status") == "completed" for step in steps)
    summary = {
        "replay_id": replay_id,
        "status": "completed" if all_ok else "failed",
        "milestone_run_ids": run_ids,
        "steps": steps,
        "reusable_replay_command": ".venv/Scripts/python.exe scripts/replay_paper01_evidence.py",
        "total_elapsed_s": time.perf_counter() - started,
    }
    write_json_artifact(replay_dir / "replay_summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


def _run_subfolder(milestone: str) -> str:
    return {
        "ATM-03R": "atm03r-runs",
        "ATM-04": "atm04-runs",
        "ATM-05": "atm05-runs",
        "ATM-06": "atm06-runs",
        "ATM-07": "atm07-runs",
    }[milestone]


def _run_linked_step(
    label: str,
    fresh: str,
    cmd: list[str],
    replay_dir: Path,
    root: Path,
) -> dict[str, Any]:
    started = time.perf_counter()
    completed = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    elapsed = time.perf_counter() - started
    stem = label.lower().replace("-", "_")
    (replay_dir / f"{stem}.stdout.txt").write_text(completed.stdout, encoding="utf-8", newline="\n")
    (replay_dir / f"{stem}.stderr.txt").write_text(completed.stderr, encoding="utf-8", newline="\n")
    status = "completed" if completed.returncode == 0 else "failed"
    if status == "failed":
        subfolder = {"FIGURES": "figures", "EVIDENCE": "evidence-runs"}[label]
        _write_failure_json(
            EVIDENCE_ROOT / subfolder / fresh,
            {
                "milestone": label, "run_id": fresh, "status": "failed",
                "returncode": completed.returncode,
                "stderr_tail": completed.stderr[-2000:], "command": cmd,
            },
        )
    return {
        "milestone": label,
        "run_id": fresh,
        "command": cmd,
        "returncode": completed.returncode,
        "elapsed_s": elapsed,
        "status": status,
        "stderr_tail": completed.stderr[-2000:] if completed.returncode != 0 else None,
    }


if __name__ == "__main__":
    raise SystemExit(main())
