"""Build a fresh, verified history registry; does not update a running service."""

import argparse
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import canonical
from arspectwin.platform.m2_history_registration import build_registry


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--entry", nargs=3, action="append", required=True, metavar=("ID", "DIRECTORY", "LABEL")
    )
    args = parser.parse_args()
    try:
        value = build_registry(
            args.output, [(key, Path(path), label) for key, path, label in args.entry]
        )
    except (ValueError, OSError) as error:
        parser.exit(1, str(error) + "\n")
    print(canonical(value).decode(), flush=True)


if __name__ == "__main__":
    main()
