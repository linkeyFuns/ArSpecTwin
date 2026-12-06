"""One-command launcher for the ArSpecTwin single-origin full-stack application."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path
from threading import Timer

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND = PROJECT_ROOT / "frontend"


def _npm() -> str:
    executable = shutil.which("npm")
    if executable is None:
        raise RuntimeError("npm was not found; install Node.js before starting the web workbench")
    return executable


def ensure_frontend(*, force_build: bool = False) -> None:
    """Install frontend dependencies when missing and build the production bundle."""

    if not (FRONTEND / "package.json").is_file():
        raise RuntimeError(f"frontend package.json not found: {FRONTEND}")
    npm = _npm()
    if not (FRONTEND / "node_modules").is_dir():
        # ``npm ci`` installs exactly the lockfile; the looser ``install`` is only a fallback
        # for a tree without a lockfile (then it may resolve newer minors).
        lock = FRONTEND / "package-lock.json"
        subprocess.run(
            [npm, "ci"] if lock.is_file() else [npm, "install"], cwd=FRONTEND, check=True
        )
    if force_build or not (FRONTEND / "dist" / "index.html").is_file():
        subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--build", action="store_true", help="rebuild the frontend before serving")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)

    os.chdir(PROJECT_ROOT)
    sys.path.insert(0, str(PROJECT_ROOT))
    ensure_frontend(force_build=args.build)

    import uvicorn

    url = f"http://{args.host}:{args.port}"
    if not args.no_browser:
        timer = Timer(1.0, webbrowser.open, args=[url])
        timer.daemon = True
        timer.start()
    uvicorn.run("backend.main:app", host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
