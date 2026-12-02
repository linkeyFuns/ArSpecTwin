"""Export or replay saved native local-line features through package APIs."""

import argparse
import json
from pathlib import Path

from arspectwin.datasets.m1_local_lines import (
    export_local_lines,
    inspect_local_lines,
    validate_local_lines,
)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export")
    export.add_argument("config", type=Path)
    export.add_argument("directory", type=Path)
    check = commands.add_parser("validate")
    check.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "export":
        root = export_local_lines(args.config, args.directory)
        print(json.dumps(inspect_local_lines(root), ensure_ascii=True))
    else:
        validate_local_lines(args.directory)
        print("saved-native local-feature replay passed; no forward, noise draws, fits or training")
