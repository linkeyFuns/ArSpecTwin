"""Local delivery/startup contracts; software fixtures are not physical data."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import tomllib
from pathlib import Path

import pytest
import yaml
from test_m1_simulation_job import _request
from test_m1_workbench import _app
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.simulate import m1_preparation as preparation
from arspectwin.simulate.m1_simulation_job import _canonical


def _config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    request = _request(tmp_path)
    workbench = tmp_path / "workbench.yaml"
    workbench.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                port=8769,
                request_template=request.name,
                jobs_directory="jobs",
            )
        ),
        encoding="utf-8",
    )
    config = tmp_path / "preparation.yaml"
    config.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                workbench_config=workbench.name,
                require_saved_comparison=True,
            )
        ),
        encoding="utf-8",
    )
    comparison = tmp_path / "jobs" / preparation.DIRECTORY
    comparison.mkdir(parents=True)
    (comparison / "scan-comparison.state.json").write_text("{}")
    (comparison / "scan-comparison.manifest.json").write_text(
        json.dumps(dict(source_bindings=[], output_hashes={})),
    )
    monkeypatch.setattr(
        preparation,
        "read_scan_comparison",
        lambda root: dict(
            case_count=12, window_count=432, recorded_sample_count=24, scans=[], source_bindings=[]
        ),
    )
    return config


def _state(root: Path, status: str) -> None:
    root.mkdir(parents=True)
    value = dict(job_id=root.name, status=status, error={"message": "kept failure"})
    value["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(value)).hexdigest()
    (root / "job.state.json").write_bytes(_canonical(value))


def test_readiness_is_read_only_and_retains_failed_inventory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config(tmp_path, monkeypatch)
    _state(tmp_path / "jobs/web-aaaaaaaaaaaaaaaaaaaa", "failed")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    report = preparation.inspect_m1_preparation(config)
    assert report["status"] == "ready_to_start"
    assert report["jobs"][0]["status"] == "failed"
    assert report["jobs"][0]["error"]["message"] == "kept failure"
    assert report["new_cpu_propagation_count"] == 0
    assert not (tmp_path / "jobs/requests").exists()
    assert before == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_missing_page_resource_blocks_without_computing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config(tmp_path, monkeypatch)
    monkeypatch.setattr(preparation, "TEMPLATES", tmp_path / "missing-templates")
    report = preparation.inspect_m1_preparation(config)
    assert report["status"] == "blocked"
    assert any(
        c["check_id"] == "page_resources" and c["status"] == "blocked" for c in report["checks"]
    )


def test_source_hash_drift_blocks_instead_of_refreezing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config(tmp_path, monkeypatch)
    (tmp_path / "software-fixture-parent/software-fixture.txt").write_text("changed")
    report = preparation.inspect_m1_preparation(config)
    assert report["status"] == "blocked"
    assert "hash mismatch" in str(report["checks"])


def test_manifest_output_cannot_escape_its_directory(tmp_path: Path) -> None:
    manifest = tmp_path / "bad.manifest.json"
    manifest.write_text(json.dumps(dict(output_hashes={"../outside": "sha256:" + "0" * 64})))
    with pytest.raises(ValueError, match="escape"):
        preparation.check_manifest_tree(manifest, {})


def test_corrupt_job_slot_remains_visible_but_does_not_admit_a_rerun(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config(tmp_path, monkeypatch)
    root = tmp_path / "jobs/web-bbbbbbbbbbbbbbbbbbbb"
    root.mkdir(parents=True)
    (root / "job.state.json").write_text("broken")
    report = preparation.inspect_m1_preparation(config)
    assert report["status"] == "ready_to_start"
    assert report["jobs"][0]["status"] == "inspection_failed"
    assert report["jobs"][0]["error"]


def test_missing_model_registry_entry_blocks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config(tmp_path, monkeypatch)
    registry = tmp_path / "models.yaml"
    registry.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                models=[
                    dict(model_id="software-fixture", kind="pixel_ridge", directory="missing-model")
                ],
            )
        )
    )
    web = tmp_path / "workbench.yaml"
    value = yaml.safe_load(web.read_text())
    value["model_registry"] = registry.name
    web.write_text(yaml.safe_dump(value))
    report = preparation.inspect_m1_preparation(config)
    assert report["status"] == "blocked"
    assert any(
        c["check_id"] == "saved_models" and c["status"] == "blocked" for c in report["checks"]
    )


def test_report_is_exclusive_and_bound_to_inspected_sources(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config(tmp_path, monkeypatch)
    report = preparation.inspect_m1_preparation(config)
    target = tmp_path / "evidence/preparation.json"
    preparation.write_preparation_report(report, target)
    assert json.loads(target.read_text(encoding="utf-8"))["status"] == "ready_to_start"
    with pytest.raises(FileExistsError):
        preparation.write_preparation_report(report, target)
    (tmp_path / "request.yaml").write_text("changed")
    with pytest.raises(ValueError, match="source changed"):
        preparation.write_preparation_report(report, tmp_path / "drift.json")


def test_report_never_writes_into_scientific_directories(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config(tmp_path, monkeypatch)
    report = preparation.inspect_m1_preparation(config)
    with pytest.raises(ValueError, match="protected"):
        preparation.write_preparation_report(report, tmp_path / "jobs/evidence.json")


@pytest.mark.parametrize("busy", [False, True])
def test_matching_existing_server_is_reused_without_restarting_or_submitting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    busy: bool,
) -> None:
    config = _config(tmp_path, monkeypatch)
    report = preparation.inspect_m1_preparation(config)
    monkeypatch.setattr(
        preparation, "probe_workbench", lambda r: dict(status="matching", busy=busy)
    )
    monkeypatch.setattr(
        preparation, "serve_m1_workbench", lambda p: pytest.fail("must not restart existing server")
    )
    result = preparation.start_m1_preparation(report)
    assert result == {"status": "reused", "busy": busy}


def test_foreign_listener_is_not_killed_or_reconfigured(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config(tmp_path, monkeypatch)
    monkeypatch.setattr(preparation, "probe_workbench", lambda r: dict(status="unverified"))
    monkeypatch.setattr(preparation, "serve_m1_workbench", lambda p: pytest.fail("occupied port"))
    with pytest.raises(ValueError, match="occupied"):
        preparation.start_m1_preparation(preparation.inspect_m1_preparation(config))


def test_free_port_calls_only_existing_server_entry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config(tmp_path, monkeypatch)
    monkeypatch.setattr(preparation, "probe_workbench", lambda r: dict(status="available"))
    called = []
    monkeypatch.setattr(preparation, "serve_m1_workbench", lambda p: called.append(p))
    report = preparation.inspect_m1_preparation(config)
    assert preparation.start_m1_preparation(report)["status"] == "stopped"
    assert called == [Path(report["workbench_config_path"])]


def test_check_only_cli_records_report_without_starting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config(tmp_path, monkeypatch)
    monkeypatch.setattr(preparation, "start_m1_preparation", lambda r: pytest.fail("check only"))
    result = CliRunner().invoke(
        app,
        [
            "simulate",
            "prepare-m1",
            str(config),
            "--check-only",
            "--report-path",
            str(tmp_path / "proof.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "ready_to_start" in result.output
    assert (tmp_path / "proof.json").exists()


def test_invalid_config_is_a_recorded_blocked_check(tmp_path: Path) -> None:
    config = tmp_path / "invalid.yaml"
    config.write_text("schema_version: '1.0.0'\nworkbench_config: missing\nextra: no\n")
    report = preparation.inspect_m1_preparation(config)
    assert report["status"] == "blocked" and report["checks"][1]["check_id"] == "configuration"


def test_workbench_identity_is_frozen_at_service_creation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    web = _app(tmp_path, monkeypatch)
    try:
        identity = web.metadata()["workbench_identity"]
        assert identity["config_sha256"] == file_sha256(web.config_path)
        assert identity["request_template_sha256"] == file_sha256(web.template_path)
        web.config_path.write_text("changed after startup")
        assert web.metadata()["workbench_identity"] == identity
    finally:
        web.close()


def test_all_nine_ui_resources_have_package_data_declarations() -> None:
    root = Path(__file__).resolve().parents[1]
    settings = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    declared = settings["tool"]["setuptools"]["package-data"]["arspectwin.simulate"]
    for stem in ("m1_expanded_portal", "m1_workbench", "m1_scan_comparison"):
        for ext in ("html", "css", "js"):
            assert any(fnmatch.fnmatch(f"templates/{stem}.{ext}", pattern) for pattern in declared)


@pytest.mark.parametrize(
    "mode", ["matching", "wrong_identity", "oversize", "bad_json", "http_error"]
)
def test_probe_uses_only_bounded_loopback_get(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    config = _config(tmp_path, monkeypatch)
    report = preparation.inspect_m1_preparation(config)
    requests = []

    class Response:
        status = 500 if mode == "http_error" else 200

        def read(self, size: int) -> bytes:
            assert size == 65537
            if mode == "oversize":
                return b"x" * size
            if mode == "bad_json":
                return b"not JSON"
            return json.dumps(
                dict(
                    workbench_identity=(report["workbench_identity"] if mode == "matching" else {}),
                    busy=True,
                )
            ).encode()

    class Connection:
        def __init__(self, host: str, port: int, timeout: int) -> None:
            assert host == "127.0.0.1" and port == 8769 and timeout == 2

        def request(self, method: str, path: str) -> None:
            requests.append((method, path))

        def getresponse(self) -> Response:
            return Response()

        def close(self) -> None:
            pass

    class OccupiedSocket:
        def __enter__(self) -> OccupiedSocket:
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def setsockopt(self, *args: int) -> None:
            pass

        def bind(self, address: tuple[str, int]) -> None:
            raise OSError("software fixture: occupied port")

    monkeypatch.setattr(preparation.socket, "socket", OccupiedSocket)
    monkeypatch.setattr(preparation.http.client, "HTTPConnection", Connection)
    result = preparation.probe_workbench(report)
    assert result["status"] == ("matching" if mode == "matching" else "unverified")
    assert requests == [("GET", "/api/meta")]


def test_available_port_is_detected_without_a_connect_timeout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config(tmp_path, monkeypatch)
    report = preparation.inspect_m1_preparation(config)
    monkeypatch.setattr(
        preparation.http.client,
        "HTTPConnection",
        lambda *a, **k: pytest.fail("empty port needs no HTTP connection"),
    )
    with preparation.socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        report["port"] = reserve.getsockname()[1]
    assert preparation.probe_workbench(report) == {"status": "available"}
