"""Shared-design orchestration tests; algebraic fixtures are not physical data."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_m1_joint_design import _config
from test_m1_simulation_job import _request
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.datasets import m1_instrument as native
from arspectwin.instrument import GeneralSpectrometerModel
from arspectwin.simulate import m1_instrument_job as jobs
from arspectwin.simulate import m1_operating_sweep as cpu
from arspectwin.simulate import m1_shared_design as shared
from arspectwin.simulate import m1_simulation_job as durable
from workflows.report_shared_instrument_design import report

BASE = [1.5, 1e10, 2e-11, 3e4, 0.0, 0.2]
INSTRUMENTS = Path(__file__).parents[1] / "configs/instruments"


def _fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    request = _request(tmp_path)
    parent = tmp_path / "software-fixture-parent" / "m1-simulation-demo.manifest.json"
    payload = json.loads(parent.read_text("utf-8"))
    payload["case_records"] = [dict(case_id="control", status="ready", truth_physical=BASE)]
    parent.write_text(json.dumps(payload), encoding="utf-8")
    joint = _config(
        sample_count=4,
        train_count=2,
        validation_count=1,
        test_count=1,
        noisy_replicates=1,
        source_demo_directory=str(parent.parent),
        plot_wavelength_bounds_m=[650e-9, 950e-9],
        focus_wavelength_bounds_m=[749.5e-9, 752.5e-9],
    )
    (tmp_path / "joint.json").write_text(joint.model_dump_json(), encoding="utf-8")
    profiles = [
        dict(
            profile_id="sampling-4096",
            instrument_config=str(
                INSTRUMENTS / "generic_silicon_oes_ilsf_0p10nm_4096px_v0.1.0.yaml"
            ),
        ),
        dict(
            profile_id="resolution-2048",
            instrument_config=str(INSTRUMENTS / "generic_silicon_oes_ilsf_0p25nm_v0.1.0.yaml"),
        ),
    ]
    config = tmp_path / "shared.yaml"
    config.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                plan_id="software-shared-fixture",
                joint_design_config="joint.json",
                instrument_profiles=profiles,
                minimum_usable_pixels=32,
            )
        ),
        encoding="utf-8",
    )
    # Deliberately no atomic snapshot in this structural fixture.
    monkeypatch.setattr(native, "_source_context", lambda spec: "software-fixture-context")
    request.unlink()  # Only this disposable fixture request, not repository/user data.
    return config


def _backend(monkeypatch: pytest.MonkeyPatch, *, failed_profile: str | None = None) -> None:
    def build(root: Path) -> cpu.BuiltM1OperatingSweep:
        request = jobs.load_request(root)
        if request.profile_id == failed_profile:
            raise ValueError("injected software-only instrument failure")
        loaded = jobs._instrument(request)

        def evaluate(
            physical: list[float], model: GeneralSpectrometerModel
        ) -> tuple[np.ndarray, np.ndarray]:
            counts = np.full(model.pixel_centers_m.size, 40.0 * physical[0] * model.exposure_s)
            return counts.copy(), counts.copy()

        result = cpu.run_m1_operating_sweep(request.operating_sweep, BASE, loaded.model, evaluate)
        result.payload.update(
            source_records=[
                dict(
                    role="operating_config",
                    path=str(root / "operating.config.json"),
                    sha256=file_sha256(root / "operating.config.json"),
                )
            ],
            instrument_profile=jobs.instrument_metadata(request.profile_id, loaded),
        )
        return result

    monkeypatch.setattr(jobs, "build_instrument_sweep", build)


def test_prepare_freezes_shared_si_groups_partitions_without_cpu(tmp_path, monkeypatch):
    config = _fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(jobs, "build_instrument_sweep", lambda root: pytest.fail("prepare ran CPU"))
    root = shared.prepare_shared_design(config, tmp_path / "plan")
    plan = durable._read(root / shared.MANIFEST)
    assert shared.validate_shared_design(root)["status"] == "prepared"
    assert plan["planned_case_count"] == 10 and plan["planned_sample_count"] == 20
    assert len(plan["case_design"]) == 5
    assert np.all(np.ptp(plan["joint_design"]["values_SI"], axis=0) > 0)
    requests = [jobs.load_request(root / row["job_directory"]) for row in plan["profiles"]]
    for left, right in zip(
        requests[0].operating_sweep.scenarios, requests[1].operating_sweep.scenarios, strict=True
    ):
        assert cpu._physical(BASE, left) == cpu._physical(BASE, right)
    assert len({r.operating_sweep.random_seed for r in requests}) == 2
    assert not (root / "dataset").exists()
    with pytest.raises(FileExistsError):
        shared.prepare_shared_design(config, root)


@pytest.mark.parametrize("failed", [False, True])
def test_run_preserves_slots_native_grids_and_frozen_partitions(tmp_path, monkeypatch, failed):
    config = _fixture(tmp_path, monkeypatch)
    _backend(monkeypatch, failed_profile="resolution-2048" if failed else None)
    root = shared.prepare_shared_design(config, tmp_path / "plan")
    state = shared.run_shared_design(root)
    assert state["status"] == ("completed_with_failures" if failed else "completed")
    assert state["result"]["sample_count"] == 20
    assert state["result"]["physical_group_count"] == 5
    dataset = native.load_instrument_dataset(root / "dataset")
    assert dataset.view("sampling-4096").raw_counts.shape == (10, 4096)
    assert dataset.view("resolution-2048").raw_counts.shape == (10, 2048)
    partition = durable._read(root / shared.PARTITIONS)
    native.check_group_partitions(
        dataset.payload["sample_records"],
        {r["sample_index"]: r["split"] for r in partition["rows"]},
    )
    assert all(r["split"] == "development" for r in dataset.payload["sample_records"])
    assert not dataset.payload["evaluation_ready"]
    assert dataset.payload["constant_target_names"] == []
    if failed:
        view = dataset.view("resolution-2048")
        assert np.isnan(view.raw_counts).all() and not view.feature_mask.any()
        assert state["result"]["eligible_row_count"] == 5
    else:
        assert state["result"]["eligible_row_count"] == 10
    monkeypatch.setattr(jobs, "build_instrument_sweep", lambda root: pytest.fail("replay ran CPU"))
    assert shared.validate_shared_design(root) == state
    with pytest.raises(ValueError, match="prepared"):
        shared.run_shared_design(root)


@pytest.mark.parametrize("target", ["config", "request", "manifest"])
def test_drift_blocks_before_cpu(tmp_path, monkeypatch, target):
    config = _fixture(tmp_path, monkeypatch)
    root = shared.prepare_shared_design(config, tmp_path / "plan")
    path = {
        "config": config,
        "request": root / "requests/sampling-4096.json",
        "manifest": root / shared.MANIFEST,
    }[target]
    path.write_bytes(path.read_bytes() + b"\n ")
    monkeypatch.setattr(jobs, "build_instrument_sweep", lambda root: pytest.fail("drift ran CPU"))
    with pytest.raises(ValueError, match="hash|replay"):
        shared.run_shared_design(root)
    assert not (root / shared.CLAIM).exists()


def test_exclusive_claim_and_interruption_keep_remaining_jobs(tmp_path, monkeypatch):
    config = _fixture(tmp_path, monkeypatch)
    root = shared.prepare_shared_design(config, tmp_path / "plan")
    claim = root / shared.CLAIM
    claim.write_bytes(b"existing claim")
    with pytest.raises(FileExistsError):
        shared.run_shared_design(root)
    claim.unlink()  # Disposable software fixture only.

    def interrupted(root):
        raise KeyboardInterrupt("software-fixture interruption")

    monkeypatch.setattr(jobs, "run_instrument_job", interrupted)
    with pytest.raises(KeyboardInterrupt):
        shared.run_shared_design(root)
    state = shared.inspect_shared_design(root)
    assert state["status"] == "failed" and state["error"]["type"] == "KeyboardInterrupt"
    assert all(r["status"] == "queued" for r in state["jobs"])
    with pytest.raises(ValueError, match="prepared"):
        shared.run_shared_design(root)


def test_duplicate_profiles_and_source_destination_overlap_rejected(tmp_path, monkeypatch):
    config = _fixture(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="overlap"):
        shared.prepare_shared_design(config, tmp_path / "software-fixture-parent/unsafe")
    payload = yaml.safe_load(config.read_bytes())
    payload["instrument_profiles"] *= 2
    config.write_text(yaml.safe_dump(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="unique"):
        shared.prepare_shared_design(config, tmp_path / "plan")
    assert not (tmp_path / "plan").exists()


def test_cli_prepare_run_validate(tmp_path, monkeypatch):
    config = _fixture(tmp_path, monkeypatch)
    _backend(monkeypatch)
    root = tmp_path / "plan"
    runner = CliRunner()
    for args in (
        ["prepare-m1-shared-design", str(root), str(config)],
        ["run-m1-shared-design", str(root)],
        ["validate-m1-shared-design", str(root)],
    ):
        result = runner.invoke(app, ["simulate", *args])
        assert result.exit_code == 0, result.output


def test_profile_seed_order_and_nonreference_exposure_are_independent(tmp_path, monkeypatch):
    config = _fixture(tmp_path, monkeypatch)
    payload = yaml.safe_load(config.read_bytes())
    local = tmp_path / "instrument.yaml"
    instrument = yaml.safe_load(
        Path(payload["instrument_profiles"][1]["instrument_config"]).read_bytes()
    )
    instrument["exposure_s"] = 0.2  # Explicit software-only detector assumption.
    local.write_text(yaml.safe_dump(instrument), encoding="utf-8")
    payload["instrument_profiles"][1]["instrument_config"] = str(local)
    config.write_text(yaml.safe_dump(payload), encoding="utf-8")
    left, _ = shared._assemble(config, tmp_path / "left")
    payload["instrument_profiles"].reverse()
    config.write_text(yaml.safe_dump(payload), encoding="utf-8")
    right, _ = shared._assemble(config, tmp_path / "right")
    assert left["case_design"] == right["case_design"]
    a, b = ({r["profile_id"]: r for r in plan["profiles"]} for plan in (left, right))
    for profile in a:
        assert a[profile]["noise_seed"] == b[profile]["noise_seed"]
        assert a[profile]["cases"] == b[profile]["cases"]
    assert a["sampling-4096"]["cases"][0]["exposure_s"] == 0.1
    assert a["resolution-2048"]["cases"][0]["exposure_s"] == 0.2
    np.testing.assert_allclose(
        [r["exposure_s"] for r in a["sampling-4096"]["cases"][1:]],
        [r["exposure_s"] for r in a["resolution-2048"]["cases"][1:]],
        rtol=shared.TRUTH_RELATIVE_TOLERANCE,
        atol=0,
    )


def test_export_failure_preserves_completed_jobs_and_planned_inventory(tmp_path, monkeypatch):
    config = _fixture(tmp_path, monkeypatch)
    _backend(monkeypatch)
    root = shared.prepare_shared_design(config, tmp_path / "plan")

    def failure(*args):
        raise OSError("injected software-fixture export failure")

    monkeypatch.setattr(native, "export_instrument_dataset", failure)
    state = shared.run_shared_design(root)
    assert state["status"] == "failed" and state["error"]["type"] == "OSError"
    assert all(r["status"] == "completed" for r in state["jobs"])
    assert durable._read(root / shared.MANIFEST)["planned_sample_count"] == 20
    assert shared.inspect_shared_design(root) == state


def test_terminal_artifact_drift_rejected(tmp_path, monkeypatch):
    config = _fixture(tmp_path, monkeypatch)
    _backend(monkeypatch)
    root = shared.prepare_shared_design(config, tmp_path / "plan")
    shared.run_shared_design(root)
    (root / shared.PARTITIONS).write_bytes(b"{}")
    with pytest.raises(ValueError, match="inventory"):
        shared.validate_shared_design(root)


def test_report_reads_saved_arrays_without_generation_or_mutating_plan(tmp_path, monkeypatch):
    config = _fixture(tmp_path, monkeypatch)
    _backend(monkeypatch)
    root = shared.prepare_shared_design(config, tmp_path / "plan")
    before = shared.run_shared_design(root)
    monkeypatch.setattr(jobs, "build_instrument_sweep", lambda root: pytest.fail("report ran CPU"))
    destination = tmp_path / "figures"
    result = report(root, destination)
    assert len(result["output_hashes"]) == 3
    assert result["new_cpu_propagation_count"] == result["new_noise_draw_count"] == 0
    assert shared.inspect_shared_design(root) == before
    with pytest.raises(FileExistsError):
        report(root, destination)
    with pytest.raises(ValueError, match="overlap"):
        report(root, root / "unsafe")
