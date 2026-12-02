"""Serve saved direct forwards, brightness comparisons and signed residual plots."""

import argparse
from pathlib import Path

from arspectwin.platform.m2_history_runtime import REGISTRY
from arspectwin.platform.m2_pixel_residual_runtime import M2PixelResidualRuntime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compatibility", type=Path)
    parser.add_argument("session", type=Path)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    args = parser.parse_args()
    M2PixelResidualRuntime(args.compatibility, args.session, args.registry).serve()


if __name__ == "__main__":
    main()
