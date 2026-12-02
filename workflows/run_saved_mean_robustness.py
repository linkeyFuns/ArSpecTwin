"""Preview, prepare, explicitly run once, or inspect saved-mean noisy robustness."""

import argparse
from pathlib import Path

from arspectwin.infer import m1_saved_mean_robustness as study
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
        result = dict(
            points=len(spec["points"]),
            observations=len(spec["observations"]),
            branches=len(spec["slots"]),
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
        state = study.inspect(args.directory)
        result = {k: v for k, v in state.items() if k not in {"output_hashes", "content_sha256"}}
    print(canonical(result).decode("utf-8"))
    if args.action == "run" and result["status"] == "failed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
