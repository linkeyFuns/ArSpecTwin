# ruff: noqa: E501
"""Record executed repository check results for AKD-66 without altering tracked report artifacts."""

from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import UTC, datetime
from typing import Any

from scripts.akd_common import ROOT, write_json

OUTPUT = ROOT / "docs/AKD_66_REPO_CHECKS.json"
REPORT_FILES = (
    ROOT / "docs/reports/architecture-compliance.json",
    ROOT / "docs/reports/architecture-compliance.md",
    ROOT / "docs/reports/v091-architecture-compliance.json",
    ROOT / "docs/reports/v091-architecture-compliance.md",
)
TARGETED_TESTS = (
    "tests/test_adh13_15_akd57_66.py",
    "tests/test_adh13_literature_backfill.py",
    "tests/test_adh12_ionization_source_scenarios.py",
    "tests/test_adh11_nifs_data_retrieval.py",
    "tests/test_adh10_book_resources.py",
    "tests/test_adh_atomic_data_hub.py",
    "tests/test_akd47_56_unified_closure.py",
    "tests/test_akd43_44_ar2_4d4f_487p99.py",
    "tests/test_akd41_rr_dr_decomposition.py",
    "tests/test_akd31_38_science.py",
    "tests/test_akd81_92_physics_benchmarks.py",
    "tests/test_akd93_104_closure.py",
    "tests/test_crv1_closure.py",
    "tests/test_crv11_closure.py",
)


def _run(command: list[str], timeout: int = 600) -> dict[str, Any]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    started = time.perf_counter()
    completed = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False)
    output = (completed.stdout or "") + (("\n" + completed.stderr) if completed.stderr else "")
    return {
        "command": " ".join(command).replace(str(ROOT) + os.sep, "").replace(str(ROOT), "."),
        "returncode": completed.returncode,
        "elapsed_s": round(time.perf_counter() - started, 3),
        "output_tail": output.strip().splitlines()[-8:],
    }


def main() -> int:
    python = str(ROOT / ".venv/Scripts/python.exe")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    status = subprocess.run(["git", "status", "--short"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    snapshots = {path: path.read_bytes() for path in REPORT_FILES if path.is_file()}
    checks: dict[str, Any] = {}
    checks["ruff"] = _run([python, "-m", "ruff", "check", "."])
    checks["mypy"] = _run([python, "-m", "mypy", "src", "backend"])
    checks["targeted_pytest"] = _run([python, "-m", "pytest", *TARGETED_TESTS, "-q"], timeout=900)
    checks["arspectwin_verify"] = _run([python, "-m", "arspectwin.verify"], timeout=900)
    checks["verify_textbook"] = _run([python, "docs/textbook/verify_textbook.py"])
    checks["architecture_compliance"] = _run([python, "-m", "scripts.check_architecture_compliance"])
    for path, content in snapshots.items():
        path.write_bytes(content)
    checks["architecture_note"] = "generated docs/reports files restored byte-for-byte after local check"
    checks["audit_package_imports"] = _run([python, "-m", "scripts.audit_package_imports", "--check"])
    payload = {
        "date": datetime.now(UTC).isoformat(),
        "git_head": head,
        "git_status_short": status.splitlines(),
        "working_tree_dirty": bool(status),
        "script": "scripts/run_akd66_repo_checks.py",
        "all_returncode_zero": all(item["returncode"] == 0 for item in checks.values() if isinstance(item, dict) and "returncode" in item),
        "checks": checks,
    }
    write_json(OUTPUT, payload)
    print(json.dumps({"output": OUTPUT.relative_to(ROOT).as_posix(), "all_returncode_zero": payload["all_returncode_zero"], "git_head": head}, ensure_ascii=False, indent=2))
    return 0 if payload["all_returncode_zero"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
