"""Predeclared group-isolated analysis queue CLI."""

import argparse
import json

from arspectwin.identifiability.m1_analysis_queue import (
    inspect_analysis_queue,
    prepare_queue,
    run_analysis_queue,
    verify_analysis_queue,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "run", "status", "verify"):
        sub = commands.add_parser(name)
        if name in {"plan", "run"}:
            sub.add_argument("config")
        if name != "plan":
            sub.add_argument("directory")
    args = parser.parse_args()
    if args.command == "plan":
        result = prepare_queue(args.config)
    elif args.command == "run":
        root = run_analysis_queue(args.config, args.directory)
        result = inspect_analysis_queue(root)
    else:
        result = (
            verify_analysis_queue(args.directory)
            if args.command == "verify"
            else inspect_analysis_queue(args.directory)
        )
    print(
        json.dumps({k: result[k] for k in ("config", "reservation")}, ensure_ascii=False, indent=2)
        if args.command == "plan"
        else json.dumps(
            {k: result[k] for k in ("status", "counts", "coverage")}, ensure_ascii=False, indent=2
        )
    )
    if args.command == "run" and result["status"] != "completed":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
