"""Render saved paired response-constraint results without new scientific evaluations."""

import argparse
from pathlib import Path

from arspectwin.infer.m1_response_constraint_report import render


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(render(args.directory, args.output))


if __name__ == "__main__":
    main()
