"""Prepare/run/status for an explicit synthetic velocity recovery closure."""

import argparse
import json

from arspectwin.infer.m1_velocity_closure_run import inspect_closure, prepare_closure, run_closure


def main() -> None:
    parser = argparse.ArgumentParser(description="Known-velocity CPU/fast deterministic closure.")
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
        print(prepare_closure(args.config, args.output))
    elif args.command == "run":
        print(run_closure(args.directory))
    else:
        print(json.dumps(inspect_closure(args.directory), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
