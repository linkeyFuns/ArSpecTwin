"""Replay compatibility checks use algebraic fixtures, not physical data."""

import json

import numpy as np
import pytest
from test_m1_common_ridge_run import _source

from arspectwin.atomic import file_sha256
from arspectwin.learn import m1_common_ridge as numerical
from arspectwin.learn import m1_common_ridge_replay as replay
from arspectwin.learn import m1_common_ridge_run as runner


def test_metric_roundoff_uses_target_scale_and_rejects_material_changes():
    left = dict(
        sample_count=9,
        group_count=3,
        mae_SI=[1.0] * 6,
        rmse_SI=[2.0] * 6,
        normalized_rmse=[0.2] * 6,
        r2=[-100.0, None, 0.1, 0.2, 0.3, 0.4],
        score=0.2,
    )
    right = json.loads(json.dumps(left))
    right["mae_SI"][1] += 1e-7
    right["r2"][0] += 1e-12
    scale = np.array([1.0, 1e9, 1e-12, 1.0, 1.0, 1.0])
    assert replay.metric_roundoff(left, right, scale) < 1e-10
    right["normalized_rmse"][0] += 1e-3
    with pytest.raises(ValueError, match="roundoff"):
        replay.metric_roundoff(left, right, scale)
    right = json.loads(json.dumps(left))
    right["r2"][1] = 0.0
    with pytest.raises(ValueError, match="null"):
        replay.metric_roundoff(left, right, scale)
    right = json.loads(json.dumps(left))
    right["sample_count"] = 8
    with pytest.raises(ValueError, match="inventory"):
        replay.metric_roundoff(left, right, scale)


def test_read_only_replay_retains_legacy_check_and_never_refits(tmp_path, monkeypatch):
    config, _ = _source(tmp_path, monkeypatch)
    root = runner.run_common_ridge(config, tmp_path / "baseline")
    before = {str(p): file_sha256(p) for p in root.rglob("*") if p.is_file()}
    monkeypatch.setattr(
        numerical, "fit_grouped_ridge", lambda *args: pytest.fail("replay refitted")
    )
    original = runner.validate_common_ridge

    def injected_legacy_comparison(directory):
        original(directory)  # Exercise every original integrity check first.
        raise ValueError("selected validation metric mismatch")

    monkeypatch.setattr(runner, "validate_common_ridge", injected_legacy_comparison)
    out = replay.write_replay_report(root, tmp_path / "replay")
    payload = json.loads((out / replay.MANIFEST).read_text("utf-8"))
    assert payload["status"] == "passed"
    assert payload["legacy_validator"]["status"] == "exact_batch_metric_comparison_failed"
    assert payload["new_training_fit_count"] == payload["new_cpu_propagation_count"] == 0
    assert payload["new_noise_draw_count"] == 0
    assert all(x["selection_batch_exact_replay"] for x in payload["models"].values())
    assert before == {str(p): file_sha256(p) for p in root.rglob("*") if p.is_file()}
    with pytest.raises(FileExistsError):
        replay.write_replay_report(root, out)
    with pytest.raises(ValueError, match="overlap"):
        replay.write_replay_report(root, root / "unsafe")
    with pytest.raises(ValueError, match="overlap"):
        replay.write_replay_report(root, root.parent)

    def unrelated_failure(directory):
        raise ValueError("baseline prediction metric/status replay mismatch")

    monkeypatch.setattr(runner, "validate_common_ridge", unrelated_failure)
    with pytest.raises(ValueError, match="prediction metric/status"):
        replay.write_replay_report(root, tmp_path / "bad-replay")
    assert not (tmp_path / "bad-replay").exists()


def test_successful_legacy_validator_also_gets_selection_batch_check(tmp_path, monkeypatch):
    config, _ = _source(tmp_path, monkeypatch)
    root = runner.run_common_ridge(config, tmp_path / "baseline")
    monkeypatch.setattr(
        numerical, "fit_grouped_ridge", lambda *args: pytest.fail("replay refitted")
    )
    result = replay.check_common_ridge_batches(root)
    assert result["legacy_validator"]["status"] == "passed"
    assert len(result["models"]) == 2
    assert all(x["prediction_normalized_max_delta"] == 0 for x in result["models"].values())
