"""Software-only routing fixtures, not physical or instrument data."""

from __future__ import annotations

import json
from contextlib import contextmanager
from threading import Thread

import pytest
import yaml
from test_m1_analysis_browser import _call
from test_m1_analysis_browser import _fixture as child_fixture

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_analysis_browser as child
from arspectwin.datasets import m1_analysis_queue_browser as web


def _fixture(tmp_path, monkeypatch, *, missing=False, failed=False):
    groups, slots, views = [], [], []
    for alias in ("group-a", "group-b"):
        folder = tmp_path / alias
        folder.mkdir()
        config, root, _ = child_fixture(folder)
        manifest = json.loads((root / child.MANIFEST).read_bytes())
        manifest["source_physical_group"] = alias
        (root / child.MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
        app = child.AnalysisBrowser(config)
        groups.append(
            dict(
                alias=alias,
                mode="saved_paths",
                source_directory=str(root),
                source_physical_group=alias,
                source_split="validation",
                status="failed" if failed and alias == "group-b" else "reused",
                error="fixture failure" if failed and alias == "group-b" else None,
            )
        )
        for record in manifest["records"]:
            sensitivity = record["source_sensitivity_record"]
            slots.append(
                dict(
                    group_alias=alias,
                    profile_id=record["profile_id"],
                    arm=record["arm"],
                    path_status=record["status"],
                    sensitivity_status=sensitivity["status"],
                    fit_status=sensitivity["source_fit_record"]["status"],
                    point_count=len(record["points"]),
                )
            )
        if not missing or alias != "group-b":
            views.append(dict(alias=alias, analysis_browser_config=str(config)))
        assert app.metadata()["point_count"] == 54
    queue = tmp_path / "queue"
    queue.mkdir()
    state = dict(
        queue_id="software-queue",
        status="completed",
        groups=groups,
        slots=slots,
        counts={"new_cpu_propagation_count": 0},
        coverage={"point_count": 108},
        budget={},
        reservation={},
    )
    (queue / web.queue.STATE).write_text(json.dumps(state), encoding="utf-8")
    (queue / "coverage.csv").write_text("software_fixture\n", encoding="utf-8")
    (queue / web.queue.MANIFEST).write_text(
        json.dumps(
            dict(
                source_bindings=[],
                output_hashes={"coverage.csv": file_sha256(queue / "coverage.csv")},
            )
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(web.queue, "verify_analysis_queue", lambda directory: state)
    config = tmp_path / "batch.yaml"
    config.write_text(
        yaml.safe_dump(
            dict(schema_version="1.0.0", port=8776, queue_directory=str(queue), group_views=views)
        ),
        encoding="utf-8",
    )
    return config, queue, state


@contextmanager
def _server(app):
    server = web.create_analysis_queue_browser_server(app, port=0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_scoped_views_and_exports_equal_original_bytes(tmp_path, monkeypatch):
    config, _, _ = _fixture(tmp_path, monkeypatch)
    app = web.AnalysisQueueBrowser(config)
    meta = app.metadata()
    assert len(meta["groups"]) == 2
    assert meta["ready_group_count"] == 2
    assert meta["new_forward_evaluation_count"] == 0
    for alias, original in app.children.items():
        for profile, arm in original.records:
            for i in range(9):
                for route in (
                    f"/api/profiles/{profile}/arms/{arm}/points/{i}",
                    f"/exports/{profile}/{arm}/points/{i}.csv",
                ):
                    assert (
                        app.response(f"/groups/{alias}" + route)[:2] == original.response(route)[:2]
                    )
        assert (
            app.response(f"/groups/{alias}/exports/parameters.csv")[0]
            == original.response("/exports/parameters.csv")[0]
        )
        for name in original.download_hashes:
            route = "/downloads/" + name
            assert app.response(f"/groups/{alias}" + route)[0] == original.response(route)[0]


def test_adapter_scopes_urls_and_suppresses_mutating_workbench(tmp_path, monkeypatch):
    app = web.AnalysisQueueBrowser(_fixture(tmp_path, monkeypatch)[0])
    html = app.response("/groups/group-a/index.zh.html")[0].decode()
    script = app.response("/groups/group-a/assets/analysis.js")[0].decode()
    assert 'href="/groups/group-a/assets/analysis.css"' in html
    assert 'id="language" hidden' in html
    assert 'get("/groups/group-a/api/meta")' in script
    assert "arspectwin-analysis-selection" in script
    meta = json.loads(app.response("/groups/group-a/api/meta")[0])
    assert meta["observation_workbench_url"] is None


@pytest.mark.parametrize("mode", ["missing", "failed"])
def test_unavailable_groups_remain_visible_without_scientific_panel(tmp_path, monkeypatch, mode):
    app = web.AnalysisQueueBrowser(_fixture(tmp_path, monkeypatch, **{mode: True})[0])
    group = app.metadata()["groups"][1]
    assert group["availability"] != "ready" and group["paths"] == []
    with pytest.raises(web.BrowserError) as error:
        app.response("/groups/group-b/index.zh.html")
    assert error.value.status == 424


@pytest.mark.parametrize("field", ["source_physical_group", "source_split", "source_directory"])
def test_cross_group_identity_rejected(tmp_path, monkeypatch, field):
    config, _, state = _fixture(tmp_path, monkeypatch)
    state["groups"][0][field] = "wrong"
    with pytest.raises(ValueError, match="identity"):
        web.AnalysisQueueBrowser(config)


@pytest.mark.parametrize("target", ["config", "queue", "child"])
def test_global_drift_closes_even_other_group_views(tmp_path, monkeypatch, target):
    config, root, _ = _fixture(tmp_path, monkeypatch)
    app = web.AnalysisQueueBrowser(config)
    path = {
        "config": config,
        "queue": root / "coverage.csv",
        "child": tmp_path / "group-b/source.txt",
    }[target]
    path.write_bytes(path.read_bytes() + b"\nchanged")
    for route in ("/api/meta", "/assets/batch.js", "/groups/group-a/exports/parameters.csv"):
        with pytest.raises(web.BrowserError) as error:
            app.response(route)
        assert error.value.status == 409


@pytest.mark.parametrize(
    "route",
    [
        "/groups/unknown/api/meta",
        "/run",
        "/downloads/queue.claim.json",
        "/groups/group-a/../../source.txt",
        "/api/meta?x=1",
    ],
)
def test_unregistered_routes_rejected(tmp_path, monkeypatch, route):
    app = web.AnalysisQueueBrowser(_fixture(tmp_path, monkeypatch)[0])
    with _server(app) as server:
        assert _call(server, route)[0] == 404


def test_http_read_only_origin_and_frame_policy(tmp_path, monkeypatch):
    app = web.AnalysisQueueBrowser(_fixture(tmp_path, monkeypatch)[0])
    with _server(app) as server:
        root = _call(server, "/index.zh.html")
        assert root[0] == 200 and "frame-src 'self'" in root[2]["Content-Security-Policy"]
        # The workbench embeds this portal from a loopback origin, so both the landing page and
        # the group pages accept exactly 'self' plus loopback parents (no wider frame-ancestors).
        for route in ("/index.zh.html", "/groups/group-a/index.en.html"):
            policy = _call(server, route)[2]["Content-Security-Policy"]
            assert "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*" in policy
            assert "frame-ancestors 'none'" not in policy
        assert _call(server, "/api/meta", headers={"Origin": "https://invalid.example"})[0] == 403
        assert _call(server, "/api/meta", headers={"Host": "invalid.example"})[0] == 403
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            assert _call(server, "/api/meta", method=method)[0] == 405


@pytest.mark.parametrize("mode", ["duplicate", "unknown", "status", "point_count"])
def test_registration_and_slot_mismatch_rejected(tmp_path, monkeypatch, mode):
    config, _, state = _fixture(tmp_path, monkeypatch)
    data = yaml.safe_load(config.read_bytes())
    if mode == "duplicate":
        data["group_views"].append(data["group_views"][0])
    elif mode == "unknown":
        data["group_views"][0]["alias"] = "unknown"
    elif mode == "status":
        state["slots"][0]["fit_status"] = "wrong"
    else:
        state["slots"][0]["point_count"] = 1
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError):
        web.AnalysisQueueBrowser(config)


def test_views_never_call_scientific_execution_or_svd(tmp_path, monkeypatch):
    from arspectwin.identifiability import m1_analysis_pipeline as pipeline
    from arspectwin.infer import m1_native_forward as forward
    from arspectwin.infer import m1_observation_task as task

    def forbidden(*args, **kwargs):
        raise AssertionError("read-only viewer attempted scientific execution")

    config, _, _ = _fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(pipeline, "run_analysis_pipeline", forbidden)
    monkeypatch.setattr(task, "run_observation_task", forbidden)
    monkeypatch.setattr(task, "fit_observation_SI", forbidden)
    monkeypatch.setattr(forward.NativeForward, "predict_counts_SI", forbidden)
    monkeypatch.setattr(child.np.linalg, "svd", forbidden)
    app = web.AnalysisQueueBrowser(config)
    for route in (
        "/api/meta",
        "/api/health",
        "/groups/group-a/index.zh.html",
        "/groups/group-b/api/profiles/resolution-2048/arms/joint_shapes/points/0",
        "/groups/group-a/exports/parameters.csv",
    ):
        assert app.response(route)[0]
