"""Serve the unified platform with explicit saved-simulation retrieval controls."""

import argparse
from pathlib import Path

from arspectwin.platform.m2_retrieval_runtime import M2RetrievalRuntime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compatibility", type=Path)
    parser.add_argument("session", type=Path)
    args = parser.parse_args()
    M2RetrievalRuntime(args.compatibility, args.session).serve()


if __name__ == "__main__":
    main()
