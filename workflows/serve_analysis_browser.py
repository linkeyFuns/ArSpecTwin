"""Independent saved-analysis panel; no frozen scientific entrypoint edits."""

import argparse
import json
from pathlib import Path

from arspectwin.datasets.m1_analysis_browser import (
    AnalysisBrowser,
    audit_analysis_browser,
    serve_analysis_browser,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("serve", "check"))
    parser.add_argument("config")
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    if args.command == "serve":
        if args.receipt:
            parser.error("--receipt is check-only")
        serve_analysis_browser(args.config)
    else:
        app = AnalysisBrowser(args.config)
        if args.receipt:
            target = args.receipt.resolve()
            if target.exists() or str(target) in app.bindings or target.is_relative_to(app.root):
                raise ValueError("receipt must be new and outside frozen result directory")
            result = audit_analysis_browser(app)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8") as output:
                json.dump(result, output, ensure_ascii=False, indent=2, allow_nan=False)
        print(json.dumps(app.metadata(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
