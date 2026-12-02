"""Prepare, execute once, or inspect saved exposure design."""

import argparse
import json

from arspectwin.infer.m1_velocity_exposure_run import (
    inspect_exposure,
    prepare_exposure,
    run_exposure,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Exposure design from saved CPU means, with saturation retention."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("config")
    prepare.add_argument("output")
    run = commands.add_parser("run")
    run.add_argument("directory")
    status = commands.add_parser("status")
    status.add_argument("directory")
    args = parser.parse_args()
    if args.command == "prepare":
        print(prepare_exposure(args.config, args.output))
    elif args.command == "run":
        print(run_exposure(args.directory))
    else:
        print(json.dumps(inspect_exposure(args.directory), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
