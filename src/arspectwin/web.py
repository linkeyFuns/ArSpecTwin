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


def frontend_dist_ready(frontend_dir: Path | None = None) -> bool:
    """Return True iff the built frontend bundle has both index.html and assets/."""

    target = FRONTEND if frontend_dir is None else frontend_dir
    dist = target / "dist"
    return (dist / "index.html").is_file() and (dist / "assets").is_dir()


def verify_frontend_ready(frontend_dir: Path | None = None) -> None:
    """Verify the built frontend bundle without running npm install or build."""

    target = FRONTEND if frontend_dir is None else frontend_dir
    if not frontend_dist_ready(target):
        raise RuntimeError(
            "frontend/dist is missing or incomplete (requires both index.html and assets/). "
            "Run `npm ci && npm run build` inside frontend/ or pass `--setup` / `--build`."
        )


def ensure_frontend(
    *,
    force_build: bool = False,
    allow_install: bool = False,
    allow_build: bool = False,
) -> None:
    """Verify the built frontend bundle, or install/build only when explicitly opted in."""

    if not allow_install and not allow_build and not force_build:
        verify_frontend_ready(FRONTEND)
        return

    if not (FRONTEND / "package.json").is_file():
        raise RuntimeError(f"frontend package.json not found: {FRONTEND}")
    npm = _npm()
    if allow_install and not (FRONTEND / "node_modules").is_dir():
        # ``npm ci`` installs exactly the lockfile; the looser ``install`` is only a fallback
        # for a tree without a lockfile (then it may resolve newer minors).
        lock = FRONTEND / "package-lock.json"
        subprocess.run(
            [npm, "ci"] if lock.is_file() else [npm, "install"], cwd=FRONTEND, check=True
        )
    if force_build or (allow_build and not frontend_dist_ready(FRONTEND)):
        subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)
    verify_frontend_ready(FRONTEND)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--setup",
        action="store_true",
        help="install frontend dependencies when missing and build before serving",
    )
    parser.add_argument("--build", action="store_true", help="rebuild the frontend before serving")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)

    os.chdir(PROJECT_ROOT)
    sys.path.insert(0, str(PROJECT_ROOT))
    ensure_frontend(
        force_build=args.build,
        allow_install=args.setup,
        allow_build=args.setup or args.build,
    )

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
