"""Prepare/run/status for separate, source-bound width-law recovery."""

import argparse
import json

from arspectwin.infer.m1_width_law_recovery_run import (
    inspect_recovery,
    prepare_recovery,
    run_recovery,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Recover two intrinsic width laws with explicit SI domains and budgets."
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
        print(prepare_recovery(args.config, args.output))
    elif args.command == "run":
        print(run_recovery(args.directory))
    else:
        print(json.dumps(inspect_recovery(args.directory), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
