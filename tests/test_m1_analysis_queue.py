"""Queue software contracts; fixture labels are not plasma or calibration data."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.identifiability import m1_analysis_queue as queue


def _config(tmp_path, groups=None, budget=None):
    path = tmp_path / "queue.yaml"
    path.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                queue_id="software-queue",
                groups=groups
                or [
                    dict(alias="a", saved_bundle_directory="old-a"),
                    dict(alias="b", saved_paths_directory="old-b"),
                ],
                budget=budget
                or dict(
                    maximum_new_cpu_propagations=0,
                    maximum_new_optimizer_attempts=0,
                    maximum_analysis_prediction_evaluations=0,
                ),
                execution_policy="sequential_continue_independent_no_retry",
            )
        ),
        encoding="utf-8",
    )
    return path


def _fixture(tmp_path, monkeypatch, *, new=False):
    groups = [
        dict(alias="a", pipeline_config="pipeline-a.yaml")
        if new
        else dict(alias="a", saved_bundle_directory="old-a"),
        dict(alias="b", saved_paths_directory="old-b"),
    ]
    config = _config(
        tmp_path,
        groups,
        dict(
            maximum_new_cpu_propagations=30,
            maximum_new_optimizer_attempts=18,
            maximum_analysis_prediction_evaluations=174,
        ),
    )
    entries = []
    for alias in ("a", "b"):
        source = tmp_path / ("input-" + alias + ".txt")
        source.write_text("software fixture", encoding="utf-8")
        entries.append(
            dict(
                alias=alias,
                mode="pipeline" if new and alias == "a" else "saved",
                source_directory=str(tmp_path / ("old-" + alias)),
                pipeline_config=str(source) if new else None,
                source_physical_group="software-group-" + alias,
                source_split="validation",
                contracts=[
                    dict(profile_id="software-profile", arm=a)
                    for a in ("joint_shapes", "fixed_shapes")
                ],
                source_bindings=[
                    dict(path=str(source), sha256=file_sha256(source), role="fixture")
                ],
                reservation=dict(
                    new_cpu_propagation_count=10,
                    new_optimizer_attempt_count=6,
                    analysis_prediction_evaluation_count=58,
                )
                if new and alias == "a"
                else queue.zero_counts(),
            )
        )
    plan = dict(
        config=queue.QueueConfig.model_validate(yaml.safe_load(config.read_bytes())).model_dump(
            mode="json"
        ),
        config_path=str(config),
        groups=entries,
        source_bindings=[dict(path=str(config), sha256=file_sha256(config), role="fixture_config")]
        + [r for e in entries for r in e["source_bindings"]],
        protected_directories=[e["source_directory"] for e in entries],
        reservation={k: sum(e["reservation"][k] for e in entries) for k in queue.COUNT_KEYS},
    )
    events = []
    monkeypatch.setattr(queue, "prepare_queue", lambda _: plan)

    def execute(path, directory):
        events.append("run")
        Path(directory).mkdir(parents=True)
        (Path(directory) / "result.txt").write_text("software result", encoding="utf-8")
        return Path(directory)

    def read(entry, directory=None):
        events.append("read:" + entry["alias"])
        slots = [
            dict(
                profile_id="software-profile",
                arm=a,
                fit_status="converged",
                sensitivity_status="accepted",
                path_status="completed",
                point_status_counts=dict(computed=2, baseline_reused=1, infeasible=2),
                point_count=5,
                linearity_status_counts=dict(within_declared_limit=2, not_assessed=1),
            )
            for a in ("joint_shapes", "fixed_shapes")
        ]
        return dict(
            status="completed",
            slots=slots,
            stages=[dict(name="finite_paths", status="completed", duration_s=1.0)],
            source_physical_group=entry["source_physical_group"],
            source_split="validation",
            counts=dict(
                new_cpu_propagation_count=10,
                new_optimizer_attempt_count=6,
                analysis_prediction_evaluation_count=10,
                new_noise_draw_count=0,
                counts_complete=True,
            ),
            links=[],
            source_bindings=[],
        )

    monkeypatch.setattr(queue.flow, "run_analysis_pipeline", execute)
    monkeypatch.setattr(queue, "read_group", read)
    return config, events, plan


def test_saved_groups_aggregate_without_charging_history(tmp_path, monkeypatch):
    config, events, _ = _fixture(tmp_path, monkeypatch)
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    state = queue.verify_analysis_queue(root)
    assert state["status"] == "completed" and events == ["read:a", "read:b"]
    assert all(state["counts"][k] == 0 for k in queue.COUNT_KEYS)
    assert state["coverage"]["physical_group_count"] == 2
    assert state["coverage"]["point_count"] == 20 and len(state["slots"]) == 4
    assert (root / "coverage.csv").is_file()
    assert (root / "groups/a/overview.zh.md").is_file()


def test_new_pipeline_executes_once_and_counts_only_new_work(tmp_path, monkeypatch):
    config, events, _ = _fixture(tmp_path, monkeypatch, new=True)
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    state = queue.verify_analysis_queue(root)
    assert events == ["run", "read:a", "read:b"]
    assert state["counts"]["new_cpu_propagation_count"] == 10
    assert state["counts"]["new_optimizer_attempt_count"] == 6
    assert state["counts"]["analysis_prediction_evaluation_count"] == 10


def test_failure_retains_slots_and_independent_group_continues(tmp_path, monkeypatch):
    config, events, _ = _fixture(tmp_path, monkeypatch, new=True)

    def fail(*args):
        raise RuntimeError("software task failure")

    monkeypatch.setattr(queue.flow, "run_analysis_pipeline", fail)
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    s = queue.verify_analysis_queue(root)
    assert s["status"] == "completed_with_failures" and events == ["read:b"]
    assert s["groups"][0]["status"] == "failed" and len(s["slots"]) == 4
    assert all(x["fit_status"] == "unavailable" for x in s["slots"][:2])
    assert not s["counts"]["counts_complete"]


def test_interrupt_retains_all_predeclared_groups(tmp_path, monkeypatch):
    config, _, _ = _fixture(tmp_path, monkeypatch, new=True)
    monkeypatch.setattr(
        queue.flow, "run_analysis_pipeline", lambda *a: (_ for _ in ()).throw(KeyboardInterrupt())
    )
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    s = queue.verify_analysis_queue(root)
    assert s["status"] == "interrupted" and len(s["groups"]) == 2 and len(s["slots"]) == 4
    assert all(g["status"] == "interrupted_unavailable" for g in s["groups"])


def test_source_drift_does_not_abort_unaffected_group(tmp_path, monkeypatch):
    config, events, plan = _fixture(tmp_path, monkeypatch)
    original = queue.read_group

    def change(entry, directory=None):
        result = original(entry, directory)
        if entry["alias"] == "a":
            Path(entry["source_bindings"][0]["path"]).write_text("changed", encoding="utf-8")
        return result

    monkeypatch.setattr(queue, "read_group", change)
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    assert (
        "read:b" in events
        and queue.inspect_analysis_queue(root)["status"] == "completed_with_failures"
    )
    assert (root / queue.MANIFEST).is_file()
    with pytest.raises(ValueError):
        queue.verify_analysis_queue(root)


def test_no_auto_rerun_or_overwrite(tmp_path, monkeypatch):
    config, events, _ = _fixture(tmp_path, monkeypatch)
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    before = list(events)
    with pytest.raises(FileExistsError):
        queue.run_analysis_queue(config, root)
    assert events == before


@pytest.mark.parametrize("changed", ["state", "output", "manifest"])
def test_hash_verification_refuses_mutation(tmp_path, monkeypatch, changed):
    config, _, _ = _fixture(tmp_path, monkeypatch)
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    path = (
        root
        / ({"state": queue.STATE, "output": "coverage.csv", "manifest": queue.MANIFEST}[changed])
    )
    path.write_text("{}", encoding="utf-8")
    with pytest.raises((ValueError, KeyError)):
        queue.verify_analysis_queue(root)


@pytest.mark.parametrize("bad", ["alias", "mode", "budget", "policy"])
def test_invalid_config_is_rejected(tmp_path, bad):
    value = yaml.safe_load(_config(tmp_path).read_bytes())
    if bad == "alias":
        value["groups"][1]["alias"] = "a"
    elif bad == "mode":
        value["groups"][0]["pipeline_config"] = "new.yaml"
    elif bad == "budget":
        value["budget"]["maximum_new_cpu_propagations"] = -1
    else:
        value["execution_policy"] = "retry_until_success"
    with pytest.raises(ValueError):
        queue.QueueConfig.model_validate(value)


@pytest.mark.parametrize("bad", [None, "duplicate_group", "budget"])
def test_preflight_rejects_duplicate_physics_or_over_budget_before_writes(
    tmp_path, monkeypatch, bad
):
    config = _config(
        tmp_path,
        groups=[
            dict(alias="a", pipeline_config="pa.yaml"),
            dict(alias="b", pipeline_config="pb.yaml"),
        ],
        budget=dict(
            maximum_new_cpu_propagations=60,
            maximum_new_optimizer_attempts=36,
            maximum_analysis_prediction_evaluations=348,
        ),
    )
    for alias in ("a", "b"):
        (tmp_path / ("p" + alias + ".yaml")).write_text("software", encoding="utf-8")

    def preflight(path):
        alias = Path(path).stem[-1]
        return dict(
            source_physical_group="same" if bad == "duplicate_group" else alias,
            source_split="validation",
            protected_directories=[],
            source_bindings=[],
            config=dict(weak_paths=dict(support_steps=[-0.1, 0, 0.1])),
            tasks=[
                dict(
                    profile_id="p" + str(i),
                    mode="new_task",
                    request=dict(
                        fit_arms=["joint_shapes", "fixed_shapes"],
                        initial_bound_fractions=[0.25, 0.5, 0.75],
                    ),
                )
                for i in range(3)
            ],
        )

    monkeypatch.setattr(queue.flow, "prepare_pipeline", preflight)
    if bad == "budget":
        value = yaml.safe_load(config.read_bytes())
        value["budget"]["maximum_new_cpu_propagations"] = 59
        config.write_text(yaml.safe_dump(value), encoding="utf-8")
    if bad:
        with pytest.raises(ValueError):
            queue.prepare_queue(config)
    else:
        plan = queue.prepare_queue(config)
        assert plan["reservation"]["new_cpu_propagation_count"] == 60
        assert plan["reservation"]["analysis_prediction_evaluation_count"] == 276
    assert not (tmp_path / "batch").exists()


def test_stage_table_rows_remain_contiguous(tmp_path, monkeypatch):
    config, _, _ = _fixture(tmp_path, monkeypatch)
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    text = (root / "groups/a/overview.en.md").read_text(encoding="utf-8")
    assert "|---|---|---:|\n| finite_paths | completed | 1.0 |" in text


def test_incomplete_new_counts_cannot_be_certified_within_budget(tmp_path, monkeypatch):
    config, _, _ = _fixture(tmp_path, monkeypatch, new=True)
    original = queue.read_group

    def incomplete(*args):
        value = original(*args)
        value["counts"]["counts_complete"] = False
        return value

    monkeypatch.setattr(queue, "read_group", incomplete)
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    s = queue.verify_analysis_queue(root)
    assert s["status"] == "completed_with_failures"
    assert s["counts"]["observed_within_budget"] is None


@pytest.mark.parametrize("bad", ["incomplete", "excess"])
def test_bad_accounting_blocks_later_compute_but_saved_groups_continue(tmp_path, monkeypatch, bad):
    config, events, plan = _fixture(tmp_path, monkeypatch, new=True)
    later = dict(plan["groups"][0], alias="c", source_physical_group="software-group-c")
    plan["groups"].append(later)
    original = queue.read_group

    def bad_counts(*args):
        value = original(*args)
        if args[0]["alias"] == "a":
            if bad == "incomplete":
                value["counts"]["counts_complete"] = False
            else:
                value["counts"]["new_cpu_propagation_count"] = 11
        return value

    monkeypatch.setattr(queue, "read_group", bad_counts)
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    s = queue.verify_analysis_queue(root)
    assert events.count("run") == 1 and "read:b" in events
    assert s["groups"][2]["status"] == "skipped_budget_uncertainty"
    assert len(s["slots"]) == 6


@pytest.mark.parametrize("changed", ["identity", "lost_slot", "duplicate_slot"])
def test_group_postconditions_preserve_predeclared_slot_inventory(tmp_path, monkeypatch, changed):
    config, _, _ = _fixture(tmp_path, monkeypatch)
    original = queue.read_group

    def wrong(*args):
        value = original(*args)
        if args[0]["alias"] == "a":
            if changed == "identity":
                value["source_physical_group"] = "other"
            elif changed == "lost_slot":
                value["slots"] = value["slots"][:1]
            else:
                value["slots"].append(value["slots"][0])
        return value

    monkeypatch.setattr(queue, "read_group", wrong)
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    s = queue.verify_analysis_queue(root)
    assert s["groups"][0]["status"] == "failed" and len(s["slots"]) == 4
    assert s["groups"][1]["status"] == "reused"


def test_output_cannot_be_created_under_protected_source_root(tmp_path, monkeypatch):
    config, _, plan = _fixture(tmp_path, monkeypatch)
    target = Path(plan["protected_directories"][0]) / "new"
    with pytest.raises(ValueError):
        queue.run_analysis_queue(config, target)
    assert not target.exists()


def test_three_stage_rows_contiguous_before_any_links(tmp_path, monkeypatch):
    config, _, _ = _fixture(tmp_path, monkeypatch)
    original = queue.read_group

    def stages(*args):
        value = original(*args)
        value["stages"] = [
            dict(name=n, status="completed", duration_s=1.0)
            for n in ("comparison", "sensitivity", "finite_paths")
        ]
        return value

    monkeypatch.setattr(queue, "read_group", stages)
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    text = (root / "groups/a/overview.en.md").read_text(encoding="utf-8")
    assert (
        "| comparison | completed | 1.0 |\n| sensitivity | completed | 1.0 |\n"
        "| finite_paths | completed | 1.0 |" in text
    )


def test_child_pipeline_caught_interrupt_stops_queue_without_losing_saved_slots(
    tmp_path, monkeypatch
):
    config, _, _ = _fixture(tmp_path, monkeypatch, new=True)
    original = queue.read_group

    def child_interrupted(*args):
        value = original(*args)
        value.update(status="interrupted", errors=[dict(type="KeyboardInterrupt")])
        value["counts"]["counts_complete"] = False
        return value

    monkeypatch.setattr(queue, "read_group", child_interrupted)
    root = queue.run_analysis_queue(config, tmp_path / "batch")
    state = queue.verify_analysis_queue(root)
    assert state["status"] == "interrupted" and len(state["slots"]) == 4
    assert state["groups"][0]["source_errors"] == [dict(type="KeyboardInterrupt")]
