"""Serve the explicit compatibility inventory with bounded parallel source checks."""

import argparse
from pathlib import Path

from arspectwin.platform.m2_parallel_runtime import ParallelM2PlatformRuntime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compatibility", type=Path)
    parser.add_argument("session", type=Path)
    args = parser.parse_args()
    ParallelM2PlatformRuntime(args.compatibility, args.session).serve()


if __name__ == "__main__":
    main()
