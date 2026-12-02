"""Prepare, explicitly run once, or read a saved paired planned-exposure recovery."""

import argparse
import json

from arspectwin.infer.m1_planned_exposure_recovery import (
    inspect_recovery,
    prepare_recovery,
    run_recovery,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Saved exposure paired recovery; no new detector draws."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("config")
    prepare.add_argument("output")
    for name in ("run", "status"):
        commands.add_parser(name).add_argument("directory")
    args = parser.parse_args()
    if args.command == "prepare":
        print(prepare_recovery(args.config, args.output))
        return
    if args.command == "run":
        run_recovery(args.directory)
    state = inspect_recovery(args.directory)
    print(json.dumps(state, ensure_ascii=False, indent=2))
    if args.command == "run" and state["status"] == "failed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
