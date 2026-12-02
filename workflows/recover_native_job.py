"""Prepare/run/inspect a saved native-job physical recovery; no automatic retraining."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from arspectwin.infer.m1_native_recovery_bridge import (
    NativeRecoveryBridge,
    inspect_recovery_bridge,
    run_recovery_bridge,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser(
        "prepare", help="zero-physics admission and immutable packet/task"
    )
    prepare.add_argument("config", type=Path)
    prepare.add_argument("job", type=Path)
    prepare.add_argument("output", type=Path)
    for name in ("run", "status"):
        commands.add_parser(name).add_argument("output", type=Path)
    compare = commands.add_parser(
        "compare", help="export saved learning/physical SI rows without rerunning"
    )
    compare.add_argument("output", type=Path)
    compare.add_argument("learning_directory", type=Path)
    compare.add_argument("comparison_directory", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        result = NativeRecoveryBridge(args.config).prepare(args.job, args.output)
    elif args.command == "run":
        result = run_recovery_bridge(args.output)
    elif args.command == "status":
        result = inspect_recovery_bridge(args.output)
    else:
        from arspectwin.infer.m1_native_job_pairing import export_native_pairing

        result = export_native_pairing(
            args.output, args.learning_directory, args.comparison_directory
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
