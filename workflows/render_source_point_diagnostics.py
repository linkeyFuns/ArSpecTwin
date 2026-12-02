"""Render saved local source diagnostics without science or array decoding."""

import argparse
from pathlib import Path

from arspectwin.identifiability.m1_source_point_diagnostics_report import render


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(render(args.directory, args.output))


if __name__ == "__main__":
    main()
