"""Unified hub software fixtures only; no invented physical inputs or execution."""

import json
import sys
from contextlib import contextmanager
from threading import Thread
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from arspectwin.learn.m1_frozen_predictor import canonical, pin
from arspectwin.platform import m1_demo_hub as hub


@pytest.fixture
def ready(tmp_path, monkeypatch):
    marker = tmp_path / "source.txt"
    marker.write_text("software fixture, not physical data", encoding="utf-8")
    exposure_root = tmp_path / "exposures"
    directory = exposure_root / "jobs/row-000"
    directory.mkdir(parents=True)
    row = dict(
        job_key="row-000",
        point_index=0,
        policy_id="toy-policy",
        status="completed",
        job_directory=str(directory),
        error=None,
    )
    blocked = dict(
        job_key="row-001",
        point_index=1,
        policy_id="toy-policy",
        status="plan_blocked",
        job_directory=None,
        error={"type": "ToyBlock", "message": "retained"},
    )
    observation = dict(
        observation_key="obs-000",
        observation_index=0,
        job_key="row-000",
        job_directory=str(directory),
        noise_mode="off",
        status="ready",
    )
    closed = []

    class Exposure:
        root = exposure_root
        sources = [pin(marker)]
        directories = {"row-000": directory}

        def __init__(self, config):
            pass

        def catalog(self):
            return dict(rows=[dict(row, can_run=True), blocked], automatic_execution=False)

        def close(self):
            closed.append(True)

    class Results:
        root = tmp_path / "atlas"
        sources = [pin(marker)]
        observations = {
            "obs-000": observation,
            "obs-001": dict(observation, observation_key="obs-001", noise_mode="shot_read"),
        }
        manifest = dict(catalog_rows=[row, blocked], observations=list(observations.values()))

        def __init__(self, config):
            pass

        def catalog(self):
            return dict(
                observations=list(self.observations.values()),
                branch_status_counts={"converged": 4},
                CPU_passing_records=2,
                source_binding_count=1,
                read_only=True,
            )

        def view(self, key):
            return dict(
                observation=self.observations[key],
                wavelength_m=[1, 2],
                pixel_edges_m=[0.5, 1.5, 2.5],
                observed_counts=[2, 3],
                usable_mask=[True, False],
                fit_wavelength_bounds_m=[1, 3],
                wavelength_medium="air",
                branches=[dict(status="slot_failed", error="retained")],
            )

        def artifact_bytes(self, name):
            if name not in hub.RESULT_DOWNLOADS:
                raise ValueError("allowlisted artifact required")
            return b"toy saved artifact"

    monkeypatch.setattr(hub, "ExposureBrowser", Exposure)
    monkeypatch.setattr(hub, "ResultsBrowser", Results)
    paths = [tmp_path / f"{kind}.json" for kind in ("exposure", "results")]
    for path in paths:
        path.write_bytes(canonical(dict(software_fixture=True)))
    config = tmp_path / "hub.json"
    config.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                hub_id="toy-hub",
                exposure_browser_config=str(paths[0]),
                exposure_browser_config_sha256=pin(paths[0])["sha256"],
                results_browser_config=str(paths[1]),
                results_browser_config_sha256=pin(paths[1])["sha256"],
            )
        )
    )
    return SimpleNamespace(
        config=config, marker=marker, closed=closed, row=row, observation=observation, paths=paths
    )


def test_startup_and_metadata_are_read_only_and_retain_all_rows(ready, monkeypatch):
    from arspectwin.simulate import m1_planned_exposure_job as jobs

    monkeypatch.setattr(jobs, "run_planned_exposure_job", lambda *a: pytest.fail("science"))
    before = {str(p): p.read_bytes() for p in ready.config.parent.rglob("*") if p.is_file()}
    with hub.DemoHub(ready.config) as app:
        value = app.metadata()
        assert value["read_only"] and value["new_scientific_calls"] == 0
        assert [r["status"] for r in value["exposure_rows"]] == ["completed", "plan_blocked"]
        assert all(r["can_run"] is False for r in value["exposure_rows"])
        assert value["counts"]["observations"] == 2 and value["counts"]["branches"] == 4
    assert ready.closed == [True]
    assert before == {str(p): p.read_bytes() for p in ready.config.parent.rglob("*") if p.is_file()}


def test_simulation_reads_only_saved_ideal_native_geometry(ready):
    with hub.DemoHub(ready.config) as app:
        value = app.simulation("obs-000")
        assert value["observed_counts"] == [2, 3] and value["pixel_edges_m"] == [0.5, 1.5, 2.5]
        assert "branches" not in value and value["new_scientific_calls"] == 0
        assert [r["observation_key"] for r in app.metadata()["ideal_observations"]] == ["obs-000"]
        for key in ("obs-001", "obs-999", "../obs-000"):
            with pytest.raises(ValueError):
                app.simulation(key)


@pytest.mark.parametrize("where", ["source", "config"])
def test_drift_blocks_metadata_and_simulation(ready, where):
    with hub.DemoHub(ready.config) as app:
        path = ready.marker if where == "source" else ready.config
        path.write_text("changed software source", encoding="utf-8")
        with pytest.raises(ValueError):
            app.metadata()
        with pytest.raises(ValueError):
            app.simulation("obs-000")


def test_mismatched_child_config_hash_rejected_without_array_reads(ready, monkeypatch):
    import numpy as np

    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("startup arrays"))
    ready.paths[1].write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        hub.DemoHub(ready.config)


def test_mismatched_atlas_job_identity_rejected_and_resource_closed(ready):
    ready.observation["job_directory"] = str(ready.config.parent / "unrelated")
    with pytest.raises(ValueError, match="identity"):
        hub.DemoHub(ready.config)
    assert ready.closed == [True]


@contextmanager
def running(app):
    server = hub.create_server(app)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def request(url, path, method="GET", headers=None):
    try:
        with urlopen(
            Request(url + path, method=method, headers=headers or {}), timeout=5
        ) as response:
            return response.status, dict(response.headers), response.read()
    except HTTPError as error:
        return error.code, dict(error.headers), error.read()


def test_all_views_and_recovery_adaptation_share_one_origin(ready):
    with hub.DemoHub(ready.config) as app, running(app) as (_, url):
        for prefix in ("", "/simulation", "/exposures", "/recovery"):
            for lang in ("zh", "en"):
                code, headers, body = request(url, f"{prefix}/index.{lang}.html")
                assert code == 200 and headers["Cache-Control"] == "no-store"
                assert b"ArSpecTwin" in body and b"/app.css" in body
                if prefix == "/recovery":
                    assert b"/simulation/index" in body and b"/recovery/index" in body
        _, _, body = request(url, "/recovery/app.js")
        assert b"/api/recovery/catalog" in body and b"/api/recovery/observations/" in body
        assert b"/recovery/download/" in body
        _, _, body = request(url, "/recovery/index.zh.html")
        assert b"/recovery/app.js" in body and b"/recovery/app.css" in body
        for path in (
            "/api/overview",
            "/api/simulation/obs-000",
            "/api/recovery/catalog",
            "/api/recovery/observations/obs-000",
        ):
            assert request(url, path)[0] == 200
        assert request(url, "/recovery/download/parameters-SI.csv")[2] == b"toy saved artifact"


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_every_mutation_is_rejected_even_for_old_execution_route(ready, method):
    with hub.DemoHub(ready.config) as app, running(app) as (_, url):
        assert request(url, "/api/runs", method)[0] == 405
        assert request(url, "/api/recovery/run", method)[0] == 405


def test_origin_traversal_source_failure_and_port_ownership(ready):
    with hub.DemoHub(ready.config) as app, running(app) as (server, url):
        for header in (
            {"Origin": "http://example.invalid"},
            {"Host": "example.invalid"},
            {"Sec-Fetch-Site": "same-site"},
        ):
            assert request(url, "/api/overview", headers=header)[0] == 403
        assert request(url, "/recovery/download/..%2Fsecret")[0] == 409
        assert request(url, "/api/simulation/obs-001")[0] == 409
        assert request(url, "/api/run")[0] == 404
        with pytest.raises(OSError):
            hub.create_server(app, port=server.server_port)
        ready.marker.write_text("changed software fixture", encoding="utf-8")
        code, _, body = request(url, "/api/overview")
        assert code == 409 and json.loads(body)["status"] == "failed_source_or_artifact"


def test_cli_check_only_never_binds_or_opens_browser(ready, monkeypatch, capsys):
    from workflows import serve_demo_hub as cli

    monkeypatch.setattr(cli, "create_server", lambda *a, **k: pytest.fail("check bound port"))
    monkeypatch.setattr(sys, "argv", ["serve_demo_hub", str(ready.config), "--check-only"])
    cli.main()
    assert json.loads(capsys.readouterr().out)["read_only"]


def test_child_config_change_during_loading_is_not_rebound(ready, monkeypatch):
    original = hub.ResultsBrowser

    def change(path):
        result = original(path)
        ready.paths[1].write_text("changed while loading", encoding="utf-8")
        return result

    monkeypatch.setattr(hub, "ResultsBrowser", change)
    with pytest.raises(ValueError):
        hub.DemoHub(ready.config)
    assert ready.closed == [True]
