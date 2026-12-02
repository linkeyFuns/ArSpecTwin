"""Serve only saved paired-recovery results on an exclusively owned loopback port."""

import argparse

from arspectwin.platform.m1_recovery_results_browser import ResultsBrowser, create_server


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Read-only recovery results; no scientific execution."
    )
    parser.add_argument("config")
    parser.add_argument(
        "--port", type=int, default=0, help="0 requests a new OS-owned loopback port"
    )
    args = parser.parse_args()
    server = create_server(ResultsBrowser(args.config), port=args.port)
    try:
        print(f"http://127.0.0.1:{server.server_port}/index.zh.html", flush=True)
        print(
            "Read-only saved results. Ctrl+C stops this service; no scientific jobs run.",
            flush=True,
        )
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
