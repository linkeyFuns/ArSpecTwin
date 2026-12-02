"""Prepare a bundle, explicitly run one saved-mean task, or read its status."""

import argparse
import json

from arspectwin.simulate.m1_exposure_job_bundle import prepare_exposure_job_bundle
from arspectwin.simulate.m1_planned_exposure_job import (
    inspect_planned_exposure_job,
    run_planned_exposure_job,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Plan-bound exposure tasks; prepare never runs science."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("config")
    prepare.add_argument("output")
    for command in ("run", "status"):
        commands.add_parser(command).add_argument("job_directory")
    args = parser.parse_args()
    if args.command == "prepare":
        print(prepare_exposure_job_bundle(args.config, args.output))
    else:
        state = (
            run_planned_exposure_job(args.job_directory)
            if args.command == "run"
            else inspect_planned_exposure_job(args.job_directory)
        )
        print(json.dumps(state, ensure_ascii=False, indent=2))
        if args.command == "run" and state["status"] != "completed":
            raise SystemExit(1)


if __name__ == "__main__":
    main()
