"""Software-only status fixtures; no plasma/calibration data."""

from __future__ import annotations

import csv
import io
import json
from contextlib import contextmanager
from threading import Thread

import pytest
import yaml
from test_m1_analysis_browser import _call
from test_m1_analysis_queue_browser import _fixture as batch_fixture

from arspectwin.datasets import m1_analysis_usability as web


def _fixture(tmp_path, monkeypatch, **options):
    batch, root, state = batch_fixture(tmp_path, monkeypatch, **options)
    config = tmp_path / "usability.yaml"
    config.write_text(
        yaml.safe_dump(dict(schema_version="1.0.0", port=8777, batch_browser_config=str(batch))),
        encoding="utf-8",
    )
    return config, root, state


@contextmanager
def _server(app):
    server = web.create_usability_server(app, port=0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_complete_slots_and_points_preserved_without_truth(tmp_path, monkeypatch):
    config, _, _ = _fixture(tmp_path, monkeypatch)
    app = web.AnalysisUsabilityBrowser(config)
    result = app.usability()
    assert len(result["slots"]) == 12 and len(result["points"]) == 108
    assert result["summary"]["viewable_slot_count"] == 12
    assert result["summary"]["prediction_available_point_count"] == 100
    assert all(row["source_status"] == "verified" for row in result["slots"])
    assert not any("truth" in k for row in result["points"] for k in row)
    assert all(row["usability_identity"] == app.identity for row in result["points"])
    assert app.metadata()["new_forward_evaluation_count"] == 0


def test_boundary_baseline_and_infeasible_are_independent_flags(tmp_path, monkeypatch):
    app = web.AnalysisUsabilityBrowser(_fixture(tmp_path, monkeypatch)[0])
    rows = [
        r
        for r in app.usability()["points"]
        if r["group_alias"] == "group-a"
        and r["profile_id"] == "narrow-8192"
        and r["arm"] == "joint_shapes"
    ]
    assert all(r["fit_status"] == "boundary_limited" and r["is_anomaly"] for r in rows)
    zero = rows[4]
    assert zero["prediction_available"] and zero["prediction_kind"] == "saved_baseline"
    assert not zero["finite_change_assessable"] and zero["passes_linearity_rule"] is None
    assert zero["linearity_status"] == "not_assessed"
    assert rows[8]["point_status"] == "infeasible" and not rows[8]["prediction_available"]
    assert "point_infeasible" in rows[8]["reason_codes"]
    regular_zero = app.usability()["points"][4]
    assert not regular_zero["is_anomaly"]


@pytest.mark.parametrize("mode", ["failed", "missing"])
def test_historical_convergence_not_current_eligibility(tmp_path, monkeypatch, mode):
    config, _, state = _fixture(tmp_path, monkeypatch, **{mode: True})
    for slot in state["slots"]:
        if slot["group_alias"] == "group-b":
            slot["planned_point_count"] = 9
            slot["point_records"] = [
                dict(support_step=i / 10, status="computed", error=None) for i in range(9)
            ]
    app = web.AnalysisUsabilityBrowser(config)
    slots = [s for s in app.usability()["slots"] if s["group_alias"] == "group-b"]
    assert any(s["fit_status"] == "converged" for s in slots)
    assert all(not s["analysis_viewable"] and s["is_anomaly"] for s in slots)
    points = [p for p in app.usability()["points"] if p["group_alias"] == "group-b"]
    assert len(points) == 54 and all(p["point_status"] == "computed" for p in points)
    assert all(not p["prediction_available"] and p["passes_linearity_rule"] is None for p in points)


def test_planned_unavailable_points_keep_slots_without_invented_steps(tmp_path, monkeypatch):
    config, _, state = _fixture(tmp_path, monkeypatch, failed=True)
    for slot in state["slots"]:
        if slot["group_alias"] == "group-b":
            slot.update(point_count=None, planned_point_count=9)
    app = web.AnalysisUsabilityBrowser(config)
    points = [p for p in app.usability()["points"] if p["group_alias"] == "group-b"]
    assert len(points) == 54
    assert all(
        p["record_kind"] == "planned_unavailable"
        and p["support_step"] is None
        and p["point_status"] is None
        and p["is_anomaly"]
        for p in points
    )


def test_group_error_blocks_prediction_even_if_registered(tmp_path, monkeypatch):
    config, _, state = _fixture(tmp_path, monkeypatch)
    state["groups"][0]["source_errors"] = ["fixture source error"]
    app = web.AnalysisUsabilityBrowser(config)
    rows = [r for r in app.usability()["points"] if r["group_alias"] == "group-a"]
    assert all(r["source_status"] == "group_error" and not r["prediction_available"] for r in rows)
    assert all(r["inspection_path"] is None for r in rows)


@pytest.mark.parametrize("mode", ["partial", "zero", "unknown"])
def test_partial_zero_and_unknown_point_inventories(tmp_path, monkeypatch, mode):
    config, _, state = _fixture(tmp_path, monkeypatch, failed=True)
    for slot in state["slots"]:
        if slot["group_alias"] == "group-b":
            if mode == "partial":
                slot.update(
                    point_count=5,
                    planned_point_count=9,
                    point_records=[
                        dict(support_step=i / 10, status="computed", error=None) for i in range(5)
                    ],
                )
            elif mode == "zero":
                slot.update(point_count=0, planned_point_count=0)
            else:
                slot.update(point_count=None)
    points = [
        p
        for p in web.AnalysisUsabilityBrowser(config).usability()["points"]
        if p["group_alias"] == "group-b"
    ]
    assert len(points) == {"partial": 54, "zero": 0, "unknown": 6}[mode]
    if mode == "partial":
        assert sum(p["record_kind"] == "planned_unavailable" for p in points) == 24
    elif mode == "unknown":
        assert all(
            p["record_kind"] == "unknown_inventory_marker" and p["point_index"] is None
            for p in points
        )


def test_linearity_outside_is_anomaly_but_not_missing_prediction(tmp_path, monkeypatch):
    config, _, _ = _fixture(tmp_path, monkeypatch)
    app = web.AnalysisUsabilityBrowser(config)
    record = app.children["group-a"].records["resolution-2048", "joint_shapes"]
    record["points"][0]["metrics"]["linearity_status"] = "outside_declared_limit"
    # Software object only; actual saved files are not altered or evaluated.
    row = app.usability()["points"][0]
    assert row["is_anomaly"] and row["prediction_available"]
    assert row["finite_change_assessable"] and row["passes_linearity_rule"] is False


def test_csv_is_self_contained_and_keeps_zero_false_null(tmp_path, monkeypatch):
    app = web.AnalysisUsabilityBrowser(_fixture(tmp_path, monkeypatch)[0])
    for kind, expected in (("slots", 12), ("points", 108)):
        body = app.response(f"/exports/usability-{kind}.csv")[0]
        assert body.startswith(b"\xef\xbb\xbf")
        rows = list(csv.DictReader(io.StringIO(body.decode("utf-8-sig"))))
        assert len(rows) == expected
        assert all(
            r["queue_id"]
            and r["queue_manifest_sha256"]
            and r["group_status"]
            and r["source_status"]
            and r["usability_identity"]
            for r in rows
        )
        assert all(r["policy"] == web.POLICY for r in rows)
    zero = next(r for r in rows if r["support_step"] == "0.0")
    assert zero["finite_change_assessable"] == "False" and zero["passes_linearity_rule"] == ""


def test_csv_formula_escape_retains_original_error_in_json(tmp_path, monkeypatch):
    config, _, state = _fixture(tmp_path, monkeypatch, failed=True)
    state["groups"][1]["error"] = '=formula\n"quoted"'
    app = web.AnalysisUsabilityBrowser(config)
    rows = list(
        csv.DictReader(
            io.StringIO(app.response("/exports/usability-slots.csv")[0].decode("utf-8-sig"))
        )
    )
    assert rows[6]["group_error"].startswith("'=")
    assert app.usability()["slots"][6]["group_error"].startswith("=")


@pytest.mark.parametrize("target", ["config", "queue", "child"])
def test_drift_rejects_cached_status_and_exports(tmp_path, monkeypatch, target):
    config, root, _ = _fixture(tmp_path, monkeypatch)
    app = web.AnalysisUsabilityBrowser(config)
    path = {
        "config": config,
        "queue": root / "coverage.csv",
        "child": tmp_path / "group-b/source.txt",
    }[target]
    path.write_bytes(path.read_bytes() + b"\nchanged")
    for route in ("/api/usability", "/exports/usability-slots.csv", "/assets/usability.js"):
        with pytest.raises(web.BrowserError) as error:
            app.response(route)
        assert error.value.status == 409


def test_read_only_routes_and_scope_link(tmp_path, monkeypatch):
    app = web.AnalysisUsabilityBrowser(_fixture(tmp_path, monkeypatch)[0])
    link = app.usability()["points"][0]["inspection_path"]
    assert link.startswith("/groups/group-a/index.") and "point=0" in link
    with _server(app) as server:
        assert _call(server, "/api/usability")[0] == 200
        assert _call(server, "/api/usability?filter=anomaly")[0] == 404
        assert _call(server, "/exports/usability-filtered.csv")[0] == 404
        assert _call(server, "/api/usability", method="POST")[0] == 405
        assert (
            _call(server, "/api/usability", headers={"Origin": "https://invalid.example"})[0] == 403
        )


def test_no_scientific_execution_or_svd(tmp_path, monkeypatch):
    import numpy as np

    from arspectwin.infer import m1_native_forward as forward
    from arspectwin.infer import m1_observation_task as task

    config, _, _ = _fixture(tmp_path, monkeypatch)

    def forbidden(*args, **kwargs):
        raise AssertionError("scientific execution forbidden")

    monkeypatch.setattr(forward.NativeForward, "predict_counts_SI", forbidden)
    monkeypatch.setattr(task, "run_observation_task", forbidden)
    monkeypatch.setattr(np.linalg, "svd", forbidden)
    app = web.AnalysisUsabilityBrowser(config)
    assert web.audit_usability(app)["preserved_point_row_count"] == 108


def test_export_manifest_matches_snapshot_and_refuses_overwrite(tmp_path, monkeypatch):
    app = web.AnalysisUsabilityBrowser(_fixture(tmp_path, monkeypatch)[0])
    root = web.export_usability(app, tmp_path / "export")
    from arspectwin.atomic import file_sha256

    manifest = json.loads((root / "usability-export.manifest.json").read_bytes())
    assert manifest["status"] == "completed" and manifest["usability_identity"] == app.identity
    assert len(manifest["source_bindings"]) == len(app.bindings)
    assert all(
        file_sha256(root / name) == digest for name, digest in manifest["output_hashes"].items()
    )
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    with pytest.raises(ValueError):
        web.export_usability(app, root)
    assert before == {p.name: p.read_bytes() for p in root.iterdir()}


def test_failed_export_preserves_partial_files_with_failure_status(tmp_path, monkeypatch):
    app = web.AnalysisUsabilityBrowser(_fixture(tmp_path, monkeypatch)[0])
    original = app._check
    target = tmp_path / "export"

    def late_failure():
        original()
        if target.exists():
            raise web.BrowserError(409, "fixture changed during export")

    monkeypatch.setattr(app, "_check", late_failure)
    with pytest.raises(web.BrowserError):
        web.export_usability(app, target)
    assert (target / "usability-points.csv").is_file()
    assert json.loads((target / "export-status.json").read_bytes())["status"] == "failed"
    assert not (target / "usability-export.manifest.json").exists()
