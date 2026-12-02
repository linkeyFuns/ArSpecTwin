"""Serve unified history plus saved D/E/F mechanism diagnostics in a new session."""

import argparse
from pathlib import Path

from arspectwin.platform.m2_history_runtime import REGISTRY
from arspectwin.platform.m2_mechanism_runtime import M2MechanismRuntime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compatibility", type=Path)
    parser.add_argument("session", type=Path)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    args = parser.parse_args()
    M2MechanismRuntime(args.compatibility, args.session, args.registry).serve()


if __name__ == "__main__":
    main()
