"""Render or inspect a saved-only temperature/velocity-width batch comparison."""

import argparse
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import canonical
from arspectwin.simulate.m1_scenario_batch_report import inspect_comparison, render_batch_comparison


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    render = actions.add_parser("render")
    render.add_argument("batch_directory", type=Path)
    render.add_argument("output_directory", type=Path)
    actions.add_parser("status").add_argument("output_directory", type=Path)
    args = parser.parse_args()
    root = (
        render_batch_comparison(args.batch_directory, args.output_directory)
        if args.action == "render"
        else args.output_directory
    )
    receipt = inspect_comparison(root)
    print(
        canonical(
            {
                k: receipt[k]
                for k in (
                    "directory",
                    "status",
                    "source_batch_status",
                    "source_points",
                    "array_decodes",
                    "scientific_evaluations",
                    "new_optimizer_attempts",
                )
            }
        ).decode("utf-8")
    )


if __name__ == "__main__":
    main()
