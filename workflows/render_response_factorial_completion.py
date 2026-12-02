"""Render a fresh seven-case report from saved scalars without loading spectral arrays."""

from __future__ import annotations

import argparse
from pathlib import Path

from arspectwin.infer import m1_response_factorial_report as report
from arspectwin.learn.m1_frozen_predictor import canonical


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = report.render(args.directory, args.output)
    manifest = report.inspect_report(root)
    print(
        canonical(
            dict(
                directory=str(root),
                files=len(manifest["output_hashes"]) + 1,
                scientific_calls=0,
                array_decodes=0,
            )
        ).decode("utf-8")
    )


if __name__ == "__main__":
    main()
