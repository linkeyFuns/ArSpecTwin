"""Inspect a saved batch's availability/anomalies without fitting or dropping slots."""

import argparse
import json
from pathlib import Path

from arspectwin.datasets.m1_analysis_usability import (
    AnalysisUsabilityBrowser,
    audit_usability,
    create_usability_server,
    export_usability,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("serve", "check", "export"))
    parser.add_argument("config")
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    app = AnalysisUsabilityBrowser(args.config)
    if args.command == "serve":
        if args.directory or args.receipt:
            parser.error("serve does not export files")
        server = create_usability_server(app)
        print(f"http://127.0.0.1:{app.usability_config.port}/index.zh.html", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    elif args.command == "export":
        if args.directory is None or args.receipt:
            parser.error("export requires --directory; --receipt is check-only")
        print(str(export_usability(app, args.directory)))
    else:
        if args.directory:
            parser.error("--directory is export-only")
        result = audit_usability(app)
        if args.receipt:
            target = args.receipt.resolve()
            if target.exists() or str(target) in app.bindings or target.is_relative_to(app.root):
                raise ValueError("receipt must be new and outside frozen sources")
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8") as output:
                json.dump(result, output, ensure_ascii=False, indent=2, allow_nan=False)
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
