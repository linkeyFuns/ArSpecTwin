"""Versioned platform extension: native job predictions share the owned hub."""

from __future__ import annotations

import secrets
from pathlib import Path
from threading import Thread
from typing import Any, Literal

import yaml

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin
from arspectwin.learn.m1_prediction_browser import PredictionBrowser, create_server
from arspectwin.platform.m1_native_jobs import (
    NativeBrowserConfig,
    NativeJobBrowser,
    create_native_hub,
)
from arspectwin.platform.m1_runtime import PlatformRuntime
from arspectwin.platform.m1_sockets import bind_owned_service
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_workbench import M1Workbench, create_workbench_server


class NativePlatformConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    base_platform_config: Path
    native_browser_config: Path


class NativePlatformRuntime(PlatformRuntime):
    def __init__(self, config: str | Path, output: str | Path):
        self.extension_path = Path(config).resolve()
        cfg = NativePlatformConfig.model_validate(
            yaml.safe_load(self.extension_path.read_text("utf-8"))
        )
        self.extension = cfg.model_copy(
            update={
                key: (self.extension_path.parent / getattr(cfg, key)).resolve()
                for key in ("base_platform_config", "native_browser_config")
            }
        )
        browser_cfg = NativeBrowserConfig.model_validate(
            yaml.safe_load(self.extension.native_browser_config.read_text("utf-8"))
        )
        workspace = Path(__file__).resolve().parents[3]
        root = Path(output).resolve()
        protected = [
            *(workspace / n for n in ("src", "tests", "configs", "workflows", "data", "docs")),
            *(
                (self.extension.native_browser_config.parent / p).resolve()
                for p in browser_cfg.job_roots
            ),
        ]
        if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
            raise ValueError("independent native platform session required")
        self.native: NativeJobBrowser | None = None
        super().__init__(self.extension.base_platform_config, root)

    def metadata(self) -> dict[str, Any]:
        return dict(
            super().metadata(),
            platform_extension="stage112_native_saved_job_predictions",
            native_prediction_busy=False if self.native is None else self.native.busy,
            native_prediction_run_count=0 if self.native is None else len(self.native.runs()),
            native_prediction_url=None
            if "hub" not in self.servers
            else f"http://127.0.0.1:{self.servers['hub'].server_port}/native/index.zh.html",
        )

    def busy(self) -> bool:
        return super().busy() or (self.native is not None and self.native.busy)

    def start(self) -> None:
        if self.status != "preparing":
            raise ValueError("native platform cannot resume or start twice")
        cfg = self.registry.config
        try:
            self.simulation = M1Workbench(cfg.simulation_config)
            self.prediction = PredictionBrowser(cfg.prediction_config)
            self.native = NativeJobBrowser(self.extension.native_browser_config)
            if (
                self.prediction.predictors.root != cfg.training_directory
                or self.native.bridge.predictors.root != cfg.training_directory
                or len(self.prediction.predictors.rows) != cfg.expected_observation_count
                or len(self.prediction.predictors.arm_ids) != cfg.expected_model_count
                or self.prediction.predictors.arm_ids != self.native.bridge.predictors.arm_ids
            ):
                raise ValueError("platform services must share the exact latest model inventory")
            self.prediction.reserve(self.output / "predictions")
            self.native.reserve(self.output / "native-predictions")
            simulation_sources = [
                dict(r, role=r.get("role", "platform_workbench_source"))
                for r in self.simulation.source_bindings
            ]
            if self.simulation.library is not None:
                simulation_sources += [
                    dict(
                        path=str(self.simulation.library / n),
                        sha256=h,
                        role="saved_simulation_library",
                    )
                    for n, h in self.simulation.library_hashes.items()
                ]
            workspace = Path(__file__).resolve().parents[3]
            self.sources = merge_sources(
                [
                    *self.sources,
                    *simulation_sources,
                    *self.prediction.sources,
                    *self.native.sources,
                    pin(self.extension_path),
                    *(
                        pin(Path(__file__).parent / n)
                        for n in (
                            "__init__.py",
                            "m1_runtime.py",
                            "m1_sockets.py",
                            "m1_portal.py",
                            "m1_portal_assets.py",
                            "m1_native_runtime.py",
                            "m1_native_jobs.py",
                            "m1_native_jobs_assets.py",
                        )
                    ),
                    pin(workspace / "workflows/serve_native_platform.py"),
                    pin(workspace / "scripts/legacy/Start-ArSpecTwin-Native-Platform.ps1"),
                ]
            )
            check_sources(self.sources)
            (self.output / "platform.inputs.json").write_bytes(
                canonical(
                    dict(
                        schema_version="1.0.0",
                        platform_extension="stage112_native_saved_job_predictions",
                        source_bindings=self.sources,
                        startup_scientific_execution_requested=False,
                    )
                )
            )
            # Bind all three requested ports before any listener thread accepts a request.
            self.servers["simulation"] = bind_owned_service(
                create_workbench_server, self.simulation, cfg.simulation_port
            )
            self.servers["prediction"] = bind_owned_service(
                create_server, self.prediction, cfg.prediction_port
            )
            self.servers["hub"] = create_native_hub(
                self.registry,
                self.native,
                port=cfg.hub_port,
                stop_callback=self.request_stop,
                stop_token=secrets.token_urlsafe(32),
                native_token=secrets.token_urlsafe(32),
            )
            for server in self.servers.values():
                server.RequestHandlerClass = self.gated_handler(server.RequestHandlerClass)
            self.servers["hub"].runtime_metadata = self.checked_metadata
            for name, server in self.servers.items():
                thread = Thread(
                    target=server.serve_forever,
                    kwargs=dict(poll_interval=0.1),
                    name=f"arspectwin-native-{name}",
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
        if self.native is not None:
            self.native.close()
        super().close()
