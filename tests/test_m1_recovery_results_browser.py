"""Read-only result browser contracts; tiny arrays are software fixtures only."""

import json
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np
import pytest
from test_m1_planned_exposure_atlas import fixture as atlas_fixture

from arspectwin.infer import m1_planned_exposure_atlas as atlas
from arspectwin.infer import m1_planned_exposure_recovery as recovery
from arspectwin.learn.m1_frozen_predictor import canonical, pin
from arspectwin.platform import m1_recovery_results_browser as browser


@pytest.fixture
def ready(tmp_path, monkeypatch):
    sources, marker = atlas_fixture(tmp_path, monkeypatch)
    for source in sources:
        (source / "observations").mkdir()
        (source / "observations/observations.manifest.json").write_bytes(
            canonical(dict(wavelength_medium="air", source_kind="simulation_development"))
        )
    root = atlas.build_atlas(sources, tmp_path / "atlas")
    config = tmp_path / "browser.json"
    config.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                browser_id="software-results",
                atlas_directory=str(root),
                atlas_manifest_sha256=pin(root / atlas.MANIFEST)["sha256"],
            )
        )
    )
    return config, root, marker


def test_startup_and_catalog_never_decode_arrays_or_execute(ready, monkeypatch):
    cfg, root, _ = ready
    before = [pin(p) for p in root.iterdir()]
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("metadata decoded arrays"))
    monkeypatch.setattr(recovery, "run_recovery", lambda *a: pytest.fail("refit"))
    app = browser.ResultsBrowser(cfg)
    catalog = app.catalog()
    assert catalog["read_only"] and catalog["scientific_evaluations"] == 0
    assert len(catalog["observations"]) == 9 and len(catalog["plans"]) == 6
    assert catalog["branch_status_counts"] == dict(converged=18)
    assert before == [pin(Path(p["path"])) for p in before]


def test_saved_counts_masks_residuals_and_units_are_exact(ready, monkeypatch):
    cfg, root, _ = ready
    monkeypatch.setattr(recovery, "run_recovery", lambda *a: pytest.fail("refit"))
    app = browser.ResultsBrowser(cfg)
    value = app.view("obs-006")
    assert value["observation"]["job_key"] == "row-002"
    assert value["observation"]["noise_mode"] == "off"
    assert len(value["branches"]) == 2 and value["usable_pixels"] == 8
    with np.load(root / atlas.ARRAYS, allow_pickle=False) as data:
        np.testing.assert_array_equal(value["observed_counts"], data["observed_counts"][6])
        np.testing.assert_array_equal(value["pixel_edges_m"], data["pixel_edges_m"])
        np.testing.assert_array_equal(
            value["branches"][0]["weighted_residuals"], data["weighted_residuals"][12]
        )


@pytest.mark.parametrize("key", ["obs-999", "../obs-000", "obs-1", "row-000"])
def test_only_registered_observation_keys(ready, key):
    with pytest.raises(ValueError):
        browser.ResultsBrowser(ready[0]).view(key)


@pytest.mark.parametrize(
    "name",
    ["../planned-atlas.npz", "planned-atlas.state.json", "C:/secret", "sub/../parameters-SI.csv"],
)
def test_downloads_are_allowlisted_not_arbitrary_paths(ready, name):
    with pytest.raises(ValueError):
        browser.ResultsBrowser(ready[0]).artifact_bytes(name)


def test_source_or_output_drift_fail_closed(ready):
    cfg, root, marker = ready
    app = browser.ResultsBrowser(cfg)
    marker.write_text("changed software source", encoding="utf-8")
    with pytest.raises(ValueError):
        app.catalog()
    marker.write_text("arbitrary software fixture; no physical validation", encoding="utf-8")
    (root / "parameters-SI.csv").write_text("changed software artifact", encoding="utf-8")
    with pytest.raises(ValueError):
        app.view("obs-000")
    with pytest.raises(ValueError):
        app.artifact_bytes("parameters-SI.csv")


@contextmanager
def running(app):
    server = browser.create_server(app, port=0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def test_http_read_only_headers_byte_exact_download_and_origin(ready):
    cfg, root, _ = ready
    with running(browser.ResultsBrowser(cfg)) as (server, url):
        for route in (
            "/index.zh.html",
            "/index.en.html",
            "/app.js",
            "/app.css",
            "/api/catalog",
            "/api/observations/obs-008",
        ):
            with urlopen(url + route, timeout=10) as response:
                assert response.status == 200
                assert response.headers["Cache-Control"] == "no-store"
                assert response.headers["X-Content-Type-Options"] == "nosniff"
        with urlopen(url + "/download/parameters-SI.csv", timeout=10) as response:
            assert response.read() == (root / "parameters-SI.csv").read_bytes()
            assert "attachment" in response.headers["Content-Disposition"]
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            with pytest.raises(HTTPError) as error:
                urlopen(Request(url + "/api/runs", method=method, data=b"{}"), timeout=10)
            assert error.value.code == 405
        for headers in (
            {"Host": "evil.invalid"},
            {"Origin": "http://evil.invalid"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            with pytest.raises(HTTPError) as error:
                urlopen(Request(url + "/api/catalog", headers=headers), timeout=10)
            assert error.value.code == 403
        assert server.server_address[0] == "127.0.0.1"
        with pytest.raises(OSError):
            browser.create_server(browser.ResultsBrowser(cfg), port=server.server_port)
        with pytest.raises(HTTPError) as error:
            urlopen(url + "/download/../planned-atlas.state.json", timeout=10)
        assert error.value.code == 409


def test_invalid_config_hash_is_rejected(ready):
    cfg, _, _ = ready
    value = json.loads(cfg.read_text("utf-8"))
    value["atlas_manifest_sha256"] = "sha256:" + "0" * 64
    cfg.write_bytes(canonical(value))
    with pytest.raises(ValueError, match="hash"):
        browser.ResultsBrowser(cfg)
