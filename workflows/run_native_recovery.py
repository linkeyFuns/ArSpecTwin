"""Run or replay the bounded native-count recovery adapter."""

import argparse
import json
from pathlib import Path

from arspectwin.infer.m1_native_recovery_run import (
    inspect_native_recovery,
    run_native_recovery,
    validate_native_recovery,
)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    train = commands.add_parser("run")
    train.add_argument("config", type=Path)
    train.add_argument("directory", type=Path)
    check = commands.add_parser("validate")
    check.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "run":
        root = run_native_recovery(
            args.config, args.directory, progress=lambda text: print(text, flush=True)
        )
        s = inspect_native_recovery(root)
        print(
            json.dumps(
                {k: s[k] for k in ("status", "duration_s", "manifest_sha256", "error")},
                ensure_ascii=True,
            )
        )
    else:
        validate_native_recovery(args.directory)
        print(
            "native snapshots, CPU admission, saved attempt objectives "
            "and metrics replay passed; no CPU/refit"
        )
