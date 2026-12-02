"""Serve prepared exposure jobs; startup and browsing never execute them."""

import argparse
from pathlib import Path

from arspectwin.platform.m1_exposure_browser import ExposureBrowser, create_server


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Loopback exposure task page; explicit execution only."
    )
    parser.add_argument("config")
    parser.add_argument("session_directory", type=Path)
    parser.add_argument(
        "--port", type=int, default=0, help="0 selects a new OS-owned loopback port"
    )
    args = parser.parse_args()
    app = ExposureBrowser(args.config)
    server = None
    try:
        app.reserve(args.session_directory)
        server = create_server(app, port=args.port)
        print(f"http://127.0.0.1:{server.server_port}/index.zh.html", flush=True)
        print(
            "Browsing does not execute tasks. "
            "Ctrl+C stops this service after active work finishes.",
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
