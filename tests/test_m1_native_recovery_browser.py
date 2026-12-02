"""Read-only recovery viewer contracts; all generated fixtures are software-only."""

import csv
import io
import json
from contextlib import contextmanager
from threading import Thread

import numpy as np
import pytest
import yaml
from test_m1_instrument_browser import _call
from test_m1_native_recovery_run import _prepare

from arspectwin.datasets import m1_recovery_browser as web
from arspectwin.infer import m1_native_recovery_run as recovery


@contextmanager
def _server(app):
    server = web.create_recovery_browser_server(app, port=0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture
def browser(tmp_path, monkeypatch):
    config, reference, _ = _prepare(tmp_path, monkeypatch)
    root = recovery.run_native_recovery(config, tmp_path / "saved")
    path = tmp_path / "viewer.yaml"
    path.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                port=8771,
                workbench_port=8769,
                dataset_browser_port=8770,
                runs=[dict(alias="development", directory="saved")],
            )
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(recovery, "fit_observation_SI", lambda *a, **k: pytest.fail("refit"))
    return web.NativeRecoveryBrowser(path), root, reference


def test_all_slots_both_arms_and_native_residuals_are_read_only(browser):
    app, root, reference = browser
    before = {p: p.read_bytes() for r in (root, reference) for p in r.rglob("*") if p.is_file()}
    meta = app.run_metadata("development")
    assert meta["observation_slot_count"] == 20 and meta["arm_slot_count"] == 40
    assert meta["requested_observation_count"] == 2 and len(meta["observations"]) == 20
    chosen = next(r for r in meta["observations"] if r["recovery_requested"])
    sample = app.sample("development", chosen["profile_id"], str(chosen["global_sample_index"]))
    assert len(sample["pixel_edges_m"]) == len(sample["spectra_counts"]) + 1
    assert sample["target_units"][0] == "K"
    for arm, result in sample["arms"].items():
        fit = np.array(result["predicted_counts"])
        mask = np.array(sample["fit_mask"])
        residual = np.array(result["weighted_residual"], dtype=float)
        assert np.all(np.isnan(residual[~mask]))
        assert np.allclose(
            residual[mask],
            (fit[mask] - sample["spectra_counts"][mask]) / sample["sigma_counts"][mask],
        )
        assert np.isclose(np.sum(residual[mask] ** 2), result["record"]["data_chi_square"])
        assert len(result["attempts"]) == 3
        assert result["parameter_is_fixed"] == (
            [False] * 4 + [True] * 2 if arm == "fixed_shapes" else [False] * 6
        )
    assert before == {
        p: p.read_bytes() for r in (root, reference) for p in r.rglob("*") if p.is_file()
    }


def test_nonselected_arrays_become_null_and_csv_does_not_impute(browser):
    app, _, _ = browser
    row = next(
        r for r in app.run_metadata("development")["observations"] if not r["recovery_requested"]
    )
    route = (
        f"/api/runs/development/profiles/{row['profile_id']}/samples/{row['global_sample_index']}"
    )
    sample = json.loads(app.response(route)[0])
    assert not sample["record"]["recovery_requested"]
    for arm in sample["arms"].values():
        assert set(arm["predicted_counts"]) == {None}
        assert set(arm["weighted_residual"]) == {None}
        assert arm["attempts"] == []
    body, _, name = app.response(route.replace("/api/", "/exports/") + ".csv")
    rows = list(csv.DictReader(io.StringIO(body.decode("utf-8-sig"))))
    assert len(rows) == len(sample["spectra_counts"]) and name.endswith(".csv")
    assert all(r["joint_shapes_predicted_counts"] == "" for r in rows)
    assert rows[0]["pixel_left_m"] == str(sample["pixel_edges_m"][0])
    parameters = list(
        csv.DictReader(
            io.StringIO(app.response("/exports/development/parameters.csv")[0].decode("utf-8-sig"))
        )
    )
    assert len(parameters) == 40 * 6  # all arm/observation/parameter slots
    assert any(r["is_fixed"] == "True" for r in parameters)
    assert any(r["estimated_value_SI"] == "" for r in parameters)


def test_http_pages_headers_original_download_and_route_guards(browser):
    app, root, _ = browser
    with _server(app) as server:
        for language in ("zh", "en"):
            code, body, headers = _call(server, f"/index.{language}.html")
            assert code == 200 and f'lang="{language}"'.encode() in body
            assert headers["Cache-Control"] == "no-store" and "Content-Security-Policy" in headers
        for suffix in ("js", "css"):
            assert _call(server, f"/assets/recovery-browser.{suffix}")[0] == 200
        assert json.loads(_call(server, "/api/meta")[1])["new_optimizer_execution_count"] == 0
        code, body, headers = _call(server, "/downloads/development/estimates.npz")
        assert code == 200 and body == (root / "estimates.npz").read_bytes()
        assert "attachment;" in headers["Content-Disposition"]
        assert _call(server, "/figures/development/physical-parity.png")[0] == 200
        for path in (
            "/api/meta?x=1",
            "/api/runs/unknown",
            "/downloads/development/%2e%2e/viewer.yaml",
            "/downloads/development/a%5cb",
            "/downloads/development/missing",
            "/api/runs/development/profiles/unknown/samples/0",
            "/api/runs/development/profiles/sampling-4096/samples/-1",
        ):
            assert _call(server, path)[0] == 404
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            assert _call(server, "/api/meta", method=method)[0] == 405
        for headers in (
            {"Host": "evil.example"},
            {"Origin": "https://evil.example"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            assert _call(server, "/api/meta", headers=headers)[0] == 403


@pytest.mark.parametrize("target", ["output", "source", "config"])
def test_hash_drift_refuses_cached_arrays_and_exports(browser, target):
    app, root, reference = browser
    path = {
        "output": root / "recovery-index.csv",
        "source": reference / "predictions.npz",
        "config": app.config_path,
    }[target]
    path.write_bytes(path.read_bytes() + b"\n")
    with _server(app) as server:
        assert _call(server, "/api/runs/development")[0] == 409
        assert _call(server, "/exports/development/parameters.csv")[0] == 409


def test_profile_index_is_global_not_case_or_domain_row(browser):
    app, _, _ = browser
    observations = app.run_metadata("development")["observations"]
    for row in observations:
        selected = app.sample("development", row["profile_id"], str(row["global_sample_index"]))
        assert selected["record"]["global_sample_index"] == row["global_sample_index"]
    with pytest.raises(web.BrowserError):
        app.sample("development", observations[-1]["profile_id"], "0")
    for update in (
        dict(host="0.0.0.0"),
        dict(runs=[dict(alias="../x", directory="saved")]),
        dict(runs=[dict(alias="x", directory="saved"), dict(alias="x", directory="saved")]),
    ):
        raw = yaml.safe_load(app.config_path.read_bytes())
        app.config_path.write_text(yaml.safe_dump(dict(raw, **update)), encoding="utf-8")
        with pytest.raises(ValueError):
            web.NativeRecoveryBrowser(app.config_path)


def test_audit_preserves_all_exports_and_independent_quality_flags(browser):
    app, _, _ = browser
    receipt = web.audit_recovery_browser(app)
    assert receipt["status"] == "passed"
    run = receipt["runs"][0]
    assert run["parameter_csv_row_count"] == 240 and len(run["fitted_residual_records"]) == 4
    assert run["all_original_sources_unchanged"]
    # Explicit presentation-only flags in a software fixture, not physical evidence.
    row = next(
        r for r in app.run_metadata("development")["observations"] if r["recovery_requested"]
    )
    record = app.records["development"][("joint_shapes", row["global_sample_index"])]
    record["best_on_boundary"] = True
    record["inconsistent_solutions"] = True
    sample = app.sample("development", row["profile_id"], str(row["global_sample_index"]))
    assert sample["arms"]["joint_shapes"]["record"]["best_on_boundary"]
    assert sample["arms"]["joint_shapes"]["record"]["inconsistent_solutions"]
