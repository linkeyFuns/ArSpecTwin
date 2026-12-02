"""Start the one-origin read-only demo, or inspect it without starting a service."""

import argparse

from arspectwin.learn.m1_frozen_predictor import canonical
from arspectwin.platform.m1_demo_hub import DemoHub, create_server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--language", choices=("zh", "en"), default="zh")
    parser.add_argument(
        "--check-only", action="store_true", help="No listener, browser or output files"
    )
    args = parser.parse_args()
    with DemoHub(args.config) as app:
        if args.check_only:
            print(canonical(app.metadata()).decode("utf-8"))
            return
        server = create_server(app, port=args.port)
        try:
            print(f"http://127.0.0.1:{server.server_port}/index.{args.language}.html", flush=True)
            print(
                "One local address, saved results only. Ctrl+C stops this owned service.",
                flush=True,
            )
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()


if __name__ == "__main__":
    main()
