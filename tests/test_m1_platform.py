"""Software-only inventories exercise navigation, provenance and lifecycle contracts."""

import json
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from arspectwin.learn.m1_frozen_predictor import canonical, digest, pin
from arspectwin.platform.m1_portal import (
    PlatformConfig,
    PlatformRegistry,
    create_hub_server,
    render_diagnostics,
)


def write(path, value):
    path.write_bytes(canonical(value))


@pytest.fixture
def registry(tmp_path):
    training, diagnostics = tmp_path / "training", tmp_path / "diagnostics"
    training.mkdir()
    diagnostics.mkdir()
    marker = tmp_path / "software-only.txt"
    marker.write_text("software provenance fixture; not physical reference data", encoding="utf-8")
    target_names = [
        "excitation_temperature_K",
        "total_upper_column_density_m2",
        "intrinsic_gaussian_sigma_m",
        "source_background_amplitude_W_m2_sr_m",
        "response_tilt_fraction",
        "background_slope_fraction",
    ]
    units = ["K", "m^-2", "m", "W m^-2 sr^-1 m^-1", "1", "1"]
    cohort = dict(
        target_names=target_names,
        target_units=units,
        sample_count=4,
        eligible_row_count=3,
        physical_group_count=3,
        feature_counts={"common_only": 2},
        source_context_id="software-only-context",
    )
    model = training / "model.software.npz"
    model.write_bytes(b"software weight file; never loaded as NPZ in navigation")
    payload = dict(
        method="frozen_incremental_intake_six_arm_grouped_ridge",
        run_id="software-only-run",
        cohort=cohort,
        arm_ids=["common_only__bands_only"],
        selected_models={
            "common_only__bands_only": dict(
                path=model.name, sha256=pin(model)["sha256"], alpha=1.0, feature_count=3
            )
        },
        source_bindings=[pin(marker)],
        output_hashes={model.name: pin(model)["sha256"]},
    )
    write(training / "feature-comparison.manifest.json", payload)
    state = dict(
        method=payload["method"],
        status="completed",
        directory=str(training.resolve()),
        manifest_sha256=pin(training / "feature-comparison.manifest.json")["sha256"],
    )
    write(training / "feature-comparison.state.json", dict(state, content_sha256=digest(state)))
    for name in (
        "matched-target-errors.png",
        "paired-parameters.csv",
        "observation-matches.csv",
        "learning-coverage.csv",
        "joint-diagnostics.zh.md",
        "joint-diagnostics.en.md",
    ):
        (diagnostics / name).write_text("software-only artifact", encoding="utf-8")
    d = dict(
        status="completed",
        method="exact_saved_learning_physical_observation_parameter_diagnostics",
        source_bindings=[pin(marker)],
        output_hashes={p.name: pin(p)["sha256"] for p in diagnostics.iterdir()},
        summary=dict(
            complete_common_group_count=1,
            complete_common_observation_count=1,
            physical_fit_count=2,
            paired_parameter_record_count=12,
            physical_fit_status_counts={"converged": 1, "boundary_limited": 1},
        ),
        metrics={
            "physics__fixed_shapes": dict(headline_four_target_score=0.5, six_target_score=None)
        },
    )
    write(diagnostics / "joint-diagnostics.manifest.json", d)
    write(diagnostics / "joint-diagnostics.state.json", dict(status="completed"))
    simulation = tmp_path / "simulation.yaml"
    simulation.write_text("schema_version: 1.0.0\n", encoding="utf-8")
    prediction = tmp_path / "prediction.yaml"
    prediction.write_text("schema_version: 1.0.0\n", encoding="utf-8")
    cfg = tmp_path / "platform.json"
    write(
        cfg,
        dict(
            schema_version="1.0.0",
            platform_id="software-only-platform",
            simulation_config=str(simulation),
            prediction_config=str(prediction),
            training_directory=str(training),
            diagnostics_directory=str(diagnostics),
            hub_port=0,
            simulation_port=0,
            prediction_port=0,
            expected_observation_count=4,
            expected_model_count=1,
        ),
    )
    return PlatformRegistry(cfg)


def test_registry_keeps_versions_and_scopes_distinct_without_npz_loading(registry):
    metadata = registry.metadata()
    assert metadata["learning"]["observation_count"] == 4
    assert metadata["learning"]["models"][0]["alpha"] == 1.0
    assert metadata["learning"]["model_family"] == "stage107_grouped_feature_ridge"
    assert metadata["simulation"]["prediction_model_family"] == "legacy_job_models_not_stage107"
    assert metadata["diagnostics"]["comparison_split"] == "matched_validation_subset"
    assert metadata["scientific_execution_requested"] is False


def test_diagnostics_uses_saved_values_and_not_a_six_parameter_score_for_fixed_arm(registry):
    html = render_diagnostics(registry, "zh")
    assert "0.500000" in html and "不评分" in html
    assert "激发温度不是电子温度" in html
    assert "matched-target-errors.png" in html


def test_source_drift_rejects_cached_inventory(registry):
    path = Path(registry.config.training_directory) / "model.software.npz"
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash"):
        registry.metadata()


def test_unknown_artifacts_cannot_escape_registered_diagnostics(registry):
    for name in ("../software-only.txt", "paired-errors-SI.npz", "joint-diagnostics.manifest.json"):
        with pytest.raises(ValueError, match="artifact"):
            registry.artifact(name)


def test_port_collisions_rejected_and_ephemeral_fixture_ports_allowed(registry):
    cfg = registry.config.model_dump()
    cfg.update(hub_port=8770, prediction_port=8770, simulation_port=8771)
    with pytest.raises(ValueError, match="distinct"):
        PlatformConfig.model_validate(cfg)


def test_read_only_hub_routes_and_stop_capability(registry):
    stopped = []
    server = create_hub_server(
        registry, port=0, stop_callback=lambda: stopped.append(True), stop_token="software-stop"
    )
    server.runtime_metadata = lambda: dict(
        status="running", owned_services=["hub", "prediction", "simulation"]
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(base + "/api/meta") as response:
            assert json.load(response)["registry"]["learning"]["observation_count"] == 4
        with urlopen(base + "/diagnostics/index.en.html") as response:
            assert b"matched validation" in response.read()
        with pytest.raises(HTTPError) as failed:
            urlopen(Request(base + "/api/meta", headers={"Host": "outside.invalid"}))
        assert failed.value.code == 403
        for path in ("/diagnostics/../software-only.txt", "/api/predict", "/api/jobs"):
            with pytest.raises(HTTPError):
                urlopen(base + path)
        for headers, code in (({}, 403), ({"Origin": base, "X-ArSpec-Stop": "wrong"}, 403)):
            with pytest.raises(HTTPError) as failed:
                urlopen(
                    Request(
                        base + "/api/session/stop",
                        data=b"{}",
                        headers={"Content-Type": "application/json", **headers},
                    )
                )
            assert failed.value.code == code
        with urlopen(
            Request(
                base + "/api/session/stop",
                data=b"{}",
                headers={
                    "Content-Type": "application/json",
                    "Origin": base,
                    "X-ArSpec-Stop": "software-stop",
                },
            )
        ) as response:
            assert json.load(response)["status"] == "stop_requested"
        assert stopped == [True]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


def test_navigation_never_reads_npz_arrays(registry, monkeypatch):
    import numpy as np

    def forbidden(*args, **kwargs):
        raise AssertionError("navigation must not load arrays")

    monkeypatch.setattr(np, "load", forbidden)
    fresh = PlatformRegistry(registry.path)
    assert fresh.metadata()["learning"]["observation_count"] == 4
    assert "0.500000" in render_diagnostics(fresh, "en")


@pytest.fixture
def runtime(registry, tmp_path, monkeypatch):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from types import SimpleNamespace

    import arspectwin.platform.m1_runtime as module

    class Workbench:
        busy = False
        source_bindings = []
        workbench_identity = {"software_only": True}
        library = None

        def __init__(self, path):
            self._contexts = {"reference": self}
            self.closed = False

        def close(self):
            self.closed = True

    class Browser:
        sources = []
        output = None

        def __init__(self, path):
            self.predictors = SimpleNamespace(
                root=registry.config.training_directory, rows=range(4), arm_ids=["software-model"]
            )

        def reserve(self, output):
            self.output = output
            (output / "requests").mkdir(parents=True)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"software-only service")

    def server(app, port=None):
        return ThreadingHTTPServer(("127.0.0.1", port), Handler)

    monkeypatch.setattr(module, "M1Workbench", Workbench)
    monkeypatch.setattr(module, "PredictionBrowser", Browser)
    monkeypatch.setattr(module, "create_server", server)
    monkeypatch.setattr(module, "create_workbench_server", server)
    return module.PlatformRuntime(registry.path, tmp_path / "session")


def test_owned_lifecycle_starts_zero_jobs_and_stops_all_threads(runtime):
    runtime.start()
    assert runtime.status == "running"
    assert len(runtime.servers) == 3
    assert runtime.metadata()["automatic_scientific_execution_count"] == 0
    runtime.request_stop()
    runtime.close()
    assert runtime.status == "stopped" and runtime.simulation.closed
    assert all(not t.is_alive() for t in runtime.threads.values())
    state = json.loads((runtime.output / "platform.state.json").read_text("utf-8"))
    assert state["prediction_request_receipt_count"] == 0
    runtime.close()  # idempotent, no replay


def test_busy_stop_is_rejected_and_does_not_interrupt_job(runtime):
    from concurrent.futures import Future
    from types import SimpleNamespace

    runtime.start()
    future = Future()
    runtime.simulation._contexts["child"] = SimpleNamespace(
        busy=False, _width_futures={"pending": future}
    )
    try:
        with pytest.raises(ValueError, match="active"):
            runtime.request_stop()
        assert not runtime.stop_event.is_set() and runtime.status == "running"
    finally:
        future.set_result(None)
        runtime.request_stop()
        runtime.close()


def test_occupied_port_failure_preserves_state_and_existing_listener(runtime):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    listener = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    runtime.registry.config = runtime.registry.config.model_copy(
        update={"prediction_port": listener.server_port}
    )
    try:
        with pytest.raises(OSError):
            runtime.start()
        assert runtime.status == "failed_startup" and runtime.closed
        assert listener.socket.fileno() >= 0
        assert all(not t.is_alive() for t in runtime.threads.values())
        state = json.loads((runtime.output / "platform.state.json").read_text("utf-8"))
        assert state["status"] == "failed_startup" and state["error"]["type"] == "OSError"
    finally:
        listener.server_close()


def test_session_refuses_overwrite_or_frozen_output(registry, tmp_path):
    from arspectwin.platform.m1_runtime import PlatformRuntime

    with pytest.raises(ValueError, match="independent"):
        PlatformRuntime(registry.path, registry.config.training_directory / "session")
    path = tmp_path / "existing-session"
    path.mkdir()
    with pytest.raises(FileExistsError):
        PlatformRuntime(registry.path, path)
