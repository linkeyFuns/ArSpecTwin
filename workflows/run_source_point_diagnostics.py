"""Preview, prepare, run once or inspect local source-point diagnostics."""

import argparse
from pathlib import Path

from arspectwin.identifiability import m1_source_point_diagnostics as study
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
        value = dict(
            points=len(spec["points"]),
            budget=spec["budget"],
            source_bindings=len(spec["source_bindings"]),
            preparation_scientific_calls=0,
            preparation_array_decodes=0,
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
