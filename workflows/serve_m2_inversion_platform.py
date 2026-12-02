"""Serve simulation, saved spectral comparison and saved M2 inversion diagnostics."""

import argparse
from pathlib import Path

from arspectwin.platform.m2_inversion_runtime import M2InversionRuntime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compatibility", type=Path)
    parser.add_argument("session", type=Path)
    args = parser.parse_args()
    M2InversionRuntime(args.compatibility, args.session).serve()


if __name__ == "__main__":
    main()
