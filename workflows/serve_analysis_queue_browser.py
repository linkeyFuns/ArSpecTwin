"""Serve a saved multi-group analysis queue without executing physics."""

import argparse
import json
from pathlib import Path

from arspectwin.datasets.m1_analysis_queue_browser import (
    AnalysisQueueBrowser,
    audit_analysis_queue_browser,
    create_analysis_queue_browser_server,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("serve", "check"))
    parser.add_argument("config")
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    app = AnalysisQueueBrowser(args.config)
    if args.command == "serve":
        if args.receipt:
            parser.error("--receipt is check-only")
        server = create_analysis_queue_browser_server(app)
        print(f"http://127.0.0.1:{app.queue_config.port}/index.zh.html", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    else:
        if args.receipt:
            target = args.receipt.resolve()
            if target.exists() or str(target) in app.bindings or target.is_relative_to(app.root):
                raise ValueError("receipt must be new and outside frozen queue")
            result = audit_analysis_queue_browser(app)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8") as output:
                json.dump(result, output, ensure_ascii=False, indent=2, allow_nan=False)
        print(json.dumps(app.metadata(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
