"""Export saved SI estimates, native residuals and finite-path states without refitting."""

import argparse

from arspectwin.datasets.m1_saved_analysis_export import (
    export_saved_analysis,
    verify_saved_export,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("export", "verify"))
    parser.add_argument("input")
    parser.add_argument("directory", nargs="?")
    args = parser.parse_args()
    if args.command == "export":
        if args.directory is None:
            parser.error("export requires a config and a new output directory")
        print(export_saved_analysis(args.input, args.directory))
    else:
        if args.directory is not None:
            parser.error("verify takes one saved output directory")
        result = verify_saved_export(args.input)
        print(result["status"], result["summary"])


if __name__ == "__main__":
    main()
