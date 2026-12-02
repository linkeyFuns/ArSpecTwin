"""Run or replay the common-band grouped baseline; algorithms live in the package."""

import argparse
import json
from pathlib import Path

from arspectwin.learn.m1_common_ridge_run import (
    inspect_common_ridge,
    run_common_ridge,
    validate_common_ridge,
)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    train = commands.add_parser("train")
    train.add_argument("config", type=Path)
    train.add_argument("directory", type=Path)
    check = commands.add_parser("validate")
    check.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "train":
        root = run_common_ridge(args.config, args.directory)
        print(json.dumps(inspect_common_ridge(root), ensure_ascii=True))
    else:
        validate_common_ridge(args.directory)
        print("saved-input/model/prediction replay passed; no spectra, draws or refits")
