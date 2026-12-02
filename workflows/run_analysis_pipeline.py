"""Independent run-once observation-to-analysis entrypoint."""

import argparse
import json

from arspectwin.identifiability.m1_analysis_pipeline import (
    inspect_analysis_bundle,
    prepare_pipeline,
    run_analysis_pipeline,
    verify_analysis_bundle,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("config")
    run.add_argument("directory")
    plan = commands.add_parser("plan")
    plan.add_argument("config")
    for name in ("status", "verify"):
        command = commands.add_parser(name)
        command.add_argument("directory")
    args = parser.parse_args()
    if args.command == "run":
        root = run_analysis_pipeline(args.config, args.directory)
        state = inspect_analysis_bundle(root)
        print(
            json.dumps(
                dict(
                    directory=str(root),
                    status=state["status"],
                    counts=state["counts"],
                    browser_config=state["browser_config"],
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
        if state["status"] != "completed":
            raise SystemExit(2)
    else:
        result = (
            prepare_pipeline(args.config)
            if args.command == "plan"
            else (
                verify_analysis_bundle(args.directory)
                if args.command == "verify"
                else inspect_analysis_bundle(args.directory)
            )
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
