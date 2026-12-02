"""Batch lifecycle contracts; small arrays below are software fixtures, not physics evidence."""

import numpy as np
import pytest
from test_m1_scenario_pipeline import fake_recover, fixture

from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.simulate import m1_scenario_batch as batch
from arspectwin.simulate import m1_scenario_pipeline as pipeline


def ready(tmp_path, monkeypatch, size=2):
    base, _, _ = fixture(tmp_path, monkeypatch)
    original = read_json(base)
    request = dict(
        schema_version="1.0.0",
        batch_id="software-batch",
        base_pipeline_config=str(base),
        base_pipeline_config_sha256=pin(base)["sha256"],
        recipes=[
            dict(
                recipe_id=f"case-{i}",
                source_state=original["source_state"],
                velocity_sigmas_m_s=[9000, 11000],
                random_seed=135 + i,
            )
            for i in range(size)
        ],
        total_ceilings=dict(
            backend_builds_upper_bound=size,
            generation_cpu_propagations_upper_bound=2 * size,
            generation_fast_predictions_upper_bound=2 * size,
            scaled_mean_rows_upper_bound=2 * size,
            noise_draws_upper_bound=4 * size,
            optimizer_attempts_upper_bound=36 * size,
            optimization_forward_calls_upper_bound=14400 * size,
            endpoint_cpu_propagations_upper_bound=4 * size,
            full_cpu_propagations_upper_bound=6 * size,
        ),
    )
    path = tmp_path / "batch.json"
    path.write_bytes(canonical(request))
    return path


@pytest.mark.local_reports
def test_plan_prepare_and_readonly_summary_never_decode_or_execute(tmp_path, monkeypatch):
    request = ready(tmp_path, monkeypatch)
    before = pin(request)
    monkeypatch.setattr(np, "load", lambda *a, **kw: pytest.fail("metadata loaded arrays"))
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *a: pytest.fail("metadata executed"))
    plan = batch.preview_batch(request)
    assert plan["budget"]["full_cpu_propagations_upper_bound"] == 12
    assert (plan["source_points"], plan["observation_slots"], plan["branch_slots"]) == (4, 12, 24)
    assert plan["budget"]["optimization_forward_calls_upper_bound"] == 28800
    assert plan["preparation_array_decodes"] == plan["preparation_scientific_calls"] == 0
    root = batch.prepare_batch(request, tmp_path / "out")
    state = batch.inspect_batch(root)
    assert state["status"] == "prepared" and not any(state["counters"].values())
    snapshot = state["output_hashes"]
    summary = batch.summarize_batch(root)
    assert summary["array_decodes"] == 0 and summary["counter_accounting_complete"]
    assert len(summary["children"]) == 2
    assert summary["children"][0]["declared_selected_CPU_endpoints"] == 4
    assert summary["children"][0]["paired_summary"] is None
    assert batch.inspect_batch(root)["output_hashes"] == snapshot
    assert pin(request) == before
    assert not (root / batch.CLAIM).exists()
    with pytest.raises(FileExistsError):
        batch.prepare_batch(request, root)


@pytest.mark.parametrize(
    "kind",
    [
        "aggregate",
        "cpu",
        "child",
        "duplicate_id",
        "duplicate_seed",
        "outside_support",
        "unknown",
        "too_many",
        "bad_base",
    ],
)
@pytest.mark.local_reports
def test_invalid_plan_rejected_before_output(tmp_path, monkeypatch, kind):
    request = ready(tmp_path, monkeypatch)
    data = read_json(request)
    if kind == "aggregate":
        data["total_ceilings"]["optimization_forward_calls_upper_bound"] -= 1
    elif kind == "cpu":
        data["total_ceilings"]["full_cpu_propagations_upper_bound"] -= 1
    elif kind == "child":
        data["recipes"][0]["velocity_sigmas_m_s"] = [8000, 9000, 11000]
    elif kind == "duplicate_id":
        data["recipes"][1]["recipe_id"] = data["recipes"][0]["recipe_id"]
    elif kind == "duplicate_seed":
        data["recipes"][1]["random_seed"] = data["recipes"][0]["random_seed"]
    elif kind == "outside_support":
        data["recipes"][0]["source_state"]["excitation_temperature_K"] = 1
    elif kind == "unknown":
        data["resume"] = True
    elif kind == "too_many":
        data["recipes"] *= 5
    else:
        data["base_pipeline_config_sha256"] = "sha256:" + "0" * 64
    request.write_bytes(canonical(data))
    with pytest.raises(ValueError):
        batch.prepare_batch(request, tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.mark.local_reports
def test_sequential_execution_aggregates_saved_results_without_replay(tmp_path, monkeypatch):
    request = ready(tmp_path, monkeypatch)
    monkeypatch.setattr(pipeline, "recover_noise_packet", fake_recover)
    root = batch.prepare_batch(request, tmp_path / "out")
    batch.run_batch(root)
    state = batch.inspect_batch(root)
    assert state["status"] == "completed"
    assert state["counters"]["optimizer_attempts"] == 72
    assert state["counters"]["generation_cpu_propagations"] == 4
    assert state["counters"]["endpoint_cpu_propagations"] == 8
    assert state["counters"]["noise_draws"] == 8
    monkeypatch.setattr(np, "load", lambda *a, **kw: pytest.fail("summary decoded arrays"))
    summary = batch.summarize_batch(root)
    assert read_json(root / batch.SUMMARY) == summary
    assert all(
        c["ready_observations"] == c["declared_observations"] == 6 for c in summary["children"]
    )
    assert all(c["passed_selected_CPU_endpoints"] == 4 for c in summary["children"])
    assert all(len(c["fit_rows"]) == 12 for c in summary["children"])
    assert all(c["fit_rows"][0]["synthetic_score"] for c in summary["children"])
    assert summary["confidence_interval_computed"] is False
    before = batch.inspect_batch(root)["output_hashes"]
    with pytest.raises(ValueError, match="once"):
        batch.run_batch(root)
    assert batch.inspect_batch(root)["output_hashes"] == before


@pytest.mark.local_reports
def test_failed_child_retained_and_later_children_untouched(tmp_path, monkeypatch):
    request = ready(tmp_path, monkeypatch, size=3)
    monkeypatch.setattr(pipeline, "recover_noise_packet", fake_recover)
    original = pipeline.execute_pipeline

    def fail_second(root, spec, state):
        if spec["config"]["pipeline_id"] == "case-1":
            raise RuntimeError("intentional fixture failure")
        return original(root, spec, state)

    monkeypatch.setattr(pipeline, "execute_pipeline", fail_second)
    root = batch.prepare_batch(request, tmp_path / "out")
    third = root / "runs/case-2"
    third_hash = pin(third / pipeline.STATE)
    batch.run_batch(root)
    state = batch.inspect_batch(root)
    assert state["status"] == "failed"
    assert [c["status"] for c in state["children"]] == ["completed", "failed", "prepared"]
    assert pin(third / pipeline.STATE) == third_hash and not (third / pipeline.CLAIM).exists()
    assert state["counters"]["optimizer_attempts"] == 36
    summary = batch.summarize_batch(root)
    assert len(summary["children"]) == 3
    assert summary["children"][1]["branch_status_counts"] == {"study_failed": 12}
    assert summary["children"][2]["ready_observations"] == 0
    with pytest.raises(ValueError, match="once"):
        batch.run_batch(root)


@pytest.mark.local_reports
def test_interruption_sealed_and_not_resumed(tmp_path, monkeypatch):
    request = ready(tmp_path, monkeypatch)

    def interrupt(*args):
        raise KeyboardInterrupt("fixture interrupt")

    monkeypatch.setattr(pipeline, "execute_pipeline", interrupt)
    root = batch.prepare_batch(request, tmp_path / "out")
    with pytest.raises(KeyboardInterrupt):
        batch.run_batch(root)
    state = batch.inspect_batch(root)
    assert state["status"] == "failed" and state["error"]["type"] == "KeyboardInterrupt"
    assert [c["status"] for c in state["children"]] == ["failed", "prepared"]
    assert (root / batch.SUMMARY).is_file()


@pytest.mark.local_reports
def test_source_drift_rejected_before_batch_claim(tmp_path, monkeypatch):
    request = ready(tmp_path, monkeypatch)
    root = batch.prepare_batch(request, tmp_path / "out")
    request.write_bytes(request.read_bytes() + b"\n")
    with pytest.raises(ValueError):
        batch.run_batch(root)
    assert not (root / batch.CLAIM).exists()


@pytest.mark.local_reports
def test_preclaimed_child_is_not_replayed(tmp_path, monkeypatch):
    request = ready(tmp_path, monkeypatch)
    root = batch.prepare_batch(request, tmp_path / "out")
    child = root / "runs/case-0"
    state = pipeline.inspect_pipeline(child)
    (child / pipeline.CLAIM).write_text("another owner", encoding="utf-8")
    pipeline.checkpoint(child, state)
    state = read_json(root / batch.STATE)
    batch._checkpoint(root, state)
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *a: pytest.fail("replayed claim"))
    with pytest.raises(ValueError, match="fresh"):
        batch.run_batch(root)
    assert not (root / batch.CLAIM).exists()


@pytest.mark.local_reports
def test_aggregate_violation_retained_not_zeroed(tmp_path, monkeypatch):
    request = ready(tmp_path, monkeypatch, size=1)

    def overflow(root, spec, state):
        state["optimization_forward_calls"] = 14401
        pipeline.check_budget(state)

    monkeypatch.setattr(pipeline, "execute_pipeline", overflow)
    root = batch.prepare_batch(request, tmp_path / "out")
    batch.run_batch(root)
    state = batch.inspect_batch(root)
    assert state["status"] == "failed"
    assert state["counter_accounting_complete"]
    assert state["counters"]["optimization_forward_calls"] == 14401
    assert state["budget_violation"] == ["optimization_forward_calls"]


@pytest.mark.local_reports
def test_child_integrity_failure_withholds_unverifiable_counts(tmp_path, monkeypatch):
    request = ready(tmp_path, monkeypatch)

    def corrupt(run):
        path = run / pipeline.INPUTS
        path.write_bytes(path.read_bytes() + b"\n")

    monkeypatch.setattr(pipeline, "run_pipeline", corrupt)
    root = batch.prepare_batch(request, tmp_path / "out")
    batch.run_batch(root)
    state = batch.inspect_batch(root)
    assert state["status"] == "failed"
    assert [c["status"] for c in state["children"]] == ["failed_integrity", "prepared"]
    assert state["children"][0]["counters"] is None
    assert not state["counter_accounting_complete"]
    summary = batch.summarize_batch(root)
    assert summary["children"][0]["paired_summary"] is None


@pytest.mark.local_reports
def test_retained_limits_complete_without_discarding_denominators(tmp_path, monkeypatch):
    request = ready(tmp_path, monkeypatch)

    def retained(run):
        state = pipeline.inspect_pipeline(run)
        spec = read_json(run / pipeline.INPUTS)
        state.update(status="completed_with_retained_blocks_or_limits", phase="terminal")
        for slot in spec["slots"]:
            slot["status"] = "source_blocked"
        pipeline.save_result(run, spec, state)

    monkeypatch.setattr(pipeline, "run_pipeline", retained)
    root = batch.prepare_batch(request, tmp_path / "out")
    batch.run_batch(root)
    summary = batch.summarize_batch(root)
    assert summary["status"] == "completed_with_retained_blocks_or_limits"
    assert len(summary["children"]) == 2
    assert all(c["branch_status_counts"] == {"source_blocked": 12} for c in summary["children"])
    assert all(
        c["declared_observations"] == 6 and c["ready_observations"] == 0
        for c in summary["children"]
    )


@pytest.mark.parametrize(
    "artifact",
    [batch.INPUTS, "configs/case-0.json", "runs/case-0/" + pipeline.INPUTS, "unexpected.txt"],
)
@pytest.mark.local_reports
def test_output_drift_is_not_accepted(tmp_path, monkeypatch, artifact):
    request = ready(tmp_path, monkeypatch)
    root = batch.prepare_batch(request, tmp_path / "out")
    path = root / artifact
    path.write_bytes((path.read_bytes() if path.exists() else b"") + b"\n")
    with pytest.raises(ValueError):
        batch.inspect_batch(root)
    with pytest.raises(ValueError):
        batch.run_batch(root)
    assert not (root / batch.CLAIM).exists()


@pytest.mark.local_reports
def test_partial_preparation_retained_without_scientific_calls(tmp_path, monkeypatch):
    request = ready(tmp_path, monkeypatch)
    original = pipeline.prepare_pipeline

    def fail_second(cfg, root):
        if root.name == "case-1":
            root.mkdir()
            (root / "partial.json").write_text("{}", encoding="utf-8")
            raise OSError("fixture preparation interruption")
        return original(cfg, root)

    monkeypatch.setattr(pipeline, "prepare_pipeline", fail_second)
    root = tmp_path / "out"
    with pytest.raises(OSError):
        batch.prepare_batch(request, root)
    state = batch.inspect_batch(root)
    assert state["status"] == "preparation_failed"
    assert [c["status"] for c in state["children"]] == ["prepared", "partial_preparation"]
    assert not state["counter_accounting_complete"] and not any(state["counters"].values())
    with pytest.raises(ValueError, match="once"):
        batch.run_batch(root)
