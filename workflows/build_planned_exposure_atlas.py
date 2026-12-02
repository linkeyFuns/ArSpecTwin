"""Read-only three-point union of disjoint saved planned-exposure recoveries."""

import argparse
import json

from arspectwin.infer.m1_planned_exposure_atlas import build_atlas, inspect_atlas


def main() -> None:
    parser = argparse.ArgumentParser(description="Saved-only atlas; no sampling or refitting.")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("output")
    build.add_argument("sources", nargs="+")
    commands.add_parser("status").add_argument("directory")
    args = parser.parse_args()
    directory = (
        build_atlas(args.sources, args.output) if args.command == "build" else args.directory
    )
    state = inspect_atlas(directory)
    print(json.dumps(state, ensure_ascii=False, indent=2))
    if state["status"] == "failed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
