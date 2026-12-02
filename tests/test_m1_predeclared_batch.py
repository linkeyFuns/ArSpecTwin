"""Predeclared batch admission; structural/algebraic fixtures are not physical data."""

import copy
import json
from pathlib import Path

import pytest

from arspectwin.simulate import m1_predeclared_batch as batch
from arspectwin.simulate import m1_shared_design as shared

REPO = Path(__file__).resolve().parents[1]
CONFIG = REPO / "configs/simulate/ar_i_m1_followup_batch_v0.1.0.yaml"


@pytest.mark.local_reports
def test_actual_plan_is_read_only_new_groups_and_zero_optimizer(tmp_path, monkeypatch):
    monkeypatch.setattr(shared, "run_shared_design", lambda *a, **k: pytest.fail("plan ran CPU"))
    plan = batch.plan_batch(CONFIG, tmp_path / "new")
    assert not (tmp_path / "new").exists()
    assert plan["budget"] == dict(
        case_evaluations=15,
        coarse_fine_propagations=30,
        noise_draws=15,
        optimizer_attempts=0,
        prepared_task_slots=3,
        future_fit_arm_slots=6,
        future_optimizer_attempt_ceiling=18,
    )
    assert plan["cross_batch"]["prior_group_count"] == 21
    assert plan["cross_batch"]["new_unique_group_count"] == 4
    assert plan["cross_batch"]["union_group_count"] == 25
    assert len(plan["selections"]) == 3
    assert len({s["source_physical_group"] for s in plan["selections"]}) == 1
    assert all(s["split"] == "validation" for s in plan["selections"])


def test_overlap_except_reference_rejected():
    new = dict(
        source_context_id="same",
        joint_design=dict(
            parameter_order=["x"],
            parameter_units=["K"],
            config=dict(parameter_ranges=[], design_method="sobol", grid_relative_tolerance=0.001),
        ),
        profiles=[dict(profile_id="p", instrument={})],
        case_design=[
            dict(case_id="reference", source_physical_group="ref", split="train"),
            dict(case_id="new", source_physical_group="new", split="validation"),
        ],
    )
    previous = copy.deepcopy(new)
    with pytest.raises(ValueError, match="overlap"):
        batch.compare_prior_designs(new, [previous])


@pytest.mark.parametrize(
    "field", ["maximum_case_evaluations", "maximum_coarse_fine_propagations", "maximum_noise_draws"]
)
@pytest.mark.local_reports
def test_budget_rejected_before_prepare(tmp_path, monkeypatch, field):
    import yaml

    config = yaml.safe_load(CONFIG.read_bytes())
    config["shared_design_config"] = str(CONFIG.parent / config["shared_design_config"])
    config["prior_shared_design_directories"] = [
        str((CONFIG.parent / p).resolve()) for p in config["prior_shared_design_directories"]
    ]
    for row in config["request_presets"]:
        row["request_preset"] = str((CONFIG.parent / row["request_preset"]).resolve())
    config[field] = 0
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    monkeypatch.setattr(
        shared, "prepare_shared_design", lambda *a: pytest.fail("budget wrote jobs")
    )
    with pytest.raises(ValueError, match="budget"):
        batch.prepare_batch(path, tmp_path / "new")
    assert not (tmp_path / "new").exists()


@pytest.mark.local_reports
def test_prepare_then_source_drift_blocks_cpu_and_preserves_prepared_state(tmp_path, monkeypatch):
    # An extra immutable binding allows drift injection without changing repo resources.
    marker = tmp_path / "source.txt"
    marker.write_text("software-only", encoding="utf-8")
    original = batch.plan_batch

    def plan(*args):
        value = original(*args)
        value["source_bindings"].append(batch.binding(marker, "fixture_marker"))
        return value

    monkeypatch.setattr(batch, "plan_batch", plan)
    root = batch.prepare_batch(CONFIG, tmp_path / "batch")
    assert batch.inspect_batch(root)["status"] == "prepared"
    marker.write_text("changed", encoding="utf-8")
    monkeypatch.setattr(shared, "run_shared_design", lambda *a, **k: pytest.fail("drift ran CPU"))
    with pytest.raises(ValueError, match="source hash mismatch"):
        batch.run_batch(root)
    assert not (root / batch.CLAIM).exists()
    assert json.loads((root / batch.STATE).read_bytes())["status"] == "prepared"


def test_existing_destination_refused(tmp_path):
    with pytest.raises(FileExistsError):
        batch.prepare_batch(CONFIG, tmp_path)


@pytest.mark.parametrize("failed_profile", [None, "resolution-2048"])
@pytest.mark.local_reports
def test_run_orchestrates_all_slots_without_fitting_and_will_not_repeat(
    tmp_path, monkeypatch, failed_profile
):
    # Structural stubs: no CPU evaluator, physical counts, noise or optimizer here.
    root = batch.prepare_batch(CONFIG, tmp_path / "batch")
    monkeypatch.setattr(
        shared,
        "run_shared_design",
        lambda *a, **k: dict(
            status="completed",
            result=dict(completed_job_case_evaluation_count=15, completed_job_noise_draw_count=15),
        ),
    )

    def export(_dataset, _partitions, directory, **kwargs):
        if kwargs["profile_id"] == failed_profile:
            raise ValueError("injected structural export failure")
        Path(directory).mkdir(parents=True)
        return Path(directory)

    def submit(_request, destination):
        destination.mkdir(parents=True)
        (destination / batch.tasks.SPEC).write_text("{}", encoding="utf-8")

    monkeypatch.setattr(batch.adapter, "export_native_observation", export)
    monkeypatch.setattr(batch.tasks, "submit_observation_task", submit)
    monkeypatch.setattr(batch.tasks, "inspect_observation_task", lambda _: dict(status="submitted"))
    monkeypatch.setattr(batch.tasks, "run_observation_task", lambda *a, **k: pytest.fail("ran fit"))
    monkeypatch.setattr(batch, "draw_native_overview", lambda *_: None)
    state = batch.run_batch(root)
    assert state["status"] == ("completed_with_failures" if failed_profile else "completed")
    assert state["result"]["prepared_task_count"] == (2 if failed_profile else 3)
    queue = json.loads((root / batch.QUEUE).read_bytes())
    assert len(queue["records"]) == 3
    assert queue["new_fit_count"] == 0
    if failed_profile:
        failed = next(r for r in queue["records"] if r["profile_id"] == failed_profile)
        assert failed["status"] == "preparation_failed"
        assert failed["error"]["message"] == "injected structural export failure"
    assert batch.inspect_batch(root) == state
    # Future task outputs belong to the task's validator, not the batch snapshot.
    task_dir = next((root / "tasks").iterdir())
    (task_dir / "future-result.json").write_text("{}", encoding="utf-8")
    assert batch.inspect_batch(root) == state
    with pytest.raises(ValueError, match="prepared"):
        batch.run_batch(root)


@pytest.mark.local_reports
def test_cpu_failure_preserves_entire_declared_task_queue(tmp_path, monkeypatch):
    root = batch.prepare_batch(CONFIG, tmp_path / "batch")

    def fail(*args, **kwargs):
        raise ValueError("injected structural CPU failure")

    monkeypatch.setattr(shared, "run_shared_design", fail)
    with pytest.raises(ValueError, match="injected"):
        batch.run_batch(root)
    state = batch.inspect_batch(root)
    assert state["status"] == "failed" and state["error"]
    rows = json.loads((root / batch.QUEUE).read_bytes())["records"]
    assert len(rows) == 3
    assert all(r["status"] == "not_prepared_due_to_batch_failure" for r in rows)


@pytest.mark.local_reports
def test_exclusive_runner_claim_blocks_before_cpu(tmp_path, monkeypatch):
    root = batch.prepare_batch(CONFIG, tmp_path / "batch")
    (root / batch.CLAIM).write_text("claimed", encoding="utf-8")
    monkeypatch.setattr(shared, "run_shared_design", lambda *a, **k: pytest.fail("claim ran CPU"))
    with pytest.raises(FileExistsError):
        batch.run_batch(root)
