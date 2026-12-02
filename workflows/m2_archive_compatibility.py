"""Prepare or explicitly serve the approved historical-CLI compatibility inventory."""

import argparse
import json
from pathlib import Path

from arspectwin.platform.m2_archive_compatibility import build, inspect
from arspectwin.platform.m2_compatible_runtime import CompatibleM2PlatformRuntime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("prepare", "check", "serve"):
        command = commands.add_parser(action)
        command.add_argument("compatibility", type=Path)
        if action == "serve":
            command.add_argument("session", type=Path)
    args = parser.parse_args()
    if args.action == "serve":
        CompatibleM2PlatformRuntime(args.compatibility, args.session).serve()
    else:
        result = (build if args.action == "prepare" else inspect)(args.compatibility)
        print(json.dumps({k: v for k, v in result.items() if k != "sources"}, indent=2))


if __name__ == "__main__":
    main()
