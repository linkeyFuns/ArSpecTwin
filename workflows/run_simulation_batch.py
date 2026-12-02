"""Predeclare/run a new CPU batch and prepare observation tasks, without fitting."""

import argparse
import json

from arspectwin.simulate.m1_predeclared_batch import (
    inspect_batch,
    plan_batch,
    prepare_batch,
    run_batch,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "prepare", "run", "status"))
    parser.add_argument("directory")
    parser.add_argument("--config", default="configs/simulate/ar_i_m1_followup_batch_v0.1.0.yaml")
    args = parser.parse_args()
    if args.action == "plan":
        plan = plan_batch(args.config, args.directory)
        result = {k: plan[k] for k in ("batch_id", "budget", "cross_batch", "selection_policy")}
        result["selected_cases"] = sorted({s["case_id"] for s in plan["selections"]})
    elif args.action == "prepare":
        result = inspect_batch(prepare_batch(args.config, args.directory))
    elif args.action == "run":
        result = run_batch(args.directory, progress=lambda s: print(s, flush=True))
    else:
        result = inspect_batch(args.directory)
    print(json.dumps(result, ensure_ascii=True, indent=2), flush=True)


if __name__ == "__main__":
    main()
