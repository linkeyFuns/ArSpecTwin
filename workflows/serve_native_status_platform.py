"""Serve the v0.1.1 native platform completion-notice overlay."""

import argparse
from pathlib import Path

from arspectwin.platform.m1_native_status_runtime import NativeStatusPlatformRuntime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    NativeStatusPlatformRuntime(args.config, args.output).serve()


if __name__ == "__main__":
    main()
