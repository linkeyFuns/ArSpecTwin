"""Separate read-only result entrypoint, leaving frozen simulation launchers intact."""

import argparse
import json
from pathlib import Path

from arspectwin.datasets.m1_recovery_browser import (
    NativeRecoveryBrowser,
    audit_recovery_browser,
    serve_native_recovery_browser,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("serve", "check"))
    parser.add_argument("config")
    parser.add_argument("--receipt", type=Path, help="check only: new display/export audit JSON")
    args = parser.parse_args()
    if args.command == "serve":
        if args.receipt:
            parser.error("--receipt is available with check only")
        serve_native_recovery_browser(args.config)
    else:
        app = NativeRecoveryBrowser(args.config)
        if args.receipt:
            target = args.receipt.resolve()
            if (
                target.exists()
                or str(target) in app.bindings
                or any(target.is_relative_to(root) for root in app.roots.values())
            ):
                raise ValueError("receipt must be new and outside frozen result directories")
            result = audit_recovery_browser(app)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8") as output:
                json.dump(result, output, ensure_ascii=False, indent=2, allow_nan=False)
            print(f"Display/export audit: {target}")
        print(json.dumps(app.metadata(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
