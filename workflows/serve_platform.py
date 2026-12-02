"""Start one local M1 platform session without submitting science jobs."""

from __future__ import annotations

import argparse
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import canonical
from arspectwin.platform.m1_portal import PlatformRegistry
from arspectwin.platform.m1_runtime import PlatformRuntime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "serve"))
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if args.command == "check":
        print(canonical(PlatformRegistry(args.config).metadata()).decode())
    else:
        if args.output is None:
            parser.error("serve requires a new independent session directory")
        PlatformRuntime(args.config, args.output).serve()


if __name__ == "__main__":
    main()
