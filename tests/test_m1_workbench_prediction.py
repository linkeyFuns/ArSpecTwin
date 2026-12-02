"""HTTP inference admission/lifecycle tests; worker output is software-only, not physics."""

import json
from threading import Event

from test_m1_workbench import _app, _call, _server

from arspectwin.atomic import file_sha256
from arspectwin.learn import m1_job_prediction as inference


def test_prediction_http_is_async_bound_and_readonly_on_saved_simulation(tmp_path, monkeypatch):
    app = _app(tmp_path, monkeypatch)
    registry = tmp_path / "registry.json"
    registry.write_text(
        json.dumps(
            dict(
                schema_version="1.0.0",
                models=[dict(model_id="software_only", kind="pixel_ridge", directory=".")],
            )
        ),
        encoding="utf-8",
    )
    app.predictors = inference.FrozenJobPredictors(registry)
    entered, release = Event(), Event()

    def run(job, predictors, root):
        state = inference.inspect_job_prediction(root)
        state = inference._save_state(root, dict(state, status="running"))
        entered.set()
        assert release.wait(10)
        (root / "predictions.csv").write_text("software-only HTTP fixture\n", encoding="utf-8")
        return inference._save_state(
            root,
            dict(
                state,
                status="completed",
                artifacts={"predictions.csv": file_sha256(root / "predictions.csv")},
            ),
        )

    monkeypatch.setattr(inference, "run_reserved_job_prediction", run)
    monkeypatch.setattr(inference, "read_job_prediction", lambda root: {"scope": "software_only"})
    with _server(app) as server:
        try:
            accepted = app.submit({})
            app.wait_for_active(timeout=10)
            job_id = accepted["job_id"]
            state_hash = file_sha256(app._root(job_id) / "job.state.json")
            route = f"/api/jobs/{job_id}/predict"
            assert _call(server, route, method="POST", payload={"models": "client-path"})[0] == 422
            assert (
                _call(
                    server,
                    route,
                    method="POST",
                    payload={},
                    headers={"Origin": "https://bad.example"},
                )[0]
                == 403
            )
            assert _call(server, route, method="POST", payload={})[0] == 202
            assert entered.wait(5)
            assert json.loads(_call(server, "/api/meta")[1])["busy"]
            assert (
                json.loads(_call(server, f"/api/jobs/{job_id}")[1])["prediction"]["status"]
                == "running"
            )
            assert _call(server, f"/api/jobs/{job_id}/predictions")[0] == 409
            assert _call(server, route, method="POST", payload={})[0] == 409
            assert _call(server, "/api/jobs", method="POST", payload={})[0] == 409
            release.set()
            app.wait_for_active(timeout=10)
            assert _call(server, f"/api/jobs/{job_id}/predictions")[0] == 200
            assert _call(server, f"/jobs/{job_id}/{inference.SIDECAR}/predictions.csv")[0] == 200
            assert _call(server, f"/jobs/{job_id}/{inference.SIDECAR}/runner.claim.json")[0] == 404
            assert _call(server, route, method="POST", payload={})[0] == 409
            assert file_sha256(app._root(job_id) / "job.state.json") == state_hash
        finally:
            release.set()
