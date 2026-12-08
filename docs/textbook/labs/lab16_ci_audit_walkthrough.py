"""Lab 16 (Ch 16): YAML 1.1 'on' trap, .github/workflows/ci.yml audit, and marker payload check."""

from __future__ import annotations

import tomllib
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]


def has_payload(path: Path) -> bool:
    if not path.is_dir():
        return False
    return any(child.is_file() and child.name != ".gitkeep" for child in path.rglob("*"))


def main() -> int:
    # 1. Reproduce YAML 1.1 boolean 'on' trap vs BaseLoader
    sample_unquoted = "on:\n  push:\n    branches: [main]\n"
    parsed_safe = yaml.safe_load(sample_unquoted)
    parsed_base = yaml.load(sample_unquoted, Loader=yaml.BaseLoader)

    # 2. Audit real .github/workflows/ci.yml
    ci_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    ci_doc = yaml.load(ci_path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    events = sorted(ci_doc["on"].keys())
    py_matrix = ci_doc["jobs"]["quality"]["strategy"]["matrix"]["python-version"]
    quality_runs = [s["run"] for s in ci_doc["jobs"]["quality"]["steps"] if "run" in s]
    frontend_runs = [s["run"] for s in ci_doc["jobs"]["frontend"]["steps"] if "run" in s]

    # 3. Audit pyproject.toml registered pytest markers
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    markers = pyproject["tool"]["pytest"]["ini_options"]["markers"]

    # 4. Inspect local artifact payload availability
    payloads = {
        "reports/": has_payload(REPO_ROOT / "reports"),
        "data/raw/": has_payload(REPO_ROOT / "data" / "raw"),
        "data/processed/": has_payload(REPO_ROOT / "data" / "processed"),
    }

    print("[Lab 16] CI/CD Pipeline & Local-Artifact Marker Isolation Audit")
    print(
        f"  YAML 1.1 safe_load keys on unquoted 'on:': {list(parsed_safe.keys())} (bool True trap!)"
    )
    print(f"  YAML BaseLoader keys on unquoted 'on:':    {list(parsed_base.keys())}")
    print(f"  CI trigger events:    {events}")
    print(f"  CI Python matrix:     {py_matrix}")
    print(f"  quality run steps:    {len(quality_runs)} | frontend run steps: {len(frontend_runs)}")
    print(f"  Registered markers:   {len(markers)}")
    print(f"  Local payload status: {payloads}")

    assert True in parsed_safe
    assert "on" in parsed_base
    assert set(events) == {"push", "pull_request", "workflow_dispatch"}
    assert py_matrix == ["3.12", "3.13"]
    assert len(markers) == 5
    print("Lab 16 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
