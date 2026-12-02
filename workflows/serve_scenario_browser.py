"""Start a fresh local scenario session; startup never executes a scientific task."""

import argparse
from pathlib import Path

from arspectwin.platform.m1_scenario_browser import ScenarioBrowser, create_server


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Explicit scenario preparation/run and saved reports."
    )
    parser.add_argument("config")
    parser.add_argument("--session-directory", type=Path)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--language", choices=("zh", "en"), default="zh")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be 0..65535")
    if not args.check_only and args.session_directory is None:
        parser.error("a new --session-directory is required; no automatic resume")
    app = ScenarioBrowser(args.config)
    server = None
    try:
        if args.check_only:
            print(
                f"Sources verified: {len(app.sources)}; scientific tasks requested: 0", flush=True
            )
            return
        app.reserve(args.session_directory)
        server = create_server(app, port=args.port)
        print(f"http://127.0.0.1:{server.server_port}/index.{args.language}.html", flush=True)
        print(
            "Browsing/preparation do not execute. Run requires explicit confirmation. "
            "Ctrl+C waits for admitted work to finish; no automatic retry/resume.",
            flush=True,
        )
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if server is not None:
            server.server_close()
        app.close()


if __name__ == "__main__":
    main()
