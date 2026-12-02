"""Serve explicit same-native-job physical recovery on the versioned local platform."""

import argparse
from pathlib import Path

from arspectwin.platform.m1_recovery_runtime import RecoveryPlatformRuntime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    RecoveryPlatformRuntime(args.config, args.output).serve()


if __name__ == "__main__":
    main()
