"""Prepare, run once, or inspect saved paired-noise closure."""

import argparse
import json

from arspectwin.infer.m1_velocity_noise_run import inspect_noise, prepare_noise, run_noise


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Paired noise recovery from saved CPU expectations."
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
        print(prepare_noise(args.config, args.output))
    elif args.command == "run":
        print(run_noise(args.directory))
    else:
        print(json.dumps(inspect_noise(args.directory), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
