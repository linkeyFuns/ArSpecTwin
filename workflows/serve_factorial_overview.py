"""Local six-report overview, including complete saved factorial comparisons."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from arspectwin.platform.m1_factorial_overview import (
    DEFAULT_CONFIG,
    ResearchOverview,
    create_server,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=DEFAULT_CONFIG)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--language", choices=("zh", "en"), default="zh")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    workspace = Path(__file__).resolve().parents[1]
    if not args.check_only:
        print("Verifying six saved report inventories and all source hashes…", flush=True)
    app = ResearchOverview(workspace / args.config, workspace=workspace)
    if args.check_only:
        print(
            json.dumps(
                dict(
                    status="verified",
                    snapshot_id=app.snapshot_id,
                    artifacts=len(app.bodies),
                    scientific_calls=0,
                    array_decodes=0,
                )
            )
        )
        return
    server = create_server(app, port=args.port)
    print(f"http://127.0.0.1:{server.server_port}/index.{args.language}.html", flush=True)
    print(
        "Read-only saved statistics; point filters are display-only; no scientific runs.",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
