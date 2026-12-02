"""Independent observation task platform; frozen legacy launchers remain unchanged."""

import argparse
import json

from arspectwin.infer.m1_observation_workbench import (
    ObservationWorkbench,
    serve_observation_workbench,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("serve", "check"))
    parser.add_argument("config")
    args = parser.parse_args()
    if args.command == "serve":
        serve_observation_workbench(args.config)
    else:
        app = ObservationWorkbench(args.config)
        print(json.dumps(app.metadata(), ensure_ascii=False, indent=2))
        print(json.dumps(app.jobs(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
