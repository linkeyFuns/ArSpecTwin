"""Prepare/run only the missing source-aligned weak response case, or read status."""

from __future__ import annotations

import argparse
from pathlib import Path

from arspectwin.infer import m1_response_factorial_completion as study
from arspectwin.learn.m1_frozen_predictor import canonical


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("preview").add_argument("config", type=Path)
    prepare = actions.add_parser("prepare")
    prepare.add_argument("config", type=Path)
    prepare.add_argument("directory", type=Path)
    for name in ("run", "status"):
        actions.add_parser(name).add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.action == "preview":
        spec = study.preview(args.config)
        result = {
            k: spec[k]
            for k in (
                "new_fit_slots",
                "prior_fits_reused",
                "budget",
                "constraint",
                "preparation_array_decodes",
                "preparation_scientific_calls",
            )
        }
    else:
        if args.action == "prepare":
            study.prepare(args.config, args.directory)
        elif args.action == "run":
            study.run(args.directory)
        result = {
            k: v
            for k, v in study.status(args.directory).items()
            if k not in ("output_hashes", "content_sha256")
        }
    print(canonical(result).decode("utf-8"))
    if args.action == "run" and result["status"] == "failed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
