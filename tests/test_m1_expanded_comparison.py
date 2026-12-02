"""Fixed-scale comparisons: arithmetic fixtures are not physical observations."""

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic import file_sha256
from arspectwin.learn.m1_expanded_comparison import (
    compare_splits,
    validate_expanded_comparison,
)

REPO = Path(__file__).resolve().parents[1]
SOURCE = REPO / "reports/pre_experiment_ar_i_m1_expanded_comparison_v0.1.0"


pytestmark = pytest.mark.local_reports


def test_comparison_uses_one_scale_equal_group_weight_and_retains_missing_rows():
    # Abstract targets/errors; no synthetic atomic or experimental constants.
    truth = np.zeros((5, 6))
    predicted = np.ones((5, 2, 6))
    predicted[:, 1] = 0.5
    predicted[2, 1] = np.nan
    result = compare_splits(
        truth,
        predicted,
        np.array(["a", "a", "b", "c", "d"]),
        np.array(["validation", "validation", "validation", "test", "test"]),
        np.array([True, True, True, True, False]),
        np.full(6, 2.0),
        ["old", "new"],
        [("ridge", "old", "new")],
    )
    val = result["validation"]
    assert val["common_row_count"] == 2
    assert val["finite_prediction_row_counts"] == {"old": 3, "new": 2}
    assert val["metrics"]["old"]["score"] == pytest.approx(0.5)
    assert val["metrics"]["new"]["score"] == pytest.approx(0.25)
    assert val["paired_changes"][0]["score_change_new_minus_old"] == pytest.approx(-0.25)
    assert val["paired_changes"][0]["rmse_change_percent"] == [-50.0] * 6
    assert result["test"]["requested_row_count"] == 1


def test_no_common_rows_do_not_create_fake_improvement():
    result = compare_splits(
        np.zeros((1, 6)),
        np.full((1, 2, 6), np.nan),
        np.array(["a"]),
        np.array(["test"]),
        np.ones(1, bool),
        np.ones(6),
        ["old", "new"],
        [("ridge", "old", "new")],
    )
    assert result["test"]["status"] == "no_common_evaluable_rows"
    assert result["test"]["paired_changes"] == []


def test_actual_comparison_rejects_rehashed_metric_tampering(tmp_path):
    if not SOURCE.exists():
        pytest.skip("expanded models/comparison are not built locally")
    root = tmp_path / "comparison"
    shutil.copytree(SOURCE, root)
    path = root / "expanded-comparison.manifest.json"
    p = json.loads(path.read_text(encoding="utf-8"))
    assert p["new_training_fit_count"] == 0
    assert p["statistics"]["test"]["common_row_count"] == 18
    assert p["statistics"]["test"]["common_group_count"] == 6
    p["statistics"]["test"]["metrics"]["new_pixel"]["score"] += 0.1
    path.write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="replay mismatch"):
        validate_expanded_comparison(root)
    # Report and metric hashes alone are not sufficient provenance.
    assert file_sha256(path).startswith("sha256:")
