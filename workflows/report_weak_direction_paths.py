"""Report or replay non-optimized finite paths from frozen weak directions."""

import argparse

from arspectwin.identifiability.m1_weak_direction_paths import (
    run_saved_weak_paths,
    validate_saved_weak_paths,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("report", "validate"))
    parser.add_argument("input")
    parser.add_argument("directory", nargs="?")
    args = parser.parse_args()
    if args.command == "validate":
        if args.directory:
            parser.error("validate takes one saved report directory")
        validate_saved_weak_paths(args.input)
        print("Saved finite-path arithmetic/hash replay passed; no forward evaluations.")
    else:
        if not args.directory:
            parser.error("report requires a new output directory")
        print(run_saved_weak_paths(args.input, args.directory))


if __name__ == "__main__":
    main()
