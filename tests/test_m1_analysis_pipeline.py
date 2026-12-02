"""Orchestration-only fixtures; no fabricated plasma, atomic or calibration data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.identifiability import m1_analysis_pipeline as flow


def _config(tmp_path, *, saved=False):
    path = tmp_path / "pipeline.yaml"
    path.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                study_id="software-flow",
                tasks=[
                    dict(alias=f"p{i}", saved_task_directory=f"saved{i}")
                    if saved
                    else dict(
                        alias=f"p{i}",
                        packet_export_config=f"export{i}.yaml",
                        request_preset=f"request{i}.yaml",
                    )
                    for i in range(3)
                ],
                sensitivity=dict(
                    support_steps=[0.001, 0.0005],
                    maximum_relative_column_change=0.001,
                    svd_relative_rank_tolerance=1e-8,
                    active_bound_coordinate_tolerance=1e-7,
                ),
                weak_paths=dict(
                    support_steps=[-0.1, -0.01, 0, 0.01, 0.1],
                    maximum_relative_linearity_error=0.05,
                    linear_norm_floor=1e-12,
                    display_support_step=-0.1,
                ),
                browser_port=8775,
            )
        ),
        encoding="utf-8",
    )
    return path


def _prepare(tmp_path, monkeypatch, *, saved=False, fail_task=None, fail_stage=None):
    config = _config(tmp_path, saved=saved)
    events = []
    inputs = []
    for i in range(3):
        source = tmp_path / f"input{i}.txt"
        source.write_text("software-only input", encoding="utf-8")
        request = dict(
            schema_version="1.0.0",
            task_id=f"fixture-{i}",
            observation_directory=str(tmp_path / f"packet{i}"),
            instrument_config=str(source),
            atomic_snapshot=str(source),
            line_selection=str(source),
            preview_config=str(source),
            fit_wavelength_bounds_m=[1.0, 2.0],
            lower_parameters_SI=[1.0, 1.0, 1.0, 1.0, -0.1, -0.1],
            upper_parameters_SI=[2.0, 2.0, 2.0, 2.0, 0.1, 0.1],
            initial_bound_fractions=[0.5],
            fit_arms=["joint_shapes", "fixed_shapes"],
            fixed_shapes=[0.0, 0.0],
            relative_solution_tolerance=0.1,
            minimum_fit_pixels=7,
        )
        inputs.append(
            dict(
                alias=f"p{i}",
                profile_id=f"software-profile-{i}",
                mode="saved_task" if saved else "new_task",
                request=request,
                saved_task_directory=str(tmp_path / f"saved{i}") if saved else None,
                packet_export_config=str(source) if not saved else None,
            )
        )
    plan = dict(
        config_path=str(config.resolve()),
        config=flow.PipelineConfig.model_validate(yaml.safe_load(config.read_bytes())).model_dump(
            mode="json"
        ),
        tasks=inputs,
        source_physical_group="software-group",
        source_split="validation",
        source_bindings=[
            dict(path=str(config.resolve()), sha256=file_sha256(config), role="fixture-config")
        ]
        + [
            dict(
                path=str(tmp_path / f"input{i}.txt"),
                sha256=file_sha256(tmp_path / f"input{i}.txt"),
                role="fixture-input",
            )
            for i in range(3)
        ],
        protected_directories=[str(tmp_path / f"saved{i}") for i in range(3)],
    )
    monkeypatch.setattr(flow, "prepare_pipeline", lambda path: plan)

    def manifest(root, name, value):
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(json.dumps(value), encoding="utf-8")
        return root

    def export(config_path, directory):
        events.append("export")
        return manifest(directory, "fixture.json", dict(source_kind="software_fixture"))

    def submit(request_path, directory):
        events.append("submit")
        return manifest(
            directory, flow.task.SPEC, dict(request=yaml.safe_load(Path(request_path).read_bytes()))
        )

    def run(directory):
        events.append("fit:" + Path(directory).name)
        request = json.loads((Path(directory) / flow.task.SPEC).read_bytes())["request"]
        status = "failed" if Path(directory).name == fail_task else "completed"
        if status == "failed":
            raise RuntimeError("software task failure")
        manifest(
            directory,
            flow.task.RESULT,
            dict(
                sample_records=[
                    dict(arm=a, status="converged", estimated_physical=[1.0] * 6)
                    for a in request["fit_arms"]
                ]
            ),
        )
        return Path(directory)

    def inspect(directory):
        return dict(
            status="completed",
            new_cpu_propagation_count=9,
            optimizer_attempt_count=6,
            new_noise_draw_count=0,
            cpu_count_complete=True,
        )

    def comparison(config_path, aliases, directory):
        events.append("comparison")
        if fail_stage == "comparison":
            raise RuntimeError("software comparison failure")
        return manifest(
            directory,
            flow.COMPARISON_MANIFEST,
            dict(tasks=[dict(alias=a) for a in aliases], source_bindings=[], output_hashes={}),
        )

    def sensitivity(config_path, directory):
        events.append("sensitivity")
        if fail_stage == "sensitivity":
            raise RuntimeError("software sensitivity failure")
        return manifest(
            directory,
            flow.sensitivity.MANIFEST,
            dict(
                records=[dict(status="accepted")] * 6,
                fast_prediction_evaluation_count=126,
                source_bindings=[],
                output_hashes={},
            ),
        )

    def paths(config_path, directory):
        events.append("finite_paths")
        if fail_stage == "finite_paths":
            raise RuntimeError("software paths failure")
        return manifest(
            directory,
            flow.paths.MANIFEST,
            dict(
                records=[dict(status="completed", points=[dict(status="computed")] * 5)] * 6,
                fast_prediction_evaluation_count=24,
                source_bindings=[],
                output_hashes={},
            ),
        )

    monkeypatch.setattr(flow.inputs, "export_frozen_observations", export)
    monkeypatch.setattr(flow.task, "submit_observation_task", submit)
    monkeypatch.setattr(flow.task, "run_observation_task", run)
    monkeypatch.setattr(flow.task, "inspect_observation_task", inspect)
    monkeypatch.setattr(flow.comparison, "write_comparison", comparison)
    monkeypatch.setattr(flow.sensitivity, "run_saved_sensitivity", sensitivity)
    monkeypatch.setattr(flow.paths, "run_saved_weak_paths", paths)
    if saved:
        for entry in inputs:
            manifest(
                entry["saved_task_directory"],
                flow.task.RESULT,
                dict(
                    sample_records=[
                        dict(arm=a, status="converged", estimated_physical=[1.0] * 6)
                        for a in entry["request"]["fit_arms"]
                    ]
                ),
            )
    return config, events, plan


def test_new_tasks_execute_in_order_and_bundle_is_hash_verifiable(tmp_path, monkeypatch):
    config, events, _ = _prepare(tmp_path, monkeypatch)
    root = flow.run_analysis_pipeline(config, tmp_path / "bundle")
    state = flow.verify_analysis_bundle(root)
    assert state["status"] == "completed"
    assert events == [
        "export",
        "submit",
        "fit:p0",
        "export",
        "submit",
        "fit:p1",
        "export",
        "submit",
        "fit:p2",
        "comparison",
        "sensitivity",
        "finite_paths",
    ]
    assert len(state["tasks"]) == 3 and len(state["arm_slots"]) == 6
    assert state["counts"]["new_cpu_propagation_count"] == 27
    assert state["counts"]["new_optimizer_attempt_count"] == 18
    assert state["counts"]["analysis_prediction_evaluation_count"] == 150
    assert (root / "analysis-bundle.zh.md").is_file() and (root / "analysis-bundle.en.md").is_file()
    assert (root / "control/analysis-browser.yaml").is_file()


def test_saved_tasks_never_rerun_or_charge_historical_counts(tmp_path, monkeypatch):
    config, events, _ = _prepare(tmp_path, monkeypatch, saved=True)
    root = flow.run_analysis_pipeline(config, tmp_path / "bundle")
    state = flow.verify_analysis_bundle(root)
    assert events == ["comparison", "sensitivity", "finite_paths"]
    assert all(
        state["counts"][k] == 0
        for k in (
            "new_cpu_propagation_count",
            "new_optimizer_attempt_count",
            "new_noise_draw_count",
        )
    )
    assert all(t["mode"] == "saved_task" for t in state["tasks"])


def test_failed_task_kept_other_independent_tasks_finish_dependents_skipped(tmp_path, monkeypatch):
    config, events, _ = _prepare(tmp_path, monkeypatch, fail_task="p1")
    root = flow.run_analysis_pipeline(config, tmp_path / "bundle")
    state = flow.verify_analysis_bundle(root)
    assert state["status"] == "failed" and len(state["arm_slots"]) == 6
    assert "fit:p2" in events and "comparison" not in events
    assert all(s["status"] == "skipped_dependency_failure" for s in state["stages"])
    assert (
        len(
            [
                a
                for a in state["arm_slots"]
                if a["task_alias"] == "p1" and a["status"] == "task_unavailable"
            ]
        )
        == 2
    )
    assert not (root / "control/analysis-browser.yaml").exists()


@pytest.mark.parametrize("stage", ["comparison", "sensitivity", "finite_paths"])
def test_failed_stage_keeps_partial_outputs_and_does_not_retry(tmp_path, monkeypatch, stage):
    config, events, _ = _prepare(tmp_path, monkeypatch, fail_stage=stage)
    root = flow.run_analysis_pipeline(config, tmp_path / "bundle")
    state = flow.verify_analysis_bundle(root)
    assert state["status"] == "failed" and events.count(stage) == 1
    assert next(s for s in state["stages"] if s["name"] == stage)["error"]["message"].startswith(
        "software"
    )
    with pytest.raises(FileExistsError):
        flow.run_analysis_pipeline(config, root)


@pytest.mark.parametrize("target", ["input", "report", "state"])
def test_verify_is_read_only_and_refuses_drift(tmp_path, monkeypatch, target):
    config, _, plan = _prepare(tmp_path, monkeypatch)
    root = flow.run_analysis_pipeline(config, tmp_path / "bundle")
    monkeypatch.setattr(flow.task, "run_observation_task", lambda *a: pytest.fail("verify fitted"))
    monkeypatch.setattr(
        flow.sensitivity, "run_saved_sensitivity", lambda *a: pytest.fail("verify analysed")
    )
    assert flow.verify_analysis_bundle(root)["status"] == "completed"
    path = {
        "input": Path(plan["source_bindings"][-1]["path"]),
        "report": root / "analysis-bundle.zh.md",
        "state": root / flow.STATE,
    }[target]
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError):
        flow.verify_analysis_bundle(root)


def test_output_cannot_overlap_registered_inputs(tmp_path, monkeypatch):
    config, _, plan = _prepare(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        flow.run_analysis_pipeline(config, Path(plan["protected_directories"][0]) / "child")
    assert not Path(plan["protected_directories"][0]).exists()


def test_exclusive_create_refuses_same_directory_without_more_execution(tmp_path, monkeypatch):
    config, events, _ = _prepare(tmp_path, monkeypatch)
    root = flow.run_analysis_pipeline(config, tmp_path / "bundle")
    before = list(events)
    with pytest.raises(FileExistsError):
        flow.run_analysis_pipeline(config, root)
    assert events == before


@pytest.mark.parametrize("change", ["duplicate_alias", "mixed_mode", "one_task", "bad_step"])
def test_invalid_protocol_is_rejected_before_execution(tmp_path, change):
    p = yaml.safe_load(_config(tmp_path).read_bytes())
    if change == "duplicate_alias":
        p["tasks"][1]["alias"] = p["tasks"][0]["alias"]
    elif change == "mixed_mode":
        p["tasks"][0]["saved_task_directory"] = "old"
    elif change == "one_task":
        p["tasks"] = p["tasks"][:1]
    else:
        p["weak_paths"]["support_steps"] = [-0.1, 0.1]
    with pytest.raises(ValueError):
        flow.PipelineConfig.model_validate(p)


def test_interrupt_retains_all_planned_slots_and_incomplete_counts(tmp_path, monkeypatch):
    config, _, _ = _prepare(tmp_path, monkeypatch)

    def stop(*args):
        raise KeyboardInterrupt("software interrupt")

    monkeypatch.setattr(flow.task, "run_observation_task", stop)
    root = flow.run_analysis_pipeline(config, tmp_path / "bundle")
    state = flow.verify_analysis_bundle(root)
    assert state["status"] == "interrupted" and len(state["arm_slots"]) == 6
    assert not state["counts"]["counts_complete"]
    assert all(s["status"] == "task_unavailable" for s in state["arm_slots"])
    assert state["browser_config"] is None


def test_legacy_source_binding_without_role_retains_original_identity(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("software fixture", encoding="utf-8")
    bound = flow._bindings([dict(path=str(source), sha256=file_sha256(source))])
    assert bound[0]["sha256"] == file_sha256(source)
    assert bound[0]["role"] == "upstream_role_unspecified"


def test_terminal_failed_task_error_is_retained_without_exception(tmp_path, monkeypatch):
    config, _, _ = _prepare(tmp_path, monkeypatch)
    original = flow.task.inspect_observation_task

    def failed(directory):
        state = original(directory)
        if Path(directory).name == "p1":
            state.update(status="failed", error=dict(type="FixtureError", message="recorded"))
        return state

    monkeypatch.setattr(flow.task, "inspect_observation_task", failed)
    root = flow.run_analysis_pipeline(config, tmp_path / "bundle")
    state = flow.verify_analysis_bundle(root)
    assert state["status"] == "failed"
    assert state["tasks"][1]["error"]["message"] == "recorded"
    assert any(e.get("task_alias") == "p1" for e in state["errors"])


def test_partial_malformed_stage_manifest_still_produces_failure_bundle(tmp_path, monkeypatch):
    config, _, _ = _prepare(tmp_path, monkeypatch)

    def broken(config_path, directory):
        root = Path(directory)
        root.mkdir()
        (root / flow.sensitivity.MANIFEST).write_text("{partial", encoding="utf-8")
        raise RuntimeError("software interrupted manifest write")

    monkeypatch.setattr(flow.sensitivity, "run_saved_sensitivity", broken)
    root = flow.run_analysis_pipeline(config, tmp_path / "bundle")
    state = flow.verify_analysis_bundle(root)
    assert state["status"] == "failed" and len(state["arm_slots"]) == 6
    assert state["browser_config"] is None
    assert (root / "sensitivity" / flow.sensitivity.MANIFEST).read_text() == "{partial"


def test_malformed_task_result_marks_task_failed_and_keeps_unavailable_slots(tmp_path, monkeypatch):
    config, _, _ = _prepare(tmp_path, monkeypatch)
    original = flow.task.run_observation_task

    def malformed(directory):
        result = original(directory)
        if Path(directory).name == "p1":
            (Path(directory) / flow.task.RESULT).write_text("{partial", encoding="utf-8")
        return result

    monkeypatch.setattr(flow.task, "run_observation_task", malformed)
    root = flow.run_analysis_pipeline(config, tmp_path / "bundle")
    state = flow.verify_analysis_bundle(root)
    assert state["status"] == "failed" and state["tasks"][1]["status"] == "failed"
    assert all(
        s["status"] == "task_unavailable" for s in state["arm_slots"] if s["task_alias"] == "p1"
    )


def test_source_drift_during_run_preserves_failed_bundle_but_verify_refuses(tmp_path, monkeypatch):
    config, _, plan = _prepare(tmp_path, monkeypatch)
    original = flow.inputs.export_frozen_observations

    def drift(config_path, directory):
        result = original(config_path, directory)
        Path(plan["source_bindings"][-1]["path"]).write_text(
            "changed software fixture", encoding="utf-8"
        )
        return result

    monkeypatch.setattr(flow.inputs, "export_frozen_observations", drift)
    root = flow.run_analysis_pipeline(config, tmp_path / "bundle")
    assert flow.inspect_analysis_bundle(root)["status"] == "failed"
    assert (root / flow.MANIFEST).is_file() and len(
        flow.inspect_analysis_bundle(root)["arm_slots"]
    ) == 6
    with pytest.raises(ValueError):
        flow.verify_analysis_bundle(root)


@pytest.mark.parametrize("mismatch", [None, "group", "split", "protocol", "profile"])
def test_real_preflight_metadata_pairing_without_physics_execution(tmp_path, monkeypatch, mismatch):
    config = _config(tmp_path)
    source = tmp_path / "source"
    (source / "native").mkdir(parents=True)
    resource = tmp_path / "software-resource.txt"
    resource.write_text("software fixture, not atomic or calibration data", encoding="utf-8")
    request = dict(
        schema_version="1.0.0",
        task_id="fixture",
        observation_directory="unused",
        instrument_config=str(resource),
        atomic_snapshot=str(resource),
        line_selection=str(resource),
        preview_config=str(resource),
        fit_wavelength_bounds_m=[1.0, 2.0],
        lower_parameters_SI=[1.0, 1.0, 1.0, 1.0, -0.1, -0.1],
        upper_parameters_SI=[2.0, 2.0, 2.0, 2.0, 0.1, 0.1],
        initial_bound_fractions=[0.5],
        fit_arms=["joint_shapes", "fixed_shapes"],
        fixed_shapes=[0.0, 0.0],
        relative_solution_tolerance=0.1,
        minimum_fit_pixels=7,
    )
    rows = []
    for i in range(3):
        profile = f"software-profile-{i if mismatch != 'profile' or i != 2 else 0}"
        (source / "native" / f"{profile}.npz").write_bytes(
            b"software-only placeholder, preflight hashes only"
        )
        rows.append(
            dict(
                arm="joint_shapes",
                profile_id=profile,
                global_sample_index=i,
                status="sampled",
                source_physical_group="other" if mismatch == "group" and i == 2 else "group",
                frozen_split="test" if mismatch == "split" and i == 2 else "validation",
            )
        )
        (tmp_path / f"export{i}.yaml").write_text(
            yaml.safe_dump(
                dict(
                    schema_version="1.0.0",
                    packet_id=f"fixture-{i}",
                    source_recovery_directory=str(source),
                    profile_id=profile,
                    global_indices=[i],
                )
            ),
            encoding="utf-8",
        )
        preset = dict(request)
        if mismatch == "protocol" and i == 2:
            preset["fixed_shapes"] = [0.01, 0.0]
        (tmp_path / f"request{i}.yaml").write_text(yaml.safe_dump(preset), encoding="utf-8")
    (source / "native-recovery.manifest.json").write_text(
        json.dumps(
            dict(config=dict(fit_arms=["joint_shapes"]), sample_records=rows, source_bindings=[])
        ),
        encoding="utf-8",
    )
    (source / "native-recovery.state.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(flow, "inspect_native_recovery", lambda *a: dict(status="completed"))
    monkeypatch.setattr(
        flow.task, "run_observation_task", lambda *a: pytest.fail("preflight fitted")
    )
    monkeypatch.setattr(
        flow.sensitivity, "run_saved_sensitivity", lambda *a: pytest.fail("preflight analysed")
    )
    if mismatch:
        with pytest.raises(ValueError):
            flow.prepare_pipeline(config)
    else:
        plan = flow.prepare_pipeline(config)
        assert len(plan["tasks"]) == 3 and plan["source_physical_group"] == "group"
        assert not (tmp_path / "bundle").exists()
