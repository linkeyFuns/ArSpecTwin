"""Code-preparation entry: default read-only check, explicit execution, saved status."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

import yaml

from arspectwin.simulate import m1_code_ready as ready


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", nargs="?", default="check", choices=("check", "execute", "status")
    )
    parser.add_argument("--config", default=str(ready.DEFAULT_CONFIG))
    parser.add_argument("--directory")
    parser.add_argument("--kind", choices=("scenario", "dual_width"), default="scenario")
    parser.add_argument("--language", choices=("zh", "en"), default="zh")
    args = parser.parse_args(argv)
    try:
        if args.action == "check":
            if args.directory is not None:
                raise ValueError("check does not accept an output directory")
            result = ready.inspect_code_ready(args.config, language=args.language)
        elif args.action == "execute":
            if args.directory is None or args.kind != "scenario":
                raise ValueError("execute requires --directory and --kind scenario")
            result = ready.execute_code_ready(args.config, args.directory, language=args.language)
        else:
            if args.directory is None:
                origin, cfg = ready.load_config(args.config)
                relative = (
                    cfg.saved_scenario_directory
                    if args.kind == "scenario"
                    else cfg.saved_width_directory
                )
                directory = origin.parent / relative
            else:
                directory = args.directory
            result = ready.saved_status(directory, kind=args.kind, language=args.language)
    except (OSError, ValueError, ImportError, yaml.YAMLError) as error:
        print(
            json.dumps(
                dict(status="blocked", error=dict(type=type(error).__name__, message=str(error))),
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
