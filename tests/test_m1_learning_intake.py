"""Intake contracts use explicit algebraic fixtures, not physical source data."""

import copy
import json
from pathlib import Path

import numpy as np
import pytest
from test_m1_local_line_dataset import _source

from arspectwin.datasets import m1_learning_intake as intake
from arspectwin.datasets import m1_local_lines as local
from arspectwin.learn.m1_feature_inputs import INPUT_KINDS
from workflows import run_learning_intake as workflow


def _views(tmp_path, monkeypatch, failed=False):
    cfg, common_root = _source(tmp_path, monkeypatch, failed=failed)
    root = local.export_local_lines(cfg, tmp_path / "local")
    dataset = intake.load_saved_local(root)
    common = intake.load_saved_common(common_root)
    duplicate = copy.deepcopy(dataset)
    duplicate.payload["config"]["source_common_band_directories"] = [str(tmp_path / "alias")]
    return root, common_root, [common, copy.deepcopy(common)], [dataset, duplicate]


def test_join_preserves_original_values_labels_and_all_slots(tmp_path, monkeypatch):
    _, common_root, common, parents = _views(tmp_path, monkeypatch)
    original = parents[0].arrays["local_rate_counts_s"].copy()
    view = intake.join_learning_inputs(
        common, [common_root, tmp_path / "alias"], ["software-context"] * 2, parents
    )
    assert view.payload["sample_count"] == 40
    np.testing.assert_array_equal(view.arrays["local_only_rate_counts_s"][:20], original)
    np.testing.assert_array_equal(view.arrays["targets_SI"][:20], parents[0].arrays["targets_SI"])
    assert view.arrays["source_dataset_index"][20] == 1
    assert view.rows[20]["global_sample_index"] == 20
    assert view.rows[20]["cross_source_duplicate_of_global_index"] == 0
    assert view.arrays["eligible_for_model"].sum() == 10
    assert not view.arrays["eligible_for_model"][20:].any()
    for kind in INPUT_KINDS:
        assert sum(view.batch(kind, split)[0].shape[0] for split in intake.SPLITS) == 10


def test_failed_rows_retained_and_group_weights_train_only(tmp_path, monkeypatch):
    _, common_root, common, parents = _views(tmp_path, monkeypatch, failed=True)
    view = intake.join_learning_inputs(
        common, [common_root, tmp_path / "alias"], ["software-context"] * 2, parents
    )
    assert len(view.rows) == 40 and view.arrays["eligible_for_model"].sum() == 5
    weights = view.arrays["train_weight"]
    assert weights.sum() == pytest.approx(1)
    assert np.all(weights[view.arrays["frozen_split"] != "train"] == 0)
    assert any(r["local_feature_row_status"] == "upstream_failed" for r in view.rows)


@pytest.mark.parametrize("mismatch", ["values", "truth", "catalog", "geometry", "source_order"])
def test_join_rejects_incompatible_or_misaligned_inputs(tmp_path, monkeypatch, mismatch):
    _, common_root, common, parents = _views(tmp_path, monkeypatch)
    if mismatch == "values":
        parents[1].arrays["common_band_rate_counts_s"][0, 0] += 1
    elif mismatch == "truth":
        parents[1].arrays["targets_SI"][0, 0] += 1
    elif mismatch == "catalog":
        parents[1].payload["catalog"]["line_ids"][0] = "different-software-catalog"
    elif mismatch == "geometry":
        parents[1].payload["config"]["core_fraction"] = 0.3
    else:
        parents[1].payload["config"]["source_common_band_directories"] = [str(common_root)]
    with pytest.raises(ValueError):
        intake.join_learning_inputs(
            common, [common_root, tmp_path / "alias"], ["software-context"] * 2, parents
        )


def test_saved_feature_loader_does_not_reproject(tmp_path, monkeypatch):
    root, common_root, _, _ = _views(tmp_path, monkeypatch)
    monkeypatch.setattr(
        local, "build_local_line_dataset", lambda *a: pytest.fail("old local reproject")
    )
    monkeypatch.setattr(
        intake.common, "build_common_band_dataset", lambda *a: pytest.fail("old common reproject")
    )
    saved = intake.load_saved_local(root)
    assert saved.payload["sample_count"] == 20
    assert intake.load_saved_common(common_root).payload["sample_count"] == 20


def test_learning_input_whitelist_excludes_expectation_and_ablation(tmp_path, monkeypatch):
    _, common_root, common, parents = _views(tmp_path, monkeypatch)
    for p in parents:
        p.arrays["local_cpu_expected_rate_counts_s"] = np.full((20, 10), 1e99)
        p.arrays["fractional_local_rate_counts_s"] = np.full((20, 10), -1e99)
    view = intake.join_learning_inputs(
        common, [common_root, tmp_path / "alias"], ["software-context"] * 2, parents
    )
    assert all("expected" not in k and "fractional" not in k for k in view.arrays)
    assert np.abs(view.batch("common_plus_local", "train")[0]).max() < 1e99


def test_freeze_protocol_matches_current_configs_without_result_tuning():
    root = Path(__file__).resolve().parents[1]
    p = workflow.protocol(
        root / "configs/datasets/ar_i_m1_learning_intake_v0.1.0.yaml",
        root / "reports/m1_learning_intake_20261005_v0.1.0",
    )
    assert p["config"]["expected_sample_count"] == 192
    assert p["config"]["expected_physical_group_count"] == 29
    assert p["stages"] == ["common-101", "common-104", "local-new", "learning-inputs"]
    assert p["model_training_performed"] is False


def test_failure_and_drift_do_not_auto_resume(tmp_path, monkeypatch):
    source = tmp_path / "source.txt"
    source.write_text("software fixture", encoding="utf-8")
    plan = dict(
        method=workflow.METHOD,
        directory=str(tmp_path / "run"),
        stages=["a", "b"],
        source_bindings=[workflow.pin(source)],
        config={},
    )
    root = tmp_path / "run"
    root.mkdir()
    workflow.write(root / workflow.PLAN, plan)

    def fail(*a):
        raise RuntimeError("software stage failure")

    monkeypatch.setattr(workflow, "execute_stage", fail)
    with pytest.raises(RuntimeError):
        workflow.run(root)
    state = json.loads((root / workflow.STATE).read_bytes())
    assert state["status"] == "failed" and state["remaining_stages"] == ["a", "b"]
    with pytest.raises(FileExistsError):
        workflow.run(root)


def test_source_drift_blocks_claim(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("software fixture", encoding="utf-8")
    root = tmp_path / "run"
    root.mkdir()
    plan = dict(
        method=workflow.METHOD,
        directory=str(root),
        stages=["a"],
        source_bindings=[workflow.pin(source)],
    )
    workflow.write(root / workflow.PLAN, plan)
    source.write_text("changed fixture", encoding="utf-8")
    with pytest.raises(ValueError):
        workflow.run(root)
    assert not (root / workflow.CLAIM).exists()
