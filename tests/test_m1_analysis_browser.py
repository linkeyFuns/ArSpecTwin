"""Software-only viewer fixtures; numbers below are not plasma/calibration data."""

from __future__ import annotations

import csv
import http.client
import io
import json
from contextlib import contextmanager
from threading import Thread

import numpy as np
import pytest
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_analysis_browser as web


def _fixture(tmp_path, *, unavailable=False):
    root = tmp_path / "saved"
    root.mkdir()
    source = tmp_path / "source.txt"
    source.write_text("software fixture provenance", encoding="utf-8")
    steps = np.array([-0.1, -0.05, -0.01, -0.002, 0, 0.002, 0.01, 0.05, 0.1])
    arrays = {"support_steps": steps}
    records = []
    for pi, profile in enumerate(("resolution-2048", "sampling-4096", "narrow-8192")):
        shared = f"task{pi}"
        arrays[shared + "_pixel_centers_m"] = np.array([1.0, 2.0, 3.0])
        arrays[shared + "_fit_mask"] = np.array([False, True, True])
        arrays[shared + "_sigma_counts"] = np.array([2.0, 2.0, 2.0])
        arrays[shared + "_observed_counts"] = np.array([10.0, 20.0, 30.0])
        if not unavailable:
            arrays[shared + "_pixel_edges_m"] = np.array([0.5, 1.5, 2.5, 3.5])
        for arm in ("joint_shapes", "fixed_shapes"):
            prefix = shared + "_" + arm
            q = np.tile(np.array([0.5] * 6), (9, 1))
            q[:, 0] += steps
            params = 10 + q * 2
            pred = np.tile(np.array([10.0, 20.0, 30.0]), (9, 1)) + steps[:, None]
            weighted = np.tile(steps[:, None] / 2, (1, 3))
            weighted[:, 0] = np.nan
            points = []
            for i, step in enumerate(steps):
                status = "baseline_reused" if step == 0 else "computed"
                metrics = dict(
                    relative_linearity_error=None if step == 0 else 0.02,
                    linearity_status="not_assessed" if step == 0 else "within_declared_limit",
                    weighted_prediction_change_l2=float(abs(step)),
                    data_chi_square_change=float(step),
                    linear_residual_chi_square_change=float(step),
                )
                if pi == 2 and arm == "joint_shapes" and i > 4:
                    status, metrics = "infeasible", None
                    q[i, 4] = 1 + step
                if unavailable:
                    status, metrics = "source_unavailable", None
                if status in {"infeasible", "source_unavailable"}:
                    params[i], pred[i], weighted[i] = np.nan, np.nan, np.nan
                points.append(
                    dict(
                        status=status,
                        support_step=float(step),
                        metrics=metrics,
                        violated_indices=[4] if status == "infeasible" else [],
                        error="source unavailable" if unavailable else None,
                    )
                )
            arrays[prefix + "_candidate_coordinates"] = q
            arrays[prefix + "_candidate_parameters_SI"] = params
            arrays[prefix + "_predicted_counts"] = pred
            arrays[prefix + "_weighted_changes"] = weighted
            arrays[prefix + "_linear_weighted_changes"] = weighted.copy()
            if not unavailable:
                arrays[prefix + "_baseline_counts"] = np.array([10.0, 20.0, 30.0])
                arrays[prefix + "_baseline_coordinates"] = np.array([0.5] * 6)
                arrays[prefix + "_lower_parameters_SI"] = np.array([10.0] * 6)
                arrays[prefix + "_upper_parameters_SI"] = np.array([12.0] * 6)
            free = list(range(6 if arm == "joint_shapes" else 4))
            records.append(
                dict(
                    profile_id=profile,
                    arm=arm,
                    array_prefix=prefix,
                    status="source_unavailable" if unavailable else "completed",
                    fit_pixel_count=2,
                    points=points,
                    upstream_error=None,
                    source_sensitivity_record=dict(
                        status="unavailable" if unavailable else "accepted",
                        free_indices=free,
                        metrics=None
                        if unavailable
                        else dict(numerical_rank=len(free), condition_number=2),
                        source_fit_record=dict(
                            status="boundary_limited"
                            if pi == 2 and arm == "joint_shapes"
                            else "converged",
                            estimated_physical=None if unavailable else [11.0] * 6,
                        ),
                    ),
                )
            )
    np.savez(root / web.ARRAYS, **arrays)
    (root / "weak-direction-paths.zh.md").write_text("fixture", encoding="utf-8")
    p = dict(
        schema_version="1.0.0",
        method=web.SOURCE_METHOD,
        target_names=[f"software_axis_{i}" for i in range(6)],
        target_units=["1"] * 6,
        config=dict(support_steps=steps.tolist(), maximum_relative_linearity_error=0.05),
        source_bindings=[dict(path=str(source.resolve()), sha256=file_sha256(source))],
        output_hashes={
            name: file_sha256(root / name) for name in (web.ARRAYS, "weak-direction-paths.zh.md")
        },
        source_physical_group="software_fixture",
        source_split="validation",
        records=records,
    )
    (root / web.MANIFEST).write_text(json.dumps(p), encoding="utf-8")
    config = tmp_path / "browser.yaml"
    config.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0", host="127.0.0.1", port=8774, finite_paths_directory="saved"
            )
        ),
        encoding="utf-8",
    )
    return config, root, source


@contextmanager
def _server(app):
    server = web.create_analysis_browser_server(app, port=0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _call(server, path, *, method="GET", headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
    conn.request(method, path, headers=headers or {})
    response = conn.getresponse()
    result = response.status, response.read(), dict(response.getheaders())
    conn.close()
    return result


def _json(app, route):
    return json.loads(app.response(route)[0])


def test_all_slots_and_native_signed_vectors_are_preserved(tmp_path):
    config, root, _ = _fixture(tmp_path)
    before = {p: p.read_bytes() for p in root.iterdir()}
    app = web.AnalysisBrowser(config)
    meta = _json(app, "/api/meta")
    assert meta["path_count"] == 6 and meta["point_count"] == 54
    assert meta["point_status_counts"] == {"baseline_reused": 6, "computed": 44, "infeasible": 4}
    assert meta["upstream_fit_status_counts"] == {"converged": 5, "boundary_limited": 1}
    assert all(
        meta[k] == 0
        for k in (
            "new_forward_evaluation_count",
            "new_optimizer_execution_count",
            "new_noise_draw_count",
            "new_cpu_propagation_count",
        )
    )
    s = _json(app, "/api/profiles/resolution-2048/arms/joint_shapes/points/0")
    assert s["trial_parameters_SI"][0] == 10.8
    assert s["parameter_changes_SI"][0] == pytest.approx(-0.2)
    assert s["weighted_actual_changes"] == [None, -0.05, -0.05]
    assert s["weighted_signed_remainder"] == [None, 0.0, 0.0]
    assert s["pixel_edges_m"] == [0.5, 1.5, 2.5, 3.5]
    assert before == {p: p.read_bytes() for p in root.iterdir()}


def test_infeasible_and_baseline_are_not_accuracy_successes(tmp_path):
    app = web.AnalysisBrowser(_fixture(tmp_path)[0])
    point = _json(app, "/api/profiles/narrow-8192/arms/joint_shapes/points/8")
    assert point["point"]["status"] == "infeasible"
    assert point["candidate_coordinates"][4] == 1.1
    assert point["trial_parameters_SI"] == [None] * 6
    assert point["predicted_counts"] == [None] * 3
    assert point["point"]["metrics"] is None
    zero = _json(app, "/api/profiles/narrow-8192/arms/fixed_shapes/points/4")
    assert zero["point"]["metrics"]["relative_linearity_error"] is None
    assert zero["parameter_is_fixed"] == [False] * 4 + [True] * 2


def test_unavailable_paths_have_no_invented_edges_or_parameters(tmp_path):
    app = web.AnalysisBrowser(_fixture(tmp_path, unavailable=True)[0])
    s = _json(app, "/api/profiles/resolution-2048/arms/joint_shapes/points/0")
    assert s["pixel_edges_m"] is None and s["grid_status"] == "edges_unavailable"
    assert s["baseline_parameters_SI"] == [None] * 6
    assert s["parameter_changes_SI"] == [None] * 6
    assert _json(app, "/api/meta")["point_status_counts"] == {"source_unavailable": 54}


def test_csv_keeps_slots_units_and_native_precision(tmp_path):
    app = web.AnalysisBrowser(_fixture(tmp_path)[0])
    rows = list(
        csv.DictReader(io.StringIO(app.response("/exports/parameters.csv")[0].decode("utf-8-sig")))
    )
    assert len(rows) == 324
    excluded = [r for r in rows if r["point_status"] == "infeasible"]
    assert len(excluded) == 24 and all(r["trial_value_SI"] == "" for r in excluded)
    assert any(float(r["candidate_coordinate"]) > 1 for r in excluded)
    native = list(
        csv.DictReader(
            io.StringIO(
                app.response("/exports/resolution-2048/joint_shapes/points/0.csv")[0].decode(
                    "utf-8-sig"
                )
            )
        )
    )
    assert len(native) == 3 and native[0]["weighted_actual_change"] == ""
    assert [float(r["pixel_center_m"]) for r in native] == [1.0, 2.0, 3.0]


@pytest.mark.parametrize("target", ["source", "output", "manifest", "config"])
def test_cached_results_refuse_file_drift(tmp_path, target):
    config, root, source = _fixture(tmp_path)
    app = web.AnalysisBrowser(config)
    changed = {
        "source": source,
        "output": root / web.ARRAYS,
        "manifest": root / web.MANIFEST,
        "config": config,
    }[target]
    changed.write_bytes(changed.read_bytes() + b" ")
    for route in (
        "/api/meta",
        "/api/profiles/resolution-2048/arms/joint_shapes/points/0",
        "/exports/parameters.csv",
    ):
        with pytest.raises(web.BrowserError) as error:
            app.response(route)
        assert error.value.status == 409


@pytest.mark.parametrize(
    "route",
    [
        "/api/profiles/unknown/arms/joint_shapes",
        "/api/profiles/resolution-2048/arms/unknown",
        "/api/profiles/resolution-2048/arms/joint_shapes/points/00",
        "/api/profiles/resolution-2048/arms/joint_shapes/points/9",
        "/downloads/source.txt",
        "/figures/weak-direction-paths.npz",
    ],
)
def test_allowlisted_routes_only(tmp_path, route):
    app = web.AnalysisBrowser(_fixture(tmp_path)[0])
    with pytest.raises(web.BrowserError) as error:
        app.response(route)
    assert error.value.status == 404


def test_http_security_bilingual_and_download_identity(tmp_path):
    config, root, _ = _fixture(tmp_path)
    app = web.AnalysisBrowser(config)
    with _server(app) as server:
        for lang in ("zh", "en"):
            status, body, headers = _call(server, f"/index.{lang}.html")
            assert status == 200 and f'lang="{lang}"'.encode() in body
            assert headers["Cache-Control"] == "no-store"
            assert "default-src 'none'" in headers["Content-Security-Policy"]
        assert (
            _call(server, "/downloads/weak-direction-paths.npz")[1]
            == (root / web.ARRAYS).read_bytes()
        )
        for route in (
            "/api/meta?path=x",
            "/downloads/%2e%2e/source.txt",
            "/downloads/%5csource.txt",
            "/api/meta#x",
        ):
            assert _call(server, route)[0] == 404
        for header in (
            {"Host": "evil.example"},
            {"Origin": "https://evil.example"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            assert _call(server, "/api/meta", headers=header)[0] == 403
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            assert _call(server, "/api/meta", method=method)[0] == 405


def test_malformed_shapes_are_rejected_after_hash_check(tmp_path):
    config, root, _ = _fixture(tmp_path)
    with np.load(root / web.ARRAYS) as data:
        a = {k: data[k] for k in data.files}
    a["task0_joint_shapes_predicted_counts"] = np.ones((8, 3))
    np.savez(root / web.ARRAYS, **a)
    p = json.loads((root / web.MANIFEST).read_bytes())
    p["output_hashes"][web.ARRAYS] = file_sha256(root / web.ARRAYS)
    (root / web.MANIFEST).write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="shape"):
        web.AnalysisBrowser(config)


def test_failed_feasible_prediction_retains_candidate_si_and_original_error(tmp_path):
    config, root, _ = _fixture(tmp_path)
    with np.load(root / web.ARRAYS) as archive:
        a = {k: archive[k] for k in archive.files}
    for key in ("predicted_counts", "weighted_changes", "linear_weighted_changes"):
        a["task0_joint_shapes_" + key][0] = np.nan
    np.savez(root / web.ARRAYS, **a)
    p = json.loads((root / web.MANIFEST).read_bytes())
    p["records"][0]["status"] = "completed_with_failures"
    p["records"][0]["points"][0].update(
        status="numerical_failed",
        metrics=None,
        error=dict(type="SoftwareFixture", message="failure retained"),
    )
    p["output_hashes"][web.ARRAYS] = file_sha256(root / web.ARRAYS)
    (root / web.MANIFEST).write_text(json.dumps(p), encoding="utf-8")
    app = web.AnalysisBrowser(config)
    s = _json(app, "/api/profiles/resolution-2048/arms/joint_shapes/points/0")
    assert s["trial_parameters_SI"][0] == 10.8
    assert s["predicted_counts"] == [None] * 3
    assert s["point"]["error"]["message"] == "failure retained"
    assert _json(app, "/api/meta")["point_count"] == 54


def test_asset_drift_disables_cached_views(tmp_path, monkeypatch):
    assets = tmp_path / "assets"
    assets.mkdir()
    for ext in ("html", "css", "js"):
        name = f"{web.ASSET_STEM}.{ext}"
        (assets / name).write_bytes((web.TEMPLATES / name).read_bytes())
    monkeypatch.setattr(web, "TEMPLATES", assets)
    app = web.AnalysisBrowser(_fixture(tmp_path)[0])
    (assets / f"{web.ASSET_STEM}.js").write_text("changed fixture asset", encoding="utf-8")
    with pytest.raises(web.BrowserError) as error:
        app.response("/api/meta")
    assert error.value.status == 409


def test_all_exports_with_forward_build_prediction_fit_and_svd_forbidden(tmp_path, monkeypatch):
    from arspectwin.identifiability import m1_weak_direction_paths as paths
    from arspectwin.infer import m1_native_forward, m1_observation_task

    def forbidden(*args, **kwargs):
        pytest.fail("read-only viewer executed scientific calculation")

    monkeypatch.setattr(paths, "build_native_forward", forbidden)
    monkeypatch.setattr(m1_native_forward, "build_native_forward", forbidden)
    monkeypatch.setattr(m1_native_forward.NativeForward, "predict_counts_SI", forbidden)
    monkeypatch.setattr(m1_observation_task, "run_observation_task", forbidden)
    monkeypatch.setattr(np.linalg, "svd", forbidden)
    receipt = web.audit_analysis_browser(web.AnalysisBrowser(_fixture(tmp_path)[0]))
    assert receipt["status"] == "passed" and len(receipt["slots"]) == 54
    assert receipt["parameter_csv_row_count"] == 324
