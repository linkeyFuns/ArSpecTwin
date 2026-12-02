"""Report or validate saved-basis native observation sensitivity without fitting."""

import argparse

from arspectwin.identifiability.m1_observation_sensitivity import (
    run_saved_sensitivity,
    validate_saved_sensitivity,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("report", "validate"))
    parser.add_argument("input")
    parser.add_argument("directory", nargs="?")
    args = parser.parse_args()
    if args.command == "validate":
        if args.directory:
            parser.error("validate takes only the saved report directory")
        validate_saved_sensitivity(args.input)
        print("Saved sensitivity hash/arithmetic replay passed; no forward evaluations.")
    else:
        if not args.directory:
            parser.error("report requires a new output directory")
        print(run_saved_sensitivity(args.input, args.directory))


if __name__ == "__main__":
    main()
