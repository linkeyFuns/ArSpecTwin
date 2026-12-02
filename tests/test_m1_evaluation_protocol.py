"""Frozen-evaluation contracts; arithmetic fixtures are not physical observations."""

import json
from pathlib import Path

import numpy as np
import pytest

from arspectwin.learn.m1_evaluation_protocol import (
    evaluate_common_rows,
    freeze_evaluation,
    overlapping_rows,
    validate_protocol,
)

REPO = Path(__file__).resolve().parents[1]
CONFIG = REPO / "configs/learn/ar_i_m1_frozen_evaluation_v0.1.0.yaml"


pytestmark = pytest.mark.local_reports


def test_overlap_excludes_near_aliases_not_just_exact_float_hashes():
    # Abstract six-component vectors, not atomic/calibration/experimental values.
    old = np.ones((2, 6))
    old[1] *= 2
    new = np.vstack([old[0], old[0] + 1e-13, old[0] + 1e-6])
    np.testing.assert_array_equal(overlapping_rows(new, old, np.ones(6)), [True, True, False])
    with pytest.raises(ValueError):
        overlapping_rows(new, old, np.zeros(6))


def test_equal_group_weight_common_coverage_and_delete_group_ranking():
    truth = np.zeros((4, 6))
    predictions = np.zeros((4, 2, 6))
    predictions[:3, 0] = 1
    predictions[3, 0] = 3
    predictions[:, 1] = 2
    result = evaluate_common_rows(
        truth,
        predictions,
        np.array(["a", "a", "a", "b"]),
        np.ones(4, bool),
        np.ones(6),
        ["first", "second"],
    )
    assert result["metrics"]["first"]["score"] == pytest.approx(np.sqrt(5))
    assert result["ranking"] == ["second", "first"]
    assert len(result["leave_one_group_out"]) == 2
    assert result["pair_stability"][0]["status"] == "unstable_or_tied"
    predictions[0, 0] = np.nan
    result = evaluate_common_rows(
        truth,
        predictions,
        np.array(["a", "a", "a", "b"]),
        np.ones(4, bool),
        np.ones(6),
        ["first", "second"],
    )
    assert result["common_row_count"] == 3
    assert result["finite_prediction_row_counts"] == {"first": 3, "second": 4}
    assert result["common_row_indices"] == [1, 2, 3]


def test_no_common_rows_have_explicit_status_not_zero_error():
    result = evaluate_common_rows(
        np.zeros((2, 6)),
        np.full((2, 2, 6), np.nan),
        np.array(["a", "b"]),
        np.ones(2, bool),
        np.ones(6),
        ["x", "y"],
    )
    assert result["status"] == "no_common_evaluable_rows"
    assert result["metrics"] == {} and result["ranking"] == []


def test_freeze_real_model_identities_and_novel_cases_without_generation(tmp_path):
    if not (REPO / "reports/pre_experiment_ar_i_m1_branch_ablation_v0.1.0").exists():
        pytest.skip("local saved model dependencies are not distributed")
    root = freeze_evaluation(CONFIG, tmp_path / "evaluation")
    p = json.loads((root / "protocol.json").read_text(encoding="utf-8"))
    assert p["new_case_count"] == 8 and p["planned_observation_count"] == 36
    assert len(p["evaluation_case_ids"]) == 8 and "reference" not in p["evaluation_case_ids"]
    assert p["evaluation_policy"] == "all_novel_joint_cases_no_training_or_selection"
    assert not (root / "simulation").exists()
    validate_protocol(root)
    p["metric_policy"] = "post_hoc_changed_metric"
    (root / "protocol.json").write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="protocol"):
        validate_protocol(root)


def test_protocol_refuses_existing_directory_before_config_read(tmp_path):
    with pytest.raises(ValueError, match="exists"):
        freeze_evaluation("missing.yaml", tmp_path)
