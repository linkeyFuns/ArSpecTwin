"""Serve the unified platform with a read-only saved five-temperature comparison."""

import argparse
from pathlib import Path

from arspectwin.platform.m2_comparison_runtime import M2ComparisonRuntime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compatibility", type=Path)
    parser.add_argument("session", type=Path)
    args = parser.parse_args()
    M2ComparisonRuntime(args.compatibility, args.session).serve()


if __name__ == "__main__":
    main()
