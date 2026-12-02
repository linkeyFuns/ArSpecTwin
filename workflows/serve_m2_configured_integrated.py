"""Serve configured forwards with isolated new and legacy capability domains."""

import argparse
from pathlib import Path

from arspectwin.platform.m2_configured_integration import IntegratedConfiguredRuntime
from arspectwin.platform.m2_history_runtime import REGISTRY


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compatibility", type=Path)
    parser.add_argument("session", type=Path)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    args = parser.parse_args()
    IntegratedConfiguredRuntime(args.compatibility, args.session, args.registry).serve()


if __name__ == "__main__":
    main()
