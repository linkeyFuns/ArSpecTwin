"""Prepare/run/inspect one budgeted saved-observation width profile."""

import argparse
import json
from pathlib import Path

from arspectwin.identifiability.m1_width_profile_run import inspect_study, prepare_study, run_study


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("config", type=Path)
    prepare.add_argument("output", type=Path)
    for command in ("run", "status"):
        item = commands.add_parser(command)
        item.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare_study(args.config, args.output)
    elif args.command == "run":
        run_study(args.output)
    print(json.dumps(inspect_study(args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
