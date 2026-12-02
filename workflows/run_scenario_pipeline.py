"""Explicit prepare/run/status or one-command independent new-scenario pipeline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from arspectwin.simulate.m1_scenario_pipeline import (
    COUNTERS,
    inspect_pipeline,
    prepare_pipeline,
    run_pipeline,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("prepare", "execute"):
        command = commands.add_parser(name)
        command.add_argument("config", type=Path)
        command.add_argument("output", type=Path)
    for name in ("run", "status"):
        command = commands.add_parser(name)
        command.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.action in {"prepare", "execute"}:
        root = prepare_pipeline(args.config, args.output)
    else:
        root = args.directory.resolve()
    if args.action in {"run", "execute"}:
        print(f"Explicit pipeline running in {root}; no resume/retry.", flush=True)
        run_pipeline(root)
    state = inspect_pipeline(root)
    print(
        json.dumps(
            dict(
                directory=str(root),
                status=state["status"],
                phase=state["phase"],
                budget=state["budget"],
                counters={k: state[k] for k in COUNTERS},
                status_counts=state.get("status_counts"),
                duration_s=state["duration_s"],
                error=state["error"],
                review=str(root / "review/index.zh.html")
                if (root / "review/index.zh.html").exists()
                else None,
            ),
            ensure_ascii=False,
            indent=2,
        ),
        flush=True,
    )
    return 1 if state["status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
