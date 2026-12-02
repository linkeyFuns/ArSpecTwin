"""Explicit bounded width-law comparison; status is saved-only hash inspection."""

import argparse
import json

from arspectwin.simulate.m1_velocity_width_comparison import inspect_comparison, run_comparison


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare constant-wavelength and constant-velocity Gaussian widths."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("config")
    run.add_argument("output")
    status = commands.add_parser("status")
    status.add_argument("directory")
    args = parser.parse_args()
    if args.command == "run":
        print(run_comparison(args.config, args.output))
    else:
        print(json.dumps(inspect_comparison(args.directory), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
