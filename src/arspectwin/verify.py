"""Cross-platform quality gate for the ArSpecTwin full-stack workspace."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND = PROJECT_ROOT / "frontend"


def _run(command: list[str], *, cwd: Path | None = None) -> None:
    print(">", " ".join(command), flush=True)
    result = subprocess.run(command, cwd=cwd or PROJECT_ROOT, check=False)
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def main() -> int:
    python = sys.executable
    test_root = PROJECT_ROOT / "tests"
    backend_tests = [str(path) for path in sorted(test_root.glob("test_backend_*.py"))]
    os.environ["MYPYPATH"] = str(PROJECT_ROOT / "src")

    _run([python, "-m", "ruff", "check", "."])
    _run([python, "-m", "mypy", "src", "backend"])
    if backend_tests:
        _run([python, "-m", "pytest", *backend_tests, "-q"])
    npm = "npm.cmd" if os.name == "nt" else "npm"
    _run([npm, "run", "lint"], cwd=FRONTEND)
    _run([npm, "run", "build"], cwd=FRONTEND)
    print("Full-stack verification passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
