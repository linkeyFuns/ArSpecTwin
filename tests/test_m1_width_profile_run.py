"""Durability/budget tests with mocked software metadata, not physical inputs."""


import pytest
import yaml

from arspectwin.identifiability import m1_width_profile_run as run
from arspectwin.learn.m1_frozen_predictor import read_json


@pytest.fixture
def setup(tmp_path, monkeypatch):
    source = tmp_path / "saved-software-task"
    source.mkdir()
    marker = source / "software-status.txt"
    marker.write_text("completed software fixture", encoding="utf-8")
    payload = dict(
        schema_version="1.0.0",
        study_id="software-profile",
        task_directory=str(source),
        widths_m=[1.0, 2.0, 4.0],
        max_nfev=20,
        max_forward_calls_per_attempt=64,
    )
    config = tmp_path / "profile.yaml"
    config.write_text(yaml.safe_dump(payload), encoding="utf-8")
    metadata = dict(
        spec=dict(
            source_bindings=[],
            request=dict(
                lower_parameters_SI=[1, 1, 1, 1, -0.2, -0.3],
                upper_parameters_SI=[4, 4, 4, 4, 0.2, 0.3],
            ),
        ),
        records=[
            dict(
                observation_index=0,
                observation_id="software-ready",
                arm="joint_shapes",
                status="converged",
                estimated_physical=[2, 2, 2, 2, 0, 0],
            ),
            dict(
                observation_index=1,
                observation_id="software-blocked",
                arm="joint_shapes",
                status="source_blocked",
                estimated_physical=None,
                error_message="software excluded",
            ),
        ],
        admission=dict(
            status="admitted", relative_l2_tolerance=1e-3, active_max_relative_tolerance=7e-3
        ),
    )
    monkeypatch.setattr(run, "source_metadata", lambda _: metadata)
    return config, source, marker, tmp_path / "study"


def test_prepare_freezes_all_slots_and_exact_budget_without_execution(setup):
    config, _, _, output = setup
    run.prepare_study(config, output)
    value = read_json(output / run.INPUTS)
    assert len(value["slots"]) == 4
    assert value["budget"]["profile_point_slots"] == 12
    assert value["budget"]["optimizer_attempts_upper_bound"] == 12
    assert value["budget"]["native_forward_calls_upper_bound"] == 2 + 6 + 12 * 64
    assert read_json(output / run.STATE)["status"] == "prepared"
    assert not (output / run.CLAIM).exists()


def test_run_failure_preserves_every_slot_and_refuses_resume(setup, monkeypatch):
    config, _, _, output = setup
    run.prepare_study(config, output)

    def failed(*args):
        raise ArithmeticError("software execution failure")

    monkeypatch.setattr(run, "execute_saved", failed)
    with pytest.raises(ArithmeticError):
        run.run_study(output)
    assert read_json(output / run.STATE)["status"] == "failed"
    result = read_json(output / run.RESULT)
    assert len(result["slots"]) == 4
    assert sum(len(r["points"]) for r in result["slots"]) == 12
    assert all(r["status"] == "study_failed" for r in result["slots"])
    with pytest.raises(ValueError, match="once"):
        run.run_study(output)


def test_source_drift_is_recorded_before_any_numerical_execution(setup, monkeypatch):
    config, _, marker, output = setup
    run.prepare_study(config, output)
    marker.write_text("source drift", encoding="utf-8")
    monkeypatch.setattr(
        run, "execute_saved", lambda *args: pytest.fail("science before source check")
    )
    with pytest.raises(ValueError, match="hash"):
        run.run_study(output)
    assert read_json(output / run.STATE)["status"] == "failed"
    assert read_json(output / run.STATE)["native_forward_calls"] == 0


def test_no_overwrite_or_output_inside_original_task(setup):
    config, source, _, output = setup
    with pytest.raises(ValueError):
        run.prepare_study(config, source / "new")
    run.prepare_study(config, output)
    with pytest.raises(FileExistsError):
        run.prepare_study(config, output)


@pytest.mark.parametrize("change", [dict(resume=True), dict(widths_m=[1, 1, 2]), dict(max_nfev=0)])
def test_strict_config_rejects_unknown_resume_and_bad_budget(setup, change):
    config, _, _, output = setup
    data = yaml.safe_load(config.read_text("utf-8"))
    data.update(change)
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError):
        run.prepare_study(config, output)


def test_manifest_or_state_tampering_blocks_inspection(setup):
    config, _, _, output = setup
    run.prepare_study(config, output)
    (output / run.INPUTS).write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        run.inspect_study(output)
