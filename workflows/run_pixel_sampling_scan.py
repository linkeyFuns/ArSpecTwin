"""Prepare, run once or inspect fixed-optics native pixel sampling controls."""

import argparse
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import canonical
from arspectwin.simulate import m1_pixel_sampling_scan as study


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("preview").add_argument("config", type=Path)
    prep = sub.add_parser("prepare")
    prep.add_argument("config", type=Path)
    prep.add_argument("directory", type=Path)
    for name in ("run", "status"):
        sub.add_parser(name).add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.action == "preview":
        spec = study.preview(args.config)
        value = dict(cases=len(spec["cases"]), budget=spec["budget"],
                     sources=len(spec["source_bindings"]), preparation_scientific_calls=0)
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
