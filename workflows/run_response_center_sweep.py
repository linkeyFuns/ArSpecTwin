"""Preview, prepare, run once or inspect a finite response-center offset campaign."""

import argparse
from pathlib import Path

from arspectwin.infer import m1_response_center_sweep as study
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
            observations_reused=spec["observations_reused"],
            new_fit_slots=spec["new_fit_slots"],
            arms=[
                {k: a[k] for k in ("arm_id", "center_offset", "constraint", "budget")}
                for a in spec["arms"]
            ],
            budget=spec["budget"],
            source_bindings=len(spec["source_bindings"]),
            preparation_scientific_calls=0,
            reference_recovery_calls=0,
        )
    else:
        if args.action == "prepare":
            study.prepare(args.config, args.directory)
        elif args.action == "run":
            study.run(args.directory)
        value = {
            k: v
            for k, v in study.status(args.directory).items()
            if k not in ("output_hashes", "content_sha256")
        }
    print(canonical(value).decode("utf-8"))
    if args.action == "run" and value["status"] == "failed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
