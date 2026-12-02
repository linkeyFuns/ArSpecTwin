"""Serve saved direct temperature forwards within a new unified platform session."""

import argparse
from pathlib import Path

from arspectwin.platform.m2_history_runtime import REGISTRY
from arspectwin.platform.m2_node_runtime import M2NodeRuntime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compatibility", type=Path)
    parser.add_argument("session", type=Path)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    args = parser.parse_args()
    M2NodeRuntime(args.compatibility, args.session, args.registry).serve()


if __name__ == "__main__":
    main()
