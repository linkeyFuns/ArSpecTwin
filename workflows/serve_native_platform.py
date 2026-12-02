"""Start the versioned M1 platform with explicit native saved-job prediction UI."""

from __future__ import annotations

import argparse
from pathlib import Path

from arspectwin.platform.m1_native_runtime import NativePlatformRuntime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path, help="new independent session directory")
    args = parser.parse_args()
    NativePlatformRuntime(args.config, args.output).serve()


if __name__ == "__main__":
    main()
