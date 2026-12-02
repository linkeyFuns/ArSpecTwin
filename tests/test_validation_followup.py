"""Nonphysical bookkeeping tests for a predeclared native follow-up run."""

import json
from pathlib import Path

import pytest
import yaml

from arspectwin.atomic import file_sha256
from workflows import run_validation_followup as flow


def mock_plan(root, source=None):
    return dict(
        schema_version="1.0.0",
        run_id="algebraic-test",
        stages=list(flow.STAGES),
        directories={s: str(root / s) for s in flow.STAGES},
        source_bindings=[]
        if source is None
        else [dict(path=str(source), sha256=file_sha256(source), role="nonphysical_fixture")],
        envelope=dict(
            maximum_cpu_propagations=60,
            maximum_optimizer_attempts=18,
            maximum_noise_draws=15,
            maximum_analysis_predictions=174,
        ),
    )


def save_prepared(root, plan):
    root.mkdir()
    (root / flow.PLAN).write_text(json.dumps(plan), encoding="utf-8")
    (root / flow.STATE).write_text(
        json.dumps(
            dict(
                status="prepared",
                plan_sha256=file_sha256(root / flow.PLAN),
                completed_stages=[],
                remaining_stages=list(flow.STAGES),
                stage_results={},
                counts=None,
            )
        ),
        encoding="utf-8",
    )


def test_cpu_budget_counts_coarse_fine_not_cases():
    batch = dict(
        case_evaluations=15,
        coarse_fine_propagations=30,
        noise_draws=15,
        prepared_task_slots=3,
        future_fit_arm_slots=6,
        future_optimizer_attempt_ceiling=18,
    )
    result = flow.execution_envelope(batch, 8)
    assert result["maximum_cpu_propagations"] == 60
    assert result["maximum_optimizer_attempts"] == 18
    assert result["maximum_noise_draws"] == 15
    assert result["maximum_analysis_predictions"] == 174
    assert (
        result["prediction_policy"] == "analysis_only_excludes_fit_objectives_and_comparison_replay"
    )


@pytest.mark.parametrize("slots", [0, 2, 6])
def test_followup_rejects_non_three_task_protocol(slots):
    with pytest.raises(ValueError, match="three"):
        flow.execution_envelope(dict(prepared_task_slots=slots), 8)


def test_source_drift_blocks_before_claim_or_computation(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.write_bytes(b"unchanged")
    root = tmp_path / "run"
    save_prepared(root, mock_plan(root, source))
    source.write_bytes(b"changed")
    monkeypatch.setattr(flow, "execute_stage", lambda *a: pytest.fail("new computation"))
    with pytest.raises(ValueError, match="hash"):
        flow.run(root)
    assert not (root / flow.CLAIM).exists()


def test_once_only_run_preserves_failure_and_remaining_stages(tmp_path, monkeypatch):
    root = tmp_path / "run"
    save_prepared(root, mock_plan(root))
    calls = []

    def execute(plan, stage):
        calls.append(stage)
        if stage == flow.STAGES[1]:
            raise RuntimeError("declared failure, not a physical fixture")
        return dict(status="completed")

    monkeypatch.setattr(flow, "execute_stage", execute)
    with pytest.raises(RuntimeError, match="declared failure"):
        flow.run(root)
    state = json.loads((root / flow.STATE).read_bytes())
    assert state["status"] == "failed_preserved_no_retry"
    assert state["completed_stages"] == [flow.STAGES[0]]
    assert state["remaining_stages"] == list(flow.STAGES[1:])
    assert state["counts"] is None and (root / flow.CLAIM).is_file()
    assert calls == list(flow.STAGES[:2])
    with pytest.raises(ValueError, match="prepared"):
        flow.run(root)


def test_complete_execution_runs_each_declared_stage_once(tmp_path, monkeypatch):
    root = tmp_path / "run"
    save_prepared(root, mock_plan(root))
    calls = []
    monkeypatch.setattr(
        flow, "execute_stage", lambda p, s: calls.append(s) or dict(status="completed")
    )
    monkeypatch.setattr(
        flow, "summarize", lambda p, s: dict(within_budget=True, counts_complete=True)
    )
    state = flow.run(root)
    assert state["status"] == "completed" and state["remaining_stages"] == []
    assert calls == list(flow.STAGES)
    with pytest.raises(ValueError, match="prepared"):
        flow.run(root)


def test_nonterminal_stage_is_retained_and_stops_downstream(tmp_path, monkeypatch):
    root = tmp_path / "run"
    save_prepared(root, mock_plan(root))
    monkeypatch.setattr(flow, "execute_stage", lambda *a: dict(status="completed_with_failures"))
    with pytest.raises(ValueError, match="not cleanly completed"):
        flow.run(root)
    state = json.loads((root / flow.STATE).read_bytes())
    assert state["stage_results"][flow.STAGES[0]]["status"] == "completed_with_failures"
    assert not state["completed_stages"]


def test_budget_excess_never_claims_complete(tmp_path, monkeypatch):
    root = tmp_path / "run"
    save_prepared(root, mock_plan(root))
    monkeypatch.setattr(flow, "execute_stage", lambda *a: dict(status="completed"))
    monkeypatch.setattr(
        flow, "summarize", lambda *a: dict(within_budget=False, counts_complete=True)
    )
    with pytest.raises(ValueError, match="budget"):
        flow.run(root)
    state = json.loads((root / flow.STATE).read_bytes())
    assert (
        state["status"] == "failed_preserved_no_retry" and state["counts"]["within_budget"] is False
    )


def test_followup_configuration_preserves_domain_and_predeclares_fresh_seeds():
    repo = Path(__file__).resolve().parents[1]
    previous = yaml.safe_load(
        (repo / "configs/simulate/ar_i_m1_followup_joint_v0.1.0.yaml").read_bytes()
    )
    new = yaml.safe_load(
        (repo / "configs/simulate/ar_i_m1_independent_joint_v0.1.0.yaml").read_bytes()
    )
    for key in (
        "parameter_ranges",
        "sample_count",
        "train_count",
        "validation_count",
        "test_count",
        "design_method",
        "noisy_replicates",
        "grid_relative_tolerance",
    ):
        assert new[key] == previous[key]
    for key in ("design_seed", "noise_seed", "partition_seed"):
        assert new[key] != previous[key]
    assert len({new[k] for k in ("design_seed", "noise_seed", "partition_seed")}) == 3


def test_analysis_protocol_is_not_tuned_from_previous_outcomes():
    repo = Path(__file__).resolve().parents[1]
    for kind in ("sensitivity", "paths"):
        prior = yaml.safe_load(
            (repo / f"configs/identifiability/ar_i_m1_native_batch_{kind}_v0.1.0.yaml").read_bytes()
        )
        new = yaml.safe_load(
            (repo / f"configs/identifiability/ar_i_m1_independent_{kind}_v0.1.0.yaml").read_bytes()
        )
        ignored = {"study_id", "comparison_directory", "sensitivity_directory"}
        assert {k: v for k, v in prior.items() if k not in ignored} == {
            k: v for k, v in new.items() if k not in ignored
        }
