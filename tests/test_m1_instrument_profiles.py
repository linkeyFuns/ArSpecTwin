"""Instrument isolation and numerical contracts; synthetic fixtures are not atomic data."""

from __future__ import annotations

import json
from pathlib import Path
from threading import Event

import numpy as np
import pytest
import yaml
from test_m1_simulation_job import _request
from test_m1_workbench import _app, _call, _server

from arspectwin.atomic import file_sha256
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.simulate import m1_instrument_job as profiles
from arspectwin.simulate import m1_operating_sweep as cpu
from arspectwin.simulate import m1_workbench as web

INSTRUMENT = Path(__file__).parents[1] / (
    "configs/instruments/generic_silicon_oes_ilsf_0p10nm_4096px_v0.1.0.yaml"
)


def _profile_request(tmp_path: Path) -> Path:
    origin = _request(tmp_path)
    raw = yaml.safe_load(origin.read_text("utf-8"))
    raw.update(
        backend="m1_instrument_profile_cpu",
        profile_id="sampling-4096",
        instrument_config=str(INSTRUMENT.resolve()),
    )
    origin.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return origin


def _synthetic_backend(monkeypatch: pytest.MonkeyPatch, *, failed: bool = False) -> None:
    def build(root: Path) -> cpu.BuiltM1OperatingSweep:
        request = profiles.load_request(root)
        instrument = load_general_spectrometer_config(request.instrument_config)

        def evaluate(physical: list[float], model: object) -> tuple[np.ndarray, np.ndarray]:
            if failed:
                raise ValueError("injected software-only forward failure")
            counts = np.full(instrument.model.pixel_centers_m.size, 4.0)
            return counts.copy(), counts.copy()

        built = cpu.run_m1_operating_sweep(
            request.operating_sweep,
            [1.0, 1.0, 1e-11, 0.0, 0.0, 0.0],
            instrument.model,
            evaluate,
        )
        built.payload.update(
            source_records=[
                dict(
                    role="operating_config",
                    path=str(root / "operating.config.json"),
                    sha256=file_sha256(root / "operating.config.json"),
                )
            ],
            instrument_profile=profiles.instrument_metadata(request.profile_id, instrument),
        )
        return built

    monkeypatch.setattr(profiles, "build_instrument_sweep", build)


@pytest.mark.parametrize("failed", [False, True])
def test_profile_run_once_qc_and_noise_off_preserve_all_slots(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failed: bool,
) -> None:
    _synthetic_backend(monkeypatch, failed=failed)
    root = profiles.submit_instrument_job(_profile_request(tmp_path), tmp_path / "job")
    assert profiles.inspect_instrument_job(root)["status"] == "queued"
    assert not (root / "outputs").exists()
    state = profiles.run_instrument_job(root)
    assert state["status"] == "completed"  # Execution and physical QC are separate.
    assert state["result"]["case_count"] == 1 and state["result"]["sample_count"] == 2
    assert state["result"]["all_cases_ready"] is (not failed)
    profiles.validate_instrument_job(root)
    with np.load(root / "outputs" / cpu.ARRAYS_NAME) as arrays:
        assert arrays["sampled_counts"].shape == (2, 4096)
        if failed:
            assert np.isnan(arrays["sampled_counts"]).all()
            assert not arrays["usable_mask"].any()
        else:
            np.testing.assert_array_equal(
                arrays["sampled_counts"][0], arrays["cpu_expected_counts"][0]
            )
    with pytest.raises(ValueError, match="queued"):
        profiles.run_instrument_job(root)


def test_profile_source_drift_is_terminal_failure_not_lost(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    origin = _profile_request(tmp_path)
    raw = yaml.safe_load(origin.read_text("utf-8"))
    local = tmp_path / "instrument.yaml"
    local.write_bytes(INSTRUMENT.read_bytes())
    raw["instrument_config"] = str(local)
    origin.write_text(yaml.safe_dump(raw), encoding="utf-8")
    root = profiles.submit_instrument_job(origin, tmp_path / "job")
    local.write_text(local.read_text("utf-8") + "\n# source drift\n", encoding="utf-8")
    state = profiles.run_instrument_job(root)
    assert state["status"] == "failed" and "source hash" in state["error"]["message"]
    assert profiles.inspect_instrument_job(root)["status"] == "failed"


def _multi_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> web.M1Workbench:
    original = _app(tmp_path, monkeypatch)
    original.close()
    config = yaml.safe_load(original.config_path.read_text("utf-8"))
    child = tmp_path / "child.yaml"
    child.write_text(
        yaml.safe_dump(
            dict(config, jobs_directory="profile-jobs", simulation_instrument=str(INSTRUMENT))
        ),
        encoding="utf-8",
    )
    config["instrument_profiles"] = [
        dict(
            profile_id="sampling-4096",
            label_zh="4096 像素",
            label_en="4096 pixels",
            workbench_config=child.name,
        )
    ]
    original.config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    _synthetic_backend(monkeypatch)
    return web.M1Workbench(original.config_path)


def test_profile_http_namespace_identity_isolation_and_model_guard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _server(_multi_app(tmp_path, monkeypatch)) as server:
        prefix = "/instruments/sampling-4096"
        metadata = json.loads(_call(server, prefix + "/api/meta")[1])
        assert metadata["instrument"]["pixel_count"] == 4096
        assert not metadata["prediction_available"] and metadata["scan_available"]
        page = _call(server, prefix + "/index.en.html")[1]
        assert (prefix + "/assets/workbench.js").encode() in page
        assert _call(server, prefix + "/assets/workbench.js")[0] == 200
        assert _call(server, "/instruments/unknown/api/meta")[0] == 404
        code, body, _ = _call(server, prefix + "/api/jobs", method="POST", payload={})
        assert code == 202, body
        job_id = json.loads(body)["job_id"]
        assert json.loads(body)["status_url"] == prefix + "/api/jobs/" + job_id
        server.app.wait_for_active(timeout=20)
        assert _call(server, "/api/jobs/" + job_id)[0] == 404
        state = json.loads(_call(server, prefix + "/api/jobs/" + job_id)[1])
        assert state["status"] == "completed"
        assert _call(server, prefix + f"/jobs/{job_id}/outputs/index.zh.html")[0] == 200
        for action in ("predict", "components", "width-response"):
            assert (
                _call(server, prefix + f"/api/jobs/{job_id}/{action}", method="POST", payload={})[0]
                == 409
            )
        assert _call(server, prefix + "/api/scans", method="POST", payload={})[0] == 422


def test_profile_and_reference_share_one_admission_worker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _multi_app(tmp_path, monkeypatch)
    build = profiles.build_instrument_sweep
    entered, release = Event(), Event()

    def waiting(root: Path) -> cpu.BuiltM1OperatingSweep:
        entered.set()
        assert release.wait(15)
        return build(root)

    monkeypatch.setattr(profiles, "build_instrument_sweep", waiting)
    with _server(app) as server:
        try:
            assert (
                _call(server, "/instruments/sampling-4096/api/jobs", method="POST", payload={})[0]
                == 202
            )
            assert entered.wait(5)
            assert json.loads(_call(server, "/api/meta")[1])["busy"]
            assert _call(server, "/api/jobs", method="POST", payload={})[0] == 409
        finally:
            release.set()


def test_profiles_reject_overlap_and_recursive_config(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _multi_app(tmp_path, monkeypatch)
    app.close()
    child = tmp_path / "child.yaml"
    config = yaml.safe_load(child.read_text("utf-8"))
    config["jobs_directory"] = "managed-jobs/child"
    child.write_text(yaml.safe_dump(config), encoding="utf-8")
    with pytest.raises(ValueError, match="overlap"):
        web.M1Workbench(app.config_path)


@pytest.mark.parametrize(
    "changes",
    [
        {"simulation_assumption_only": False},
        {"nonlinearity_curvature": 0.1},
        {"wavelength_min_nm": 700.0},
    ],
)
def test_unsupported_instrument_is_rejected_before_job_creation(
    tmp_path: Path,
    changes: dict,
) -> None:
    origin = _profile_request(tmp_path)
    instrument = yaml.safe_load(INSTRUMENT.read_text("utf-8"))
    instrument.update(changes)
    path = tmp_path / "variant.yaml"
    path.write_text(yaml.safe_dump(instrument), encoding="utf-8")
    request = yaml.safe_load(origin.read_text("utf-8"))
    request["instrument_config"] = str(path)
    origin.write_text(yaml.safe_dump(request), encoding="utf-8")
    with pytest.raises(ValueError):
        profiles.submit_instrument_job(origin, tmp_path / "job")
    assert not (tmp_path / "job").exists()


@pytest.mark.parametrize(
    "changes",
    [
        {"model_registry": "incompatible-models.yaml"},
        {"library_directory": "incompatible-library"},
        {
            "instrument_profiles": [
                {"profile_id": "nested", "label_zh": "x", "label_en": "x", "workbench_config": "x"}
            ]
        },
    ],
)
def test_variant_cannot_borrow_models_or_nest(changes: dict) -> None:
    raw = dict(
        schema_version="1.0.0",
        port=8769,
        request_template="x",
        jobs_directory="y",
        simulation_instrument="instrument.yaml",
        **changes,
    )
    with pytest.raises(ValueError, match="borrow"):
        web.M1WorkbenchConfig.model_validate(raw)


def test_rehashed_instrument_snapshot_tamper_is_detected(tmp_path: Path) -> None:
    root = profiles.submit_instrument_job(_profile_request(tmp_path), tmp_path / "job")
    normalized = json.loads((root / "request.resolved.json").read_text("utf-8"))
    normalized["profile_id"] = "other"
    (root / "request.resolved.json").write_text(json.dumps(normalized), encoding="utf-8")
    spec = json.loads((root / "job.inputs.manifest.json").read_text("utf-8"))
    spec["snapshot_hashes"]["request.resolved.json"] = file_sha256(root / "request.resolved.json")
    (root / "job.inputs.manifest.json").write_text(json.dumps(spec), encoding="utf-8")
    state = json.loads((root / "job.state.json").read_text("utf-8"))
    state["input_manifest_sha256"] = file_sha256(root / "job.inputs.manifest.json")
    profiles.durable._write_state(root, state)
    with pytest.raises(ValueError, match="replay"):
        profiles.inspect_instrument_job(root)


def test_new_instrument_cli_admits_without_generating(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from arspectwin.cli import app

    origin = _profile_request(tmp_path)
    result = CliRunner().invoke(
        app, ["simulate", "submit-m1-instrument-job", str(origin), str(tmp_path / "job")]
    )
    assert result.exit_code == 0, result.output
    assert profiles.inspect_instrument_job(tmp_path / "job")["status"] == "queued"
    assert not (tmp_path / "job/outputs").exists()
