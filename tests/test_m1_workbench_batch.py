"""Batch admission contracts; mocked CPU outputs are software-only fixtures."""

import hashlib
import json

import pytest
from test_m1_workbench import _app, _call, _server

from arspectwin.simulate import m1_workbench as web


@pytest.mark.parametrize(
    "payload",
    [
        {"cases": []},
        {"cases": [{}] * 7},
        {"cases": [{}, {}]},
        {"cases": [{"temperature_factor": True}]},
        {"cases": [{"exposure_factor": 4}]},
        {"cases": [{"source_directory": "client-path"}]},
        {"cases": [{"random_seed": 17}]},
        {"cases": [{}], "noisy_replicates": 4},
    ],
)
def test_invalid_batch_does_not_create_jobs(tmp_path, monkeypatch, payload):
    with _server(_app(tmp_path, monkeypatch)) as server:
        assert _call(server, "/api/batches", method="POST", payload=payload)[0] == 422
        assert list(server.app.jobs_directory.glob("web-*")) == []


def test_ordered_batch_freezes_all_cases_and_preserves_single_admission(tmp_path, monkeypatch):
    with _server(_app(tmp_path, monkeypatch)) as server:
        payload = {
            "cases": [{"temperature_factor": 0.9}, {"temperature_factor": 1.1}],
            "random_seed": 42,
            "noisy_replicates": 1,
        }
        code, body, _ = _call(server, "/api/batches", method="POST", payload=payload)
        assert code == 202, body
        job = json.loads(body)["job_id"]
        server.app.wait_for_active(timeout=10)
        state = json.loads(_call(server, f"/api/jobs/{job}")[1])
        assert state["status"] == "completed" and not state["worker_active"]
        assert state["web_submission"]["request_kind"] == "batch"
        config = json.loads((server.app._root(job) / "operating.config.json").read_text("utf-8"))
        assert [r["scenario_id"] for r in config["scenarios"]] == [
            "reference",
            "case_001",
            "case_002",
        ]
        assert [r["temperature_factor"] for r in config["scenarios"]] == [1, 0.9, 1.1]
        assert config["random_seed"] == 42
        code, body, _ = _call(server, f"/api/jobs/{job}/summary")
        assert code == 200 and json.loads(body)["case_count"] == 3
        assert _call(server, f"/jobs/{job}/batch-summary.simulation.v0.1.0/cases.csv")[0] == 200
        assert _call(server, f"/jobs/{job}/batch-summary.simulation.v0.1.0/private.txt")[0] == 404
        # The old single-case endpoint is still a distinct supported request shape.
        code, body, _ = _call(
            server, "/api/jobs", method="POST", payload={"temperature_factor": 1.05}
        )
        assert code == 202
        server.app.wait_for_active(timeout=10)
        old = json.loads(_call(server, f"/api/jobs/{json.loads(body)['job_id']}")[1])
        assert old["web_submission"]["parameters"]["temperature_factor"] == 1.05


def test_rehashed_batch_order_tamper_is_rejected(tmp_path, monkeypatch):
    with _server(_app(tmp_path, monkeypatch)) as server:
        _, body, _ = _call(
            server,
            "/api/batches",
            method="POST",
            payload={"cases": [{"temperature_factor": 0.9}, {"temperature_factor": 1.1}]},
        )
        job = json.loads(body)["job_id"]
        server.app.wait_for_active(timeout=10)
        path = server.app._root(job) / "web-submission.manifest.json"
        record = json.loads(path.read_text("utf-8"))
        record["parameters"]["cases"].reverse()
        record.pop("content_sha256")
        record["content_sha256"] = "sha256:" + hashlib.sha256(web._canonical(record)).hexdigest()
        path.write_text(json.dumps(record), encoding="utf-8")
        assert _call(server, f"/api/jobs/{job}")[0] == 422


def test_batch_requires_same_origin_and_capability(tmp_path, monkeypatch):
    with _server(_app(tmp_path, monkeypatch)) as server:
        assert (
            _call(
                server,
                "/api/batches",
                method="POST",
                payload={"cases": [{}]},
                headers={"X-ArSpec-Token": "wrong"},
            )[0]
            == 403
        )
        assert list(server.app.jobs_directory.glob("web-*")) == []
