"""Serve the research hub with explicit configurable noninteger-node forwards."""

import argparse
from pathlib import Path

from arspectwin.platform.m2_configured_runtime import M2ConfiguredRuntime
from arspectwin.platform.m2_history_runtime import REGISTRY


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compatibility", type=Path)
    parser.add_argument("session", type=Path)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    args = parser.parse_args()
    M2ConfiguredRuntime(args.compatibility, args.session, args.registry).serve()


if __name__ == "__main__":
    main()
