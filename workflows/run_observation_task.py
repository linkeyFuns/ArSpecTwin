"""Native observation packet export, submit, run-once, status and read-only replay."""

import argparse
import json

from arspectwin.infer.m1_observation_inputs import export_frozen_observations
from arspectwin.infer.m1_observation_task import (
    inspect_observation_task,
    run_observation_task,
    submit_observation_task,
    validate_observation_task,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("export", "submit"):
        child = commands.add_parser(command)
        child.add_argument("config")
        child.add_argument("directory")
    for command in ("run", "status", "validate"):
        child = commands.add_parser(command)
        child.add_argument("directory")
    args = parser.parse_args()
    if args.command == "export":
        print(export_frozen_observations(args.config, args.directory))
    elif args.command == "submit":
        print(submit_observation_task(args.config, args.directory))
    elif args.command == "run":
        print(run_observation_task(args.directory))
    elif args.command == "status":
        print(json.dumps(inspect_observation_task(args.directory), ensure_ascii=False, indent=2))
    else:
        validate_observation_task(args.directory)
        print("Read-only task replay passed; no CPU propagation or optimization.")


if __name__ == "__main__":
    main()
