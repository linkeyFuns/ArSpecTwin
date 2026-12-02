"""Incremental training contracts use existing algebraic software-only fixtures."""

import copy
import json
from pathlib import Path

import numpy as np
import pytest
from test_m1_local_line_dataset import _source

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_local_lines as local
from arspectwin.learn import m1_common_ridge as numerical
from arspectwin.learn.m1_feature_inputs import INPUT_KINDS, assemble_feature_inputs
from workflows import run_intake_ridge as run
from workflows import run_learning_intake as intake


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    base = tmp_path_factory.mktemp("software-intake")
    with pytest.MonkeyPatch.context() as patch:
        cfg, _ = _source(base, patch)
        local_root = local.export_local_lines(cfg, base / "local")
        data = assemble_feature_inputs(local.load_local_line_dataset(local_root))
    root = base / "intake"
    root.mkdir()
    np.savez_compressed(root / intake.ARRAYS, **data.arrays)
    intake.write(
        root / "learning-input-schema.json",
        dict(input_array_keys=list(data.arrays), payload=data.payload),
    )
    intake.write(root / "learning-row-index.json", dict(records=data.rows))
    intake.write(root / intake.STATE, dict(status="completed"))
    parent = json.loads((local_root / local.MANIFEST).read_bytes())
    intake.write(
        root / intake.MANIFEST,
        dict(
            method=intake.METHOD,
            status="completed",
            output_hashes=intake.inventory(root),
            state_sha256=file_sha256(root / intake.STATE),
            source_bindings=parent["source_bindings"],
            summary=data.payload,
        ),
    )
    return root, data


@pytest.fixture
def config(tmp_path, source):
    root, data = source
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            dict(
                schema_version="1.0.0",
                run_id="software-intake-ridge",
                dataset_directory=str(root),
                alpha_candidates=[0.01, 0.1],
                instrument_modes=["bands_only", "instrument_aware"],
                group_weight_policy="equal_physical_groups_then_equal_observations",
                selection_score="mean_group_normalized_rmse_over_six_targets",
                expected_sample_count=data.payload["sample_count"],
                expected_physical_group_count=data.payload["physical_group_count"],
                expected_eligible_split_counts=data.payload["eligible_split_counts"],
                expected_feature_counts=data.payload["feature_counts"],
            )
        ),
        encoding="utf-8",
    )
    return path


def test_test_access_is_after_model_freeze_and_saved_check_never_refits(
    tmp_path, monkeypatch, config, source
):
    root = run.freeze(config, tmp_path / "models")
    original = run.paired._evaluate

    def evaluate(*args):
        selection = json.loads((root / run.SELECTION).read_bytes())
        assert selection["test_evaluated_at_freeze"] is False
        assert len(selection["selected_models"]) == 6
        assert all((root / r["path"]).exists() for r in selection["selected_models"].values())
        return original(*args)

    monkeypatch.setattr(run.paired, "_evaluate", evaluate)
    monkeypatch.setattr(local, "build_local_line_dataset", lambda *a: pytest.fail("reprojection"))
    before = file_sha256(source[0] / intake.MANIFEST)
    run.train(root)
    monkeypatch.setattr(numerical, "fit_grouped_ridge", lambda *a: pytest.fail("refit"))
    run.verify(root)
    p = json.loads((root / run.MANIFEST).read_bytes())
    assert p["training_fit_attempt_count"] == 12
    assert p["failed_candidate_count"] == 0
    assert len(p["sample_records"]) == 6 * source[1].payload["sample_count"]
    assert p["cohort"]["eligible_split_counts"] == source[1].payload["eligible_split_counts"]
    assert file_sha256(source[0] / intake.MANIFEST) == before
    for arm, chosen in p["selected_models"].items():
        winner = min(p["validation_candidates"][arm], key=lambda r: r["validation_score"])
        assert chosen["alpha"] == winner["alpha"]
        assert winner["validation_metrics"] == p["metrics"][arm]["validation"]["ridge"]
    with pytest.raises(FileExistsError):
        run.train(root)


def test_nontraining_targets_cannot_change_fitted_transform(source):
    data = source[1]
    changed = copy.deepcopy(data)
    mask = changed.arrays["frozen_split"] != "train"
    changed.arrays["targets_SI"][mask] *= 1e6
    for kind in INPUT_KINDS:
        a = numerical.training_transform(*data.batch(kind, "train"), "instrument_aware", 0.1)
        b = numerical.training_transform(*changed.batch(kind, "train"), "instrument_aware", 0.1)
        for key in a.arrays():
            np.testing.assert_array_equal(a.arrays()[key], b.arrays()[key])


def test_failed_candidates_and_excluded_slots_remain(tmp_path, monkeypatch, config, source):
    root = run.freeze(config, tmp_path / "failed-models")

    def fail(*args, **kwargs):
        raise ArithmeticError("software-only candidate failure")

    monkeypatch.setattr(numerical, "fit_grouped_ridge", fail)
    run.train(root)
    run.verify(root)
    p = json.loads((root / run.MANIFEST).read_bytes())
    assert run.inspect(root)["status"] == "completed_with_failures"
    assert p["failed_candidate_count"] == 12
    assert len(p["sample_records"]) == 6 * len(source[1].rows)
    assert sum(r["status"] == "model_failed" for r in p["sample_records"]) == 60
    assert all(r["error"] for h in p["validation_candidates"].values() for r in h)


def test_source_drift_rejected_before_claim(tmp_path, config):
    root = run.freeze(config, tmp_path / "drift")
    config.write_text(config.read_text("utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        run.train(root)
    assert not (root / run.CLAIM).exists()


def test_output_overlap_and_expected_inventory_rejected(tmp_path, config, source):
    with pytest.raises(ValueError, match="overlap"):
        run.freeze(config, source[0] / "unsafe")
    settings = json.loads(config.read_bytes())
    settings["expected_sample_count"] += 1
    config.write_text(json.dumps(settings), encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        run.freeze(config, tmp_path / "unsafe")
    assert not (tmp_path / "unsafe").exists()


def test_partial_report_failure_preserves_frozen_models_and_error(tmp_path, monkeypatch, config):
    root = run.freeze(config, tmp_path / "partial")
    monkeypatch.setattr(
        run.report, "plot", lambda *a: (_ for _ in ()).throw(OSError("disk fixture"))
    )
    with pytest.raises(OSError, match="disk fixture"):
        run.train(root)
    assert run.inspect(root)["status"] == "failed"
    assert (root / run.SELECTION).exists() and list(root.glob("model.*.npz"))
    with pytest.raises(FileExistsError):
        run.train(root)


def test_saved_prediction_tamper_rejected(tmp_path, config):
    root = run.freeze(config, tmp_path / "tamper")
    run.train(root)
    (root / "predictions.npz").write_bytes(b"software corruption")
    with pytest.raises(ValueError, match="hash|inventory"):
        run.verify(root)


def test_actual_protocol_reuses_prior_candidates_without_test_tuning():
    path = Path("configs/learn/ar_i_m1_intake_ridge_v0.1.0.yaml")
    c = run.config(path.resolve())
    assert c.alpha_candidates == (0.0001, 0.001, 0.01, 0.1, 1.0, 10.0)
    assert c.expected_sample_count == 192 and c.expected_physical_group_count == 29
    assert c.expected_eligible_split_counts == dict(train=66, validation=15, test=15)
