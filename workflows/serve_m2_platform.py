"""Serve the existing archive platform with explicit M2 simulation jobs."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, RLock
from types import SimpleNamespace

from arspectwin.learn.m1_frozen_predictor import merge_sources, pin
from arspectwin.platform import m2_simulation_assets
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m1_sockets import bind_owned_service
from arspectwin.platform.m2_platform import M2PlatformRuntime, m2_handler
from arspectwin.platform.m2_simulation_jobs import M2SimulationJobs
from arspectwin.simulate.m1_planned_exposure_job import safe_output


def serve_m2_only(output: Path, port: int) -> None:
    workspace = Path(__file__).resolve().parents[1]
    root = output.resolve()
    safe_output(root, [workspace / "reports/m2_simulation_demo_20261024_v0.1.0"])
    app = M2SimulationJobs(root / "m2-simulation")
    runtime = SimpleNamespace(
        gate=RLock(),
        stop_event=Event(),
        servers={},
        m2_only=True,
        sources=merge_sources(
            [
                *app.sources,
                pin(Path(__file__)),
                pin(Path(m2_simulation_assets.__file__)),
                pin(workspace / "src/arspectwin/platform/m2_platform.py"),
                pin(workspace / "scripts/legacy/Start-ArSpecTwin-M2-Platform.ps1"),
            ]
        ),
        busy=lambda: app.busy,
    )

    class Base(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

        def do_GET(self) -> None:
            self.send_error(404)

        def do_POST(self) -> None:
            self.send_error(404)

    def factory(owned_app: M2SimulationJobs, *, port: int) -> ThreadingHTTPServer:
        return ThreadingHTTPServer(("127.0.0.1", port), m2_handler(Base, owned_app, runtime))

    server = None
    state = dict(status="starting", source_bindings=runtime.sources, automatic_execution=False)
    try:
        server = bind_owned_service(factory, app, port)
        runtime.servers["hub"] = server
        state.update(
            status="running", url=f"http://127.0.0.1:{server.server_port}/m2/index.zh.html"
        )
        atomic_json(root / "session.state.json", state)
        print(state["url"], flush=True)
        print(f"Session: {root}", flush=True)
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        runtime.stop_event.set()
        if server is not None:
            server.server_close()
        app.close()
        if state["status"] != "failed":
            state["status"] = "stopped"
        atomic_json(root / "session.state.json", state)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--with-archive",
        action="store_true",
        help="Include the legacy archive platform; its source checks must pass",
    )
    parser.add_argument("--port", type=int, default=8780)
    args = parser.parse_args()
    if args.with_archive:
        M2PlatformRuntime(args.config, args.output).serve()
    else:
        serve_m2_only(args.output, args.port)


if __name__ == "__main__":
    main()
