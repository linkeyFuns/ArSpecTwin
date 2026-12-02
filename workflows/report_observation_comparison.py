"""Read-only paired native instrument report. Never starts an observation task."""

import argparse

from arspectwin.infer.m1_observation_comparison import write_comparison


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config")
    parser.add_argument("directory")
    parser.add_argument("task_identifiers", nargs="+")
    args = parser.parse_args()
    print(write_comparison(args.config, args.task_identifiers, args.directory))


if __name__ == "__main__":
    main()
