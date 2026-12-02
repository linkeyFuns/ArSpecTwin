"""Preview, prepare, explicitly run once, or inspect a finite synthetic batch."""

import argparse
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import canonical
from arspectwin.simulate import m1_scenario_batch as batch


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    preview = actions.add_parser("preview")
    preview.add_argument("request", type=Path)
    prepare = actions.add_parser("prepare")
    prepare.add_argument("request", type=Path)
    prepare.add_argument("directory", type=Path)
    for action in ("run", "status", "summary"):
        actions.add_parser(action).add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.action == "preview":
        plan = batch.preview_batch(args.request)
        result = {
            k: plan[k]
            for k in (
                "batch_id",
                "budget",
                "total_ceilings",
                "source_points",
                "observation_slots",
                "branch_slots",
                "preparation_scientific_calls",
                "preparation_array_decodes",
            )
        }
        result["recipe_ids"] = [r["recipe_id"] for r in plan["recipes"]]
    else:
        if args.action == "prepare":
            batch.prepare_batch(args.request, args.directory)
        elif args.action == "run":
            batch.run_batch(args.directory)
        result = (
            batch.summarize_batch(args.directory)
            if args.action == "summary"
            else batch.inspect_batch(args.directory)
        )
        if args.action != "summary":
            result = {
                k: result[k]
                for k in (
                    "directory",
                    "batch_id",
                    "status",
                    "phase",
                    "error",
                    "children",
                    "counters",
                    "budget_violation",
                    "counter_accounting_complete",
                    "duration_s",
                )
            }
    print(canonical(result).decode("utf-8"))
    if result.get("status") in {"failed", "preparation_failed"} and args.action == "run":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
