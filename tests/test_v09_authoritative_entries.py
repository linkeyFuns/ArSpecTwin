"""Executable task bindings and compatible REST/CLI scientific calls."""

import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from arspectwin.cli import app as cli
from arspectwin.simulate.authoritative_entries import (
    AUTHORITATIVE_TASK_BY_ID,
    AUTHORITATIVE_TASK_ENTRIES,
    fit_synthetic_line,
)
from arspectwin.simulate.scientific_spec import build_preset_scientific_spec
from arspectwin.simulate.synthetic_line_fit import LineFitRequest
from backend import workbench_cli
from backend.diagnostics_engine import DiagnosticsEngineService
from backend.errors import SimulatorUnavailableError
from backend.main import app as web
from backend.virtual_lab import VirtualLabService
from backend.workbench_operations import WorkbenchOperation
from scripts.check_architecture_compliance import REQUIRED_BINDINGS


def _run_cli(
    command: str, argument: Path | str, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> dict:
    monkeypatch.setattr("sys.argv", ["backend.workbench_cli", command, str(argument)])
    workbench_cli.main()
    return json.loads(capsys.readouterr().out)


def _request_file(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "request.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_research_task_operations_are_executable_and_unambiguous() -> None:
    for task in AUTHORITATIVE_TASK_ENTRIES:
        names = {operation.__name__ for operation in task.operations}
        assert len(names) == len(task.operations) > 0
        for operation in task.operations:
            assert task.operation(operation.__name__) is operation
        with pytest.raises(KeyError, match="Unknown operation"):
            task.operation("nonexistent_scientific_task")


def test_workbench_cli_and_rest_dispatch_every_required_binding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = TestClient(web)
    presets = client.get("/api/scene-lab/virtual/presets").json()["builtin_presets"]
    instrument = next(entry for entry in presets if entry["config_id"] == "array-standard-v08")
    physics = {"species_mode": "n2_sps", "source_min_nm": 332.0, "source_max_nm": 383.0}
    spec_payload = build_preset_scientific_spec("n2_sps").model_dump(mode="json")
    species_spec_payload = build_preset_scientific_spec(
        "species_general_al_synthetic"
    ).model_dump(mode="json")
    run_id = "0123456789ab"
    inputs = {
        "synthesize-spec": {"scientific_spec": spec_payload},
        "synthesize": physics,
        "observe-spec": {"scientific_spec": spec_payload, "instrument": instrument},
        "observe": {"physics": physics, "instrument": instrument},
        "identify-lines": {"wavelength_nm": [749, 750, 751, 752, 753],
                           "intensity": [0, 2, 10, 2, 0]},
        "fit-line": {},
        "synthetic-study": {},
        "molecular-study": {},
        "species-recovery": {
            "scientific_spec": species_spec_payload,
            "species_id": "Al I",
            "true_excitation_temperature_eV": 0.8,
            "true_total_upper_column_density_m2": 1.0e15,
            "initial_excitation_temperature_eV": 0.8,
            "initial_total_upper_column_density_m2": 1.0e15,
        },
        "sweep": {"physics": physics, "parameter": "n2_rotational_temperature_K",
                  "values": [600, 700], "instruments": [instrument]},
        "replay": None,
        "sweep-replay": None,
        "coupled-cr-simulate": {},
        "coupled-cr-scan": {
            "mode": "steady", "axis": "electron_temperature_eV", "values": [2.0, 2.2],
        },
        "coupled-cr-sensitivity": {},
        "coupled-cr-joint": {},
        "coupled-cr-replay": None,
    }
    assert inputs.keys() == REQUIRED_BINDINGS.keys()

    class OperationCalled(RuntimeError):
        pass

    def stop_at_operation(operation: WorkbenchOperation, *_args: object, **_kwargs: object) -> None:
        raise OperationCalled(operation.command)

    monkeypatch.setattr(WorkbenchOperation, "__call__", stop_at_operation)
    for command, (_, route) in REQUIRED_BINDINGS.items():
        payload = inputs[command]
        with pytest.raises(OperationCalled) as rest_call:
            client.post(route.format(run_id=run_id), json=payload)
        assert str(rest_call.value) == command
        operand = run_id if payload is None else _request_file(tmp_path, payload)
        with pytest.raises(OperationCalled) as cli_call:
            workbench_cli.execute(command, operand)
        assert str(cli_call.value) == command


@pytest.mark.parametrize("payload", [{}, {"line_center_nm": 751.52, "max_evaluations": 1}])
def test_synthetic_fit_rest_and_cli_reuse_same_use_case(
    payload: dict[str, float], tmp_path: Path,
) -> None:
    case = AUTHORITATIVE_TASK_BY_ID["line_id_and_fit"]
    assert case.operation("fit_synthetic_line") is fit_synthetic_line
    expected = fit_synthetic_line(LineFitRequest.model_validate(payload)).model_dump(mode="json")
    response = TestClient(web).post("/api/diagnostics/fit-line", json=payload)
    assert response.status_code == 200, response.text
    assert response.json() == expected

    request_file = tmp_path / "line-fit.json"
    request_file.write_text(json.dumps(payload), encoding="utf-8")
    result = CliRunner().invoke(cli, ["simulate", "fit-synthetic-line", str(request_file)])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output) == expected


def test_common_sweep_matches_api_and_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    service = VirtualLabService(Path(__file__).resolve().parents[1], tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", service)
    monkeypatch.setattr("backend.routers.run.virtual_lab_service", service)
    monkeypatch.setattr(workbench_cli, "virtual_lab_service", service)
    client = TestClient(web)
    endpoint = "/api/scene-lab/virtual"
    presets = client.get(f"{endpoint}/presets").json()["builtin_presets"]
    config = next(entry for entry in presets if entry["config_id"] == "array-standard-v08")
    config.update(band_min_nm=334.0, band_max_nm=381.0)
    payload = {
        "physics": {"species_mode": "n2_sps", "source_min_nm": 332.0, "source_max_nm": 383.0},
        "parameter": "n2_rotational_temperature_K", "values": [600.0, 700.0],
        "instruments": [config, {**config, "config_id": "second-array", "n_channels": 128}],
    }
    response = client.post(f"{endpoint}/sweep", json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["physical_synthesis_count"] == 2
    assert result["total_observations"] == 4
    assert result["leakage_audit"]["passed"]
    assert result["experimental_validation"] is False
    for offset in (0, 2):
        assert result["records"][offset]["emergent_sha256"] == (
            result["records"][offset + 1]["emergent_sha256"]
        )
    assert _run_cli("sweep", _request_file(tmp_path, payload), monkeypatch, capsys) == result

    invalid = client.post(f"{endpoint}/sweep", json={**payload, "values": [600.0, 600.0]})
    assert invalid.status_code == 422

    archive = client.post(f"{endpoint}/sweep", json={**payload, "save_artifacts": True})
    assert archive.status_code == 200, archive.text
    saved = archive.json()
    run_id = saved["run_id"]
    manifest = client.get(saved["artifacts"]["manifest.json"])
    assert manifest.status_code == 200
    assert manifest.json()["dataset_sha256"] == saved["dataset_sha256"]
    arrays = client.get(saved["artifacts"]["dataset.npz"])
    assert arrays.status_code == 200
    with np.load(BytesIO(arrays.content), allow_pickle=False) as data:
        assert data["0_wavelength_m"].size == data["0_expected"].size == 256
        assert data["1_expected"].size == 128

    cold = VirtualLabService(service.source_root, service.runs_root)
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", cold)
    monkeypatch.setattr("backend.routers.run.virtual_lab_service", cold)
    monkeypatch.setattr(workbench_cli, "virtual_lab_service", cold)
    recent = client.get("/api/run/workbench-index").json()["runs"]
    assert any(entry["run_id"] == run_id and entry["kind"] == "sweep" for entry in recent)
    replay = client.post(f"{endpoint}/sweeps/{run_id}/replay")
    assert replay.status_code == 200, replay.text
    assert replay.json()["replay_matched"] is True
    assert _run_cli("sweep-replay", run_id, monkeypatch, capsys) == replay.json()

    damaged = service.runs_root / "virtual_sweeps" / run_id / "dataset.npz"
    single_array = BytesIO()
    np.save(single_array, np.arange(4.0))
    invalid_member = BytesIO()
    with ZipFile(invalid_member, "w") as archive_file:
        archive_file.writestr("0_expected", b"not a numerical array")
    encrypted_member = bytearray(invalid_member.getvalue())
    # Bit zero marks an encrypted member in the local and central ZIP headers.
    encrypted_member[6] |= 1
    central_header = encrypted_member.index(b"PK\x01\x02")
    encrypted_member[central_header + 8] |= 1
    corrupt_payloads = (
        b"", b"not an archive", single_array.getvalue(), invalid_member.getvalue(),
        bytes(encrypted_member),
    )
    for payload_bytes in corrupt_payloads:
        damaged.write_bytes(payload_bytes)
        assert client.get(saved["artifacts"]["dataset.npz"]).status_code == 409
        assert client.post(f"{endpoint}/sweeps/{run_id}/replay").status_code == 409
        with pytest.raises(SimulatorUnavailableError, match="归档完整性"):
            workbench_cli.execute("sweep-replay", run_id)


def test_cli_and_rest_share_source_observation_and_archive_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    root = Path(__file__).resolve().parents[1]
    http_lab = VirtualLabService(root, tmp_path / "runs")
    cli_lab = VirtualLabService(root, tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", http_lab)
    monkeypatch.setattr(workbench_cli, "virtual_lab_service", cli_lab)
    client = TestClient(web)
    endpoint = "/api/scene-lab/virtual"
    physics = {"species_mode": "n2_sps", "source_min_nm": 332.0, "source_max_nm": 383.0}

    response = client.post(f"{endpoint}/synthesize", json=physics)
    assert response.status_code == 200, response.text
    source = response.json()
    cli_source = _run_cli("synthesize", _request_file(tmp_path, physics), monkeypatch, capsys)
    assert cli_source.pop("physics_cache_id") != source.pop("physics_cache_id")
    assert cli_source == source

    config = next(
        config for config in client.get(f"{endpoint}/presets").json()["builtin_presets"]
        if config["config_id"] == "array-standard-v08"
    )
    config.update(band_min_nm=334.0, band_max_nm=381.0)
    observation = {"physics": physics, "instrument": config, "random_seed": 7}
    response = client.post(f"{endpoint}/observe", json={**observation, "save_artifacts": True})
    assert response.status_code == 200, response.text
    recorded = response.json()
    cli_observation = _run_cli(
        "observe", _request_file(tmp_path, observation), monkeypatch, capsys,
    )
    for key in (
        "spectrum_sha256", "observation_sha256", "five_part_identity",
        "observation_axis_nm", "expected_observation", "sampled_observation",
    ):
        assert cli_observation[key] == recorded[key]

    run_id = recorded["run_id"]
    response = client.post(f"{endpoint}/runs/{run_id}/replay")
    assert response.status_code == 200, response.text
    http_replay = response.json()
    cli_replay = _run_cli("replay", run_id, monkeypatch, capsys)
    assert cli_replay.pop("replayed_physics_cache_id") != (
        http_replay.pop("replayed_physics_cache_id")
    )
    assert cli_replay == http_replay
    assert cli_replay["replay_matched"] is True

    archive_request = _request_file(tmp_path, {**physics, "save_artifacts": True})
    archived_source = _run_cli("synthesize", archive_request, monkeypatch, capsys)
    # A service with an empty process cache still finds both persisted runs.
    cold_lab = VirtualLabService(root, tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", cold_lab)
    monkeypatch.setattr("backend.routers.run.virtual_lab_service", cold_lab)
    indexed = client.get("/api/run/workbench-index")
    assert indexed.status_code == 200, indexed.text
    rows = {row["run_id"]: row for row in indexed.json()["runs"]}
    assert rows[archived_source["run_id"]]["kind"] == "source"
    assert rows[run_id]["kind"] == "observation"
    assert client.get(rows[run_id]["artifacts"]["result.json"]).status_code == 200


@pytest.mark.local_raw_data
def test_cli_and_rest_share_eedf_population_solver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    spec = build_preset_scientific_spec("m2_eedf")
    payload = {"scientific_spec": spec.model_dump(mode="json")}
    response = TestClient(web).post("/api/scene-lab/virtual/spec/synthesize", json=payload)
    assert response.status_code == 200, response.text
    http_data = response.json()
    cli_data = _run_cli("synthesize-spec", _request_file(tmp_path, payload), monkeypatch, capsys)
    assert http_data["spectrum_sha256"] == cli_data["spectrum_sha256"]
    assert http_data["kinetics_diagnostics"] == cli_data["kinetics_diagnostics"]
    assert http_data["review_status"] == "unreviewed"
    assert http_data["kinetics_diagnostics"]["state_count"] == 15


@pytest.mark.local_raw_data
def test_cli_and_rest_share_line_identification_and_inversion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    service = DiagnosticsEngineService(runs_root=tmp_path / "diagnostics")
    monkeypatch.setattr("backend.routers.diagnostics.service", service)
    monkeypatch.setattr(workbench_cli, "diagnostics", service)
    client = TestClient(web)
    axis = np.linspace(749.5, 752.0, 501)
    counts = 5.0 + 120.0 * np.exp(-0.5 * ((axis - 750.593) / 0.03) ** 2)
    identification = {"wavelength_nm": axis.tolist(), "intensity": counts.tolist()}
    response = client.post("/api/diagnostics/identify-lines", json=identification)
    assert response.status_code == 200, response.text
    cli_identification = _run_cli(
        "identify-lines", _request_file(tmp_path, identification), monkeypatch, capsys,
    )
    assert cli_identification == response.json()

    study = {
        "wavelength_min_nm": 745.0, "wavelength_max_nm": 820.0, "pixel_count": 160,
        "include_noise": False, "include_experiment_design": True, "max_evaluations": 140,
    }
    response = client.post("/api/diagnostics/synthetic-study", json=study)
    assert response.status_code == 200, response.text
    http_study = response.json()
    cli_study = _run_cli("synthetic-study", _request_file(tmp_path, study), monkeypatch, capsys)
    assert cli_study["status"] == "converged"
    cli_run_id = cli_study.pop("run_id")
    http_run_id = http_study.pop("run_id")
    assert cli_run_id != http_run_id
    assert cli_study.pop("artifacts").keys() == http_study.pop("artifacts").keys()
    for run_id, study_result in ((cli_run_id, cli_study), (http_run_id, http_study)):
        # The original digest binds its own diagnostic problem and observation IDs.
        manifest = service.artifact(run_id, "manifest.json")
        archived = json.loads(manifest.read_bytes())
        assert study_result.pop("replay_digest") == archived["replay_digest"]
    assert cli_study == http_study


@pytest.mark.parametrize(("command", "payload"), [
    ("identify-lines", {"wavelength_nm": [749, 750, 751, 752, 753], "intensity": [0, 2, 10, 2, 0]}),
    ("synthetic-study", {}),
])
def test_cli_and_rest_share_diagnostics_missing_data_gate(
    command: str, payload: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = DiagnosticsEngineService(source_root=tmp_path, runs_root=tmp_path / "runs")
    monkeypatch.setattr("backend.routers.diagnostics.service", service)
    monkeypatch.setattr(workbench_cli, "diagnostics", service)
    response = TestClient(web).post(f"/api/diagnostics/{command}", json=payload)
    assert response.status_code == 409, response.text
    with pytest.raises(SimulatorUnavailableError) as blocked:
        workbench_cli.execute(command, _request_file(tmp_path, payload))
    assert str(blocked.value) == response.json()["detail"]
