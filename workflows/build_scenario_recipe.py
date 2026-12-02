"""Create or inspect a constrained synthetic scenario recipe without running it."""

import argparse
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import canonical
from arspectwin.simulate.m1_scenario_recipe_builder import build_recipe, inspect_recipe


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    build = sub.add_parser("build")
    build.add_argument("request", type=Path)
    build.add_argument("directory", type=Path)
    inspect = sub.add_parser("status")
    inspect.add_argument("directory", type=Path)
    args = parser.parse_args()
    root = build_recipe(args.request, args.directory) if args.action == "build" else args.directory
    result = inspect_recipe(root)
    print(
        canonical(
            {
                k: result[k]
                for k in (
                    "directory",
                    "recipe_id",
                    "status",
                    "source_points",
                    "observation_slots",
                    "branch_slots",
                    "budget",
                    "scientific_calls",
                    "array_decodes",
                )
            }
        ).decode("utf-8")
    )


if __name__ == "__main__":
    main()
