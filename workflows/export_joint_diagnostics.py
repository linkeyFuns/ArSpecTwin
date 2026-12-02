"""Export exact saved-observation learning/physics diagnostics, or check saved arithmetic."""

import argparse

from arspectwin.datasets.m1_joint_diagnostics import (
    export_joint_diagnostics,
    verify_joint_diagnostics,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("export", "verify"))
    parser.add_argument("input")
    parser.add_argument("directory", nargs="?")
    args = parser.parse_args()
    if args.command == "export":
        if args.directory is None:
            parser.error("export requires config and a new output directory")
        print(export_joint_diagnostics(args.input, args.directory))
    else:
        result = verify_joint_diagnostics(args.input)
        print(result["status"], result["summary"])


if __name__ == "__main__":
    main()
