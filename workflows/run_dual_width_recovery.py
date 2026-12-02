"""Metadata preview, prepare, run once, and inspect saved dual-width recovery."""

import argparse
from pathlib import Path

from arspectwin.infer import m1_dual_width_run as study
from arspectwin.learn.m1_frozen_predictor import canonical


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("preview").add_argument("config", type=Path)
    prepare = actions.add_parser("prepare")
    prepare.add_argument("config", type=Path)
    prepare.add_argument("directory", type=Path)
    for action in ("run", "status"):
        actions.add_parser(action).add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.action == "preview":
        spec = study.preview(args.config)
        value = dict(
            observations=len(spec["observations"]),
            fits=len(spec["slots"]),
            budget=spec["budget"],
            preparation_array_loads=0,
        )
    else:
        if args.action == "prepare":
            study.prepare(args.config, args.directory)
        elif args.action == "run":
            study.run(args.directory)
        value = {
            k: v
            for k, v in study.inspect(args.directory).items()
            if k not in {"output_hashes", "content_sha256"}
        }
    print(canonical(value).decode("utf-8"))
    if args.action == "run" and value["status"] == "failed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
