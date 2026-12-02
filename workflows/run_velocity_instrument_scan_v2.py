"""Prepare, execute once, or inspect the additive line-only width study."""

import argparse
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import canonical
from arspectwin.simulate import m1_velocity_instrument_scan_v2 as study


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("preview").add_argument("config", type=Path)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("config", type=Path)
    prepare.add_argument("directory", type=Path)
    for action in ("run", "status"):
        sub.add_parser(action).add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.action == "preview":
        spec = study.preview(args.config)
        value = dict(points=len(spec["points"]), budget=spec["budget"],
                     preparation_scientific_calls=0, preparation_array_decodes=0,
                     source_bindings=len(spec["source_bindings"]))
    else:
        if args.action == "prepare":
            study.prepare(args.config, args.directory)
        elif args.action == "run":
            study.run(args.directory)
        value = {k: v for k, v in study.inspect(args.directory).items()
                 if k not in {"output_hashes", "content_sha256"}}
    print(canonical(value).decode("utf-8"))
    if args.action == "run" and value["status"] == "failed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
