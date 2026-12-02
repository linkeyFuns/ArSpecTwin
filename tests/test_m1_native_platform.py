"""Software-only lifecycle checks for the versioned native platform extension."""

from types import SimpleNamespace

import pytest
from test_m1_platform import registry, runtime  # noqa: F401

from arspectwin.learn.m1_frozen_predictor import canonical
from arspectwin.platform.m1_native_runtime import NativePlatformRuntime


@pytest.fixture
def native_runtime(runtime, tmp_path, monkeypatch):  # noqa: F811 - imported parent fixture
    import arspectwin.platform.m1_native_runtime as module
    import arspectwin.platform.m1_runtime as old

    job_root = tmp_path / "jobs"
    job_root.mkdir()
    marker = tmp_path / "marker.yaml"
    marker.write_text("software-only configuration", encoding="utf-8")
    native_config = tmp_path / "native.json"
    native_config.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                browser_id="software-native",
                bridge_config=str(marker),
                job_roots=[str(job_root)],
            )
        )
    )
    extension = tmp_path / "extension.json"
    extension.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                base_platform_config=str(runtime.registry.path),
                native_browser_config=str(native_config),
            )
        )
    )

    class Native:
        busy = False
        sources = []
        closed = False

        def __init__(self, path):
            self.bridge = SimpleNamespace(
                predictors=SimpleNamespace(
                    root=runtime.registry.config.training_directory, arm_ids=["software-model"]
                )
            )

        def reserve(self, path):
            path.mkdir()

        def runs(self):
            return []

        def check(self):
            pass

        def close(self):
            if self.busy:
                raise ValueError("native active")
            self.closed = True

    for name in ("M1Workbench", "PredictionBrowser", "create_server", "create_workbench_server"):
        monkeypatch.setattr(module, name, getattr(old, name))
    monkeypatch.setattr(module, "NativeJobBrowser", Native)
    return NativePlatformRuntime(extension, tmp_path / "native-session")


def test_native_owned_startup_and_shutdown_no_automatic_runs(native_runtime):
    app = native_runtime
    app.start()
    assert app.status == "running" and len(app.servers) == 3
    assert app.metadata()["native_prediction_run_count"] == 0
    assert app.metadata()["automatic_scientific_execution_count"] == 0
    assert "/native/index.zh.html" in app.metadata()["native_prediction_url"]
    app.request_stop()
    app.close()
    assert app.status == "stopped" and app.native.closed
    assert all(not t.is_alive() for t in app.threads.values())


def test_native_busy_prevents_stop_and_close(native_runtime):
    app = native_runtime
    app.start()
    app.native.busy = True
    try:
        with pytest.raises(ValueError, match="active"):
            app.request_stop()
        with pytest.raises(ValueError, match="active"):
            app.close()
        assert not app.stop_event.is_set()
    finally:
        app.native.busy = False
        app.request_stop()
        app.close()


def test_native_occupied_port_keeps_listener_and_failure_state(native_runtime):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    listener = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    app = native_runtime
    app.registry.config = app.registry.config.model_copy(
        update={"prediction_port": listener.server_port}
    )
    try:
        with pytest.raises(OSError):
            app.start()
        assert app.status == "failed_startup" and app.closed
        assert listener.socket.fileno() >= 0 and not app.threads
    finally:
        listener.server_close()
