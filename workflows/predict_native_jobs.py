"""Explicit CLI bridge from saved simulation jobs to latest frozen feature models."""

from __future__ import annotations

import argparse
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import canonical
from arspectwin.learn.m1_native_job_bridge import NativeJobBridge


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path, help="new output directory; never overwrite")
    parser.add_argument("--job", type=Path, action="append", required=True)
    parser.add_argument("--model", action="append", help="default: all six frozen models")
    args = parser.parse_args()
    state = NativeJobBridge(args.config).run(args.job, args.output, args.model)
    print(canonical(state).decode())
    if state["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
