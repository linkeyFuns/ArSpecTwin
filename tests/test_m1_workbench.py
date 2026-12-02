"""Loopback HTTP and browser-data contracts; fixtures are software-only, not physics."""

from __future__ import annotations

import hashlib
import http.client
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread

import numpy as np
import pytest
import yaml
from test_m1_simulation_job import _request

from arspectwin.atomic import file_sha256
from arspectwin.simulate import m1_simulation_job as jobs
from arspectwin.simulate import m1_workbench as web
from arspectwin.simulate.m1_operating_sweep import BuiltM1OperatingSweep


def _app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> web.M1Workbench:
    request = _request(tmp_path)
    config = tmp_path / "workbench.yaml"
    config.write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.0.0",
                "host": "127.0.0.1",
                "port": 8769,
                "request_template": request.name,
                "jobs_directory": "managed-jobs",
                "library_directory": None,
            }
        ),
        encoding="utf-8",
    )

    def build(path: Path) -> BuiltM1OperatingSweep:
        c = yaml.safe_load(path.read_text(encoding="utf-8"))
        repeats = 1 + c["noisy_replicates"]
        records = [
            dict(
                case_index=ci,
                case_id=case["scenario_id"],
                draw_index=d,
                noise_mode="off" if d == 0 else "shot_read",
                status="sampled",
            )
            for ci, case in enumerate(c["scenarios"])
            for d in range(repeats)
        ]
        return BuiltM1OperatingSweep(
            {
                "config": c,
                "source_records": [
                    dict(role="operating_config", path=str(path), sha256=file_sha256(path))
                ],
                "case_records": [
                    dict(case_id=case["scenario_id"], status="ready") for case in c["scenarios"]
                ],
                "sample_records": records,
                "sample_count": len(records),
                "new_noise_draw_count": len(c["scenarios"]) * c["noisy_replicates"],
            },
            {
                "pixel_centers_m": np.asarray([650e-9, 750e-9, 950e-9]),
                "cpu_expected_counts": np.ones((2, 3)),
                "sampled_counts": np.ones((len(records), 3)),
                "usable_mask": np.ones((len(records), 3), dtype=bool),
                "saturated_mask": np.zeros((len(records), 3), dtype=bool),
            },
        )

    def write(built: BuiltM1OperatingSweep, root: Path) -> Path:
        root.mkdir()
        (root / jobs.SWEEP_MANIFEST).write_text(json.dumps(built.payload), encoding="utf-8")
        np.savez_compressed(root / "m1-operating-sweep.npz", **built.arrays)
        (root / "index.zh.html").write_text("software fixture report", encoding="utf-8")
        return root

    monkeypatch.setattr(jobs, "build_m1_operating_sweep", build)
    monkeypatch.setattr(jobs, "write_m1_operating_sweep", write)
    monkeypatch.setattr(jobs, "validate_m1_operating_sweep", lambda root: None)
    return web.M1Workbench(config)


@contextmanager
def _server(app: web.M1Workbench) -> Iterator[web.WorkbenchHTTPServer]:
    server = web.create_workbench_server(app, port=0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        app.close()


def _call(
    server: web.WorkbenchHTTPServer,
    path: str,
    *,
    method: str = "GET",
    payload: object = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, bytes, dict[str, str]]:
    port = server.server_address[1]
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    base = {
        "Content-Type": "application/json",
        "Origin": f"http://127.0.0.1:{port}",
        "X-ArSpec-Token": server.app.token,
    }
    base.update(headers or {})
    connection.request(
        method, path, body=None if payload is None else json.dumps(payload), headers=base
    )
    response = connection.getresponse()
    result = response.status, response.read(), dict(response.getheaders())
    connection.close()
    return result


def test_loopback_only_and_page_headers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError):
        web.M1WorkbenchConfig.model_validate(
            dict(
                schema_version="1.0.0",
                host="0.0.0.0",
                port=8769,
                request_template="x",
                jobs_directory="x",
            )
        )
    with _server(_app(tmp_path, monkeypatch)) as server:
        status, body, headers = _call(server, "/index.zh.html")
        assert status == 200 and server.app.token.encode() in body
        assert "Content-Security-Policy" in headers
        assert headers["Cache-Control"] == "no-store"
        assert b"workbench.js" in body
        assert _call(server, "/index.en.html")[0] == 200
        assert _call(server, "/api/meta")[0] == 200
        assert _call(server, "/api/jobs")[1] == b"[]"


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "attacker.example"},
        {"Origin": "https://attacker.example"},
        {"X-ArSpec-Token": "wrong"},
        {"X-ArSpec-Token": ""},
        {"Origin": ""},
        {"Sec-Fetch-Site": "cross-site"},
    ],
)
def test_cross_origin_or_missing_capability_never_submits(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    headers: dict[str, str],
) -> None:
    with _server(_app(tmp_path, monkeypatch)) as server:
        assert _call(server, "/api/jobs", method="POST", payload={}, headers=headers)[0] == 403
        assert list(server.app.jobs_directory.glob("web-*")) == []


@pytest.mark.parametrize(
    "payload",
    [
        {"source_demo_directory": "C:/arbitrary"},
        {"temperature_factor": float("nan")},
        {"exposure_factor": 100},
        {"noisy_replicates": 100},
        {"random_seed": -1},
        {"temperature_factor": True},
    ],
)
def test_invalid_parameters_do_not_create_jobs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    payload: dict,
) -> None:
    with _server(_app(tmp_path, monkeypatch)) as server:
        assert _call(server, "/api/jobs", method="POST", payload=payload)[0] == 422
        assert list(server.app.jobs_directory.glob("web-*")) == []


def test_submission_runs_once_status_and_artifacts_are_read_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _server(_app(tmp_path, monkeypatch)) as server:
        code, body, _ = _call(server, "/api/jobs", method="POST", payload={"exposure_factor": 1.25})
        assert code == 202, body
        job_id = json.loads(body)["job_id"]
        server.app.wait_for_active(timeout=10)
        code, state, _ = _call(server, f"/api/jobs/{job_id}")
        assert code == 200 and json.loads(state)["status"] == "completed"
        before = (server.app.jobs_directory / job_id / jobs.STATE_NAME).read_bytes()
        assert _call(server, f"/jobs/{job_id}/outputs/index.zh.html")[0] == 200
        assert _call(server, f"/jobs/{job_id}/request.yaml")[0] == 200
        assert _call(server, f"/jobs/{job_id}/runner.claim.json")[0] == 404
        assert _call(server, f"/jobs/{job_id}/../workbench.yaml")[0] == 404
        assert _call(server, "/jobs/%2e%2e/workbench.yaml")[0] == 404
        code, body, _ = _call(server, f"/api/jobs/{job_id}/spectra")
        assert code == 200 and len(json.loads(body)["sampled_counts"]) == 4
        assert (server.app.jobs_directory / job_id / jobs.STATE_NAME).read_bytes() == before
        admission = json.loads(
            (server.app.jobs_directory / job_id / "web-submission.manifest.json").read_text(
                encoding="utf-8"
            )
        )
        assert admission["parameters"]["exposure_factor"] == 1.25
        assert admission["job_input_manifest_sha256"] == json.loads(state)["input_manifest_sha256"]


def test_background_worker_does_not_block_status_and_busy_does_not_create_new_job(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _app(tmp_path, monkeypatch)
    original = jobs.build_m1_operating_sweep
    entered, release = Event(), Event()

    def wait_build(path: Path) -> BuiltM1OperatingSweep:
        entered.set()
        assert release.wait(timeout=10)
        return original(path)

    monkeypatch.setattr(jobs, "build_m1_operating_sweep", wait_build)
    with _server(app) as server:
        try:
            code, body, _ = _call(server, "/api/jobs", method="POST", payload={})
            assert code == 202 and entered.wait(timeout=5)
            job_id = json.loads(body)["job_id"]
            assert json.loads(_call(server, f"/api/jobs/{job_id}")[1])["status"] == "running"
            assert _call(server, "/api/jobs", method="POST", payload={})[0] == 409
            assert len(list(app.jobs_directory.glob("web-*"))) == 1
            assert _call(server, f"/api/jobs/{job_id}/spectra")[0] == 409
        finally:
            release.set()


def test_backend_failure_visible_and_survives_service_restart(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _app(tmp_path, monkeypatch)

    def fail(path: Path) -> BuiltM1OperatingSweep:
        raise ValueError("injected software-only worker failure")

    monkeypatch.setattr(jobs, "build_m1_operating_sweep", fail)
    with _server(app) as server:
        _, body, _ = _call(server, "/api/jobs", method="POST", payload={})
        job_id = json.loads(body)["job_id"]
        app.wait_for_active(timeout=10)
        assert json.loads(_call(server, f"/api/jobs/{job_id}")[1])["status"] == "failed"
    restarted = web.M1Workbench(app.config_path)
    with _server(restarted) as server:
        records = json.loads(_call(server, "/api/jobs")[1])
        assert records[0]["status"] == "failed"
        assert "worker failure" in records[0]["error"]["message"]
        assert restarted.busy is False  # History is not automatically rerun.


def test_protocol_limits_and_unknown_routes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _server(_app(tmp_path, monkeypatch)) as server:
        assert (
            _call(
                server,
                "/api/jobs",
                method="POST",
                payload={},
                headers={"Content-Type": "text/plain"},
            )[0]
            == 415
        )
        assert _call(server, "/api/jobs", method="POST", payload="x" * 9000)[0] == 413
        assert _call(server, "/api/jobs", method="POST", payload=[], headers={})[0] == 422
        assert _call(server, "/unknown")[0] == 404
        assert _call(server, "/api/jobs/../../request.yaml")[0] == 404
        assert _call(server, "/api/jobs?x=1")[0] == 404


def test_nonfinite_packet_slots_are_null_and_masks_retained(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _app(tmp_path, monkeypatch)
    original = jobs.build_m1_operating_sweep

    def software_missing_pixel(path: Path) -> BuiltM1OperatingSweep:
        built = original(path)
        built.arrays["sampled_counts"][3, 1] = np.nan
        built.arrays["usable_mask"][3, 1] = False
        return built

    monkeypatch.setattr(jobs, "build_m1_operating_sweep", software_missing_pixel)
    with _server(app) as server:
        _, body, _ = _call(server, "/api/jobs", method="POST", payload={})
        job_id = json.loads(body)["job_id"]
        app.wait_for_active(timeout=10)
        _, body, _ = _call(server, f"/api/jobs/{job_id}/spectra")
        data = json.loads(body)
        assert len(data["sample_records"]) == 4 and len(data["case_records"]) == 2
        assert data["sampled_counts"][3][1] is None
        assert data["usable_mask"][3][1] is False


def test_rehashed_web_parameter_tamper_is_not_silent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _server(_app(tmp_path, monkeypatch)) as server:
        _, body, _ = _call(server, "/api/jobs", method="POST", payload={})
        job_id = json.loads(body)["job_id"]
        server.app.wait_for_active(timeout=10)
        path = server.app.jobs_directory / job_id / "web-submission.manifest.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["parameters"]["temperature_factor"] = 0.9
        record.pop("content_sha256")
        record["content_sha256"] = "sha256:" + hashlib.sha256(web._canonical(record)).hexdigest()
        path.write_text(json.dumps(record), encoding="utf-8")
        code, body, _ = _call(server, f"/api/jobs/{job_id}")
        assert code == 422 and b"submission/request replay mismatch" in body
        rows = json.loads(_call(server, "/api/jobs")[1])
        assert rows[0]["status"] == "inspection_failed"


def test_library_manifest_and_hashed_assets_are_served_without_directory_exposure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _app(tmp_path, monkeypatch)
    original.close()
    library = tmp_path / "software-only-library"
    library.mkdir()
    (library / "index.en.html").write_text("software-only fixture", encoding="utf-8")
    manifest = library / "expanded-portal.manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "output_hashes": {"index.en.html": file_sha256(library / "index.en.html")},
            }
        ),
        encoding="utf-8",
    )
    raw = yaml.safe_load(original.config_path.read_text(encoding="utf-8"))
    raw["library_directory"] = library.name
    original.config_path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with _server(web.M1Workbench(original.config_path)) as server:
        assert _call(server, "/library/expanded-portal.manifest.json")[1] == manifest.read_bytes()
        assert _call(server, "/library/index.en.html")[0] == 200
        assert _call(server, "/library/")[0] == 404
        (library / "index.en.html").write_text("changed software fixture", encoding="utf-8")
        assert _call(server, "/library/index.en.html")[0] == 409
