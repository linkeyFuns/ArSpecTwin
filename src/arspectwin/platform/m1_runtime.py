"""One session owns three loopback servers; startup never submits scientific work."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, RLock, Thread
from typing import Any

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.learn.m1_prediction_browser import PredictionBrowser, create_server
from arspectwin.platform.m1_http import discard_request_body
from arspectwin.platform.m1_portal import PlatformRegistry, create_hub_server
from arspectwin.platform.m1_sockets import bind_owned_service
from arspectwin.simulate.m1_workbench import M1Workbench, create_workbench_server


def now() -> str:
    return datetime.now(UTC).isoformat()


class PlatformRuntime:
    """No process search/kill, occupied-port reuse, automatic jobs or implicit resume."""

    def __init__(self, config: str | Path, output: str | Path):
        self.registry = PlatformRegistry(config)
        self.output = Path(output).resolve()
        protected = (
            self.registry.config.training_directory,
            self.registry.config.diagnostics_directory,
        )
        if any(self.output.is_relative_to(p) or p.is_relative_to(self.output) for p in protected):
            raise ValueError(
                "platform session must be independent of frozen scientific directories"
            )
        self.output.mkdir(parents=True, exist_ok=False)
        self.stop_event = Event()
        self.gate = RLock()
        self.servers: dict[str, Any] = {}
        self.threads: dict[str, Thread] = {}
        self.simulation: M1Workbench | None = None
        self.prediction: PredictionBrowser | None = None
        self.sources = list(self.registry.sources)
        self.status = "preparing"
        self.error: dict[str, str] | None = None
        self.started_at = now()
        self.closed = False
        self.write_state()

    def metadata(self) -> dict[str, Any]:
        return dict(
            status=self.status,
            output_directory=str(self.output),
            started_at=self.started_at,
            owned_services=list(self.servers),
            urls={
                name: f"http://127.0.0.1:{server.server_port}"
                for name, server in self.servers.items()
            },
            simulation_workbench_identity=None
            if self.simulation is None
            else self.simulation.workbench_identity,
            automatic_scientific_execution_count=0,
            error=self.error,
        )

    def write_state(self) -> None:
        state = dict(schema_version="1.0.0", **self.metadata(), updated_at=now())
        if self.prediction is not None and self.prediction.output is not None:
            state["prediction_request_receipt_count"] = len(
                list((self.prediction.output / "requests").glob("*.json"))
            )
        (self.output / "platform.state.json").write_bytes(canonical(state))

    def checked_metadata(self) -> dict[str, Any]:
        check_sources(self.sources)
        return self.metadata()

    def busy(self) -> bool:
        if self.simulation is None:
            return False
        # Children share an executor, but keep their own active/future inventories.
        return any(
            context.busy
            or any(
                not future.done()
                for key in (
                    "_futures",
                    "_prediction_futures",
                    "_component_futures",
                    "_width_futures",
                )
                for future in getattr(context, key, {}).values()
            )
            for context in self.simulation._contexts.values()
        )

    def request_stop(self) -> None:
        if not self.gate.acquire(blocking=False):
            raise ValueError("an owned POST request is active; retry when idle")
        try:
            if self.busy():
                raise ValueError(
                    "simulation work is active; finish it before stopping this session"
                )
            self.status = "stop_requested"
            self.stop_event.set()
            self.write_state()
        finally:
            self.gate.release()

    def gated_handler(self, handler: Any) -> Any:
        runtime = self

        class GatedHandler(handler):  # type: ignore[misc]
            def do_POST(self) -> None:
                with runtime.gate:
                    if runtime.stop_event.is_set():
                        discard_request_body(self)
                        body = canonical(dict(status="session_stopping"))
                        self.send_response(409)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                        return
                    super().do_POST()

        return GatedHandler

    def start(self) -> None:
        if self.status != "preparing":
            raise ValueError("platform session cannot start twice or resume")
        cfg = self.registry.config
        try:
            self.simulation = M1Workbench(cfg.simulation_config)
            self.prediction = PredictionBrowser(cfg.prediction_config)
            if (
                self.prediction.predictors.root != cfg.training_directory
                or len(self.prediction.predictors.rows) != cfg.expected_observation_count
                or len(self.prediction.predictors.arm_ids) != cfg.expected_model_count
            ):
                raise ValueError(
                    "prediction service does not match platform frozen training inventory"
                )
            self.prediction.reserve(self.output / "predictions")
            simulation_sources = [
                dict(record, role=record.get("role", "platform_workbench_source"))
                for record in self.simulation.source_bindings
            ]
            if self.simulation.library is not None:
                simulation_sources.extend(
                    dict(
                        path=str(self.simulation.library / name),
                        sha256=expected,
                        role="saved_simulation_library",
                    )
                    for name, expected in self.simulation.library_hashes.items()
                )
            self.sources = merge_sources(
                [
                    *self.sources,
                    *simulation_sources,
                    *self.prediction.sources,
                    *(
                        pin(Path(__file__).parent / name)
                        for name in (
                            "__init__.py",
                            "m1_portal.py",
                            "m1_portal_assets.py",
                            "m1_runtime.py",
                            "m1_sockets.py",
                        )
                    ),
                ]
            )
            workspace = Path(__file__).resolve().parents[3]
            self.sources = merge_sources(
                [
                    *self.sources,
                    pin(workspace / "workflows/serve_platform.py"),
                    pin(workspace / "scripts/legacy/Start-ArSpecTwin-Platform.ps1"),
                ]
            )
            check_sources(self.sources)
            (self.output / "platform.inputs.json").write_bytes(
                canonical(
                    dict(
                        schema_version="1.0.0",
                        platform_id=cfg.platform_id,
                        source_bindings=self.sources,
                        startup_scientific_execution_requested=False,
                    )
                )
            )
            # Bind everything before serving anything; never take over an existing port.
            self.servers["simulation"] = bind_owned_service(
                create_workbench_server, self.simulation, cfg.simulation_port
            )
            self.servers["prediction"] = bind_owned_service(
                create_server, self.prediction, cfg.prediction_port
            )
            self.servers["hub"] = create_hub_server(
                self.registry,
                port=cfg.hub_port,
                stop_callback=self.request_stop,
                stop_token=secrets.token_urlsafe(32),
            )
            for name in ("simulation", "prediction"):
                server = self.servers[name]
                server.RequestHandlerClass = self.gated_handler(server.RequestHandlerClass)
            self.servers["hub"].runtime_metadata = self.checked_metadata
            for name, server in self.servers.items():
                thread = Thread(
                    target=server.serve_forever,
                    kwargs=dict(poll_interval=0.1),
                    name=f"arspectwin-{name}",
                    daemon=True,
                )
                self.threads[name] = thread
                thread.start()
            self.status = "running"
            self.write_state()
        except BaseException as error:
            self.status = "failed_startup"
            self.error = dict(type=type(error).__name__, message=str(error))
            self.close()
            raise

    def close(self) -> None:
        if self.closed:
            return
        self.stop_event.set()
        for name, server in self.servers.items():
            if name in self.threads:
                server.shutdown()
            server.server_close()
        for thread in self.threads.values():
            thread.join(timeout=5)
        hanging = [name for name, thread in self.threads.items() if thread.is_alive()]
        if hanging:
            self.status = "failed_shutdown"
            self.error = dict(type="ShutdownTimeout", message=str(hanging))
        if self.simulation is not None:
            self.simulation.close()
        if self.status not in ("failed_startup", "failed_shutdown"):
            try:
                check_sources(self.sources)
                self.status = "stopped"
            except (ValueError, OSError) as error:
                self.status = "failed_source_drift"
                self.error = dict(type=type(error).__name__, message=str(error))
        self.closed = True
        self.write_state()

    def serve(self) -> None:
        self.start()
        print(f"ArSpecTwin platform: {self.metadata()['urls']['hub']}/", flush=True)
        print(f"Session: {self.output}", flush=True)
        try:
            while not self.stop_event.is_set():
                try:
                    self.stop_event.wait(0.25)
                except KeyboardInterrupt:
                    try:
                        self.request_stop()
                    except ValueError as error:
                        print(str(error), flush=True)
        finally:
            self.close()
