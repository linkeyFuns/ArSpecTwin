"""Run the paired input ablation or replay its frozen models without fitting."""

import argparse
import json
from pathlib import Path

from arspectwin.learn.m1_feature_comparison import (
    inspect_feature_comparison,
    run_feature_comparison,
    validate_feature_comparison,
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
        root = run_feature_comparison(args.config, args.directory)
        print(json.dumps(inspect_feature_comparison(root), ensure_ascii=True))
    else:
        validate_feature_comparison(args.directory)
        print("paired-input, frozen-model and split-prediction replay passed; no refits")
