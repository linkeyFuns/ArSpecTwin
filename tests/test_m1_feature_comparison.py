"""Controlled input ablations; observations are explicit software-only fixtures."""

import json

import numpy as np
import pytest
from test_m1_local_line_dataset import _source

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_local_lines as local
from arspectwin.learn import m1_common_ridge as numerical
from arspectwin.learn import m1_feature_comparison as run
from arspectwin.learn.m1_feature_inputs import INPUT_KINDS, assemble_feature_inputs


def test_figure_labels_follow_actual_target_order():
    assert "Response" in run.presentation.LABELS[4]
    assert "Background slope" in run.presentation.LABELS[5]


def _fixture(tmp_path, monkeypatch, *, failed=False):
    config, _ = _source(tmp_path, monkeypatch, failed=failed)
    root = local.export_local_lines(config, tmp_path / "features")
    settings = tmp_path / "comparison.json"
    settings.write_text(
        json.dumps(
            dict(
                schema_version="1.0.0",
                run_id="software-comparison",
                dataset_directory=str(root),
                frozen_common_baseline_directory=None,
                alpha_candidates=[0.01, 0.1],
                instrument_modes=["bands_only", "instrument_aware"],
                group_weight_policy="equal_physical_groups_then_equal_observations",
                selection_score="mean_group_normalized_rmse_over_six_targets",
            )
        ),
        encoding="utf-8",
    )
    return settings, root


def test_signed_input_order_joint_covariance_and_no_diagnostic_leak(tmp_path, monkeypatch):
    config, root = _fixture(tmp_path, monkeypatch)
    d = local.load_local_line_dataset(root)
    d.arrays["local_cpu_expected_rate_counts_s"][:] = 1e99
    d.arrays["fractional_local_rate_counts_s"][:] = -1e99
    view = assemble_feature_inputs(d)
    a = view.arrays
    both = view.batch("common_plus_local", "train")[0]
    np.testing.assert_array_equal(both[:, :3], view.batch("common_only", "train")[0])
    np.testing.assert_array_equal(both[:, 3:], view.batch("local_only", "train")[0])
    assert np.abs(both).max() < 1e99
    assert a["joint_covariance_counts2_s2"].shape == (20, 13, 13)
    np.testing.assert_array_equal(
        a["joint_covariance_counts2_s2"][:, :3, 3:], d.arrays["common_local_covariance_counts2_s2"]
    )
    assert "local_cpu_expected_rate_counts_s" not in a
    assert "fractional_local_rate_counts_s" not in a
    for kind in INPUT_KINDS:
        np.testing.assert_array_equal(
            view.batch(kind, "train")[3], view.batch("common_only", "train")[3]
        )
    assert config.exists()


def test_shared_eligibility_preserves_failed_slots_and_group_balance(tmp_path, monkeypatch):
    _, root = _fixture(tmp_path, monkeypatch, failed=True)
    d = local.load_local_line_dataset(root)
    v = assemble_feature_inputs(d)
    assert len(v.rows) == 20 and v.arrays["eligible_for_model"].sum() == 5
    for k in INPUT_KINDS:
        assert sum(v.batch(k, s)[0].shape[0] for s in run.SPLITS) == 5
    weights = v.arrays["train_weight"]
    assert weights.sum() == pytest.approx(1)
    for group in np.unique(v.batch("common_only", "train")[4]):
        assert weights[v.arrays["source_physical_groups"] == group].sum() == pytest.approx(1 / 3)
    d.arrays["frozen_split"][0] = "test"
    with pytest.raises(ValueError, match="identity|partition"):
        assemble_feature_inputs(d)


def test_input_qualification_cannot_silently_fill_missing_features(tmp_path, monkeypatch):
    _, root = _fixture(tmp_path, monkeypatch)
    d = local.load_local_line_dataset(root)
    i = np.flatnonzero(d.arrays["eligible_for_model"])[0]
    d.arrays["local_rate_counts_s"][i, 0] = np.nan
    with pytest.raises(ValueError, match="eligible|finite"):
        assemble_feature_inputs(d)


def test_freeze_precedes_test_and_replay_never_refits(tmp_path, monkeypatch):
    config, source = _fixture(tmp_path, monkeypatch)
    original = run._evaluate
    root = tmp_path / "comparison"

    def observe(view, models, mean, scale):
        assert (root / run.SELECTION).is_file()
        frozen = json.loads((root / run.SELECTION).read_text("utf-8"))
        assert frozen["test_evaluated_at_freeze"] is False
        assert all((root / r["path"]).is_file() for r in frozen["selected_models"].values())
        return original(view, models, mean, scale)

    monkeypatch.setattr(run, "_evaluate", observe)
    before = file_sha256(source / local.MANIFEST)
    run.run_feature_comparison(config, root)
    monkeypatch.setattr(numerical, "fit_grouped_ridge", lambda *a, **k: pytest.fail("refit"))
    run.validate_feature_comparison(root)
    p = json.loads((root / run.MANIFEST).read_text("utf-8"))
    assert p["training_fit_attempt_count"] == 12 and p["failed_candidate_count"] == 0
    assert len(p["sample_records"]) == 120
    assert p["prediction_batch_policy"] == "separate_frozen_split_batches"
    assert file_sha256(source / local.MANIFEST) == before
    for key, selected in p["selected_models"].items():
        winner = next(r for r in p["validation_candidates"][key] if r["alpha"] == selected["alpha"])
        assert winner["validation_metrics"] == p["metrics"][key]["validation"]["ridge"]
    with pytest.raises(FileExistsError):
        run.run_feature_comparison(config, root)


def test_all_candidate_failures_remain_without_dropping_rows(tmp_path, monkeypatch):
    config, _ = _fixture(tmp_path, monkeypatch)

    def fail(*a, **k):
        raise ArithmeticError("explicit software fixture failure")

    monkeypatch.setattr(numerical, "fit_grouped_ridge", fail)
    root = run.run_feature_comparison(config, tmp_path / "failed-models")
    run.validate_feature_comparison(root)
    p = json.loads((root / run.MANIFEST).read_text("utf-8"))
    assert run.inspect_feature_comparison(root)["status"] == "completed_with_failures"
    assert p["failed_candidate_count"] == 12 and len(p["sample_records"]) == 120
    assert sum(r["status"] == "model_failed" for r in p["sample_records"]) == 60
    assert all(r["error"] for h in p["validation_candidates"].values() for r in h)


def test_output_overlap_and_source_drift_reject_before_creating_output(tmp_path, monkeypatch):
    config, source = _fixture(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="overlap"):
        run.run_feature_comparison(config, source / "unsafe")
    (source / local.ARRAYS).write_bytes(b"software corruption")
    with pytest.raises(ValueError, match="hash|inventory"):
        run.run_feature_comparison(config, tmp_path / "unsafe")
    assert not (tmp_path / "unsafe").exists()


def test_partial_write_retains_input_model_and_failure_state(tmp_path, monkeypatch):
    config, _ = _fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(run, "_plot", lambda *a: (_ for _ in ()).throw(OSError("disk fixture")))
    root = tmp_path / "partial"
    with pytest.raises(OSError, match="disk fixture"):
        run.run_feature_comparison(config, root)
    assert (root / run.INPUTS).is_file() and (root / run.SELECTION).is_file()
    assert run.inspect_feature_comparison(root)["status"] == "failed"


def test_saved_prediction_tamper_is_rejected(tmp_path, monkeypatch):
    config, _ = _fixture(tmp_path, monkeypatch)
    root = run.run_feature_comparison(config, tmp_path / "comparison")
    (root / "predictions.npz").write_bytes(b"software corruption")
    with pytest.raises(ValueError, match="inventory|hash"):
        run.validate_feature_comparison(root)


def test_reference_is_read_only_and_common_arm_reproduces_it(tmp_path, monkeypatch):
    config, source = _fixture(tmp_path, monkeypatch)
    d = local.load_local_line_dataset(source)
    settings = json.loads(config.read_text("utf-8"))
    previous_config = tmp_path / "previous.json"
    previous_config.write_text(
        json.dumps(
            dict(
                schema_version="1.0.0",
                run_id="software-reference",
                dataset_directories=d.payload["config"]["source_common_band_directories"],
                alpha_candidates=settings["alpha_candidates"],
                instrument_modes=settings["instrument_modes"],
                group_weight_policy=settings["group_weight_policy"],
                selection_score=settings["selection_score"],
            )
        ),
        encoding="utf-8",
    )
    reference = run.earlier.run_common_ridge(previous_config, tmp_path / "reference")
    before = file_sha256(reference / run.earlier.MANIFEST)
    settings["frozen_common_baseline_directory"] = str(reference)
    config.write_text(json.dumps(settings), encoding="utf-8")
    root = run.run_feature_comparison(config, tmp_path / "comparison")
    p = json.loads((root / run.MANIFEST).read_text("utf-8"))
    assert p["frozen_common_reference"]["cohort_identical"] is True
    assert all(
        r["within_recorded_replay_tolerance"]
        for r in p["frozen_common_reference"]["modes"].values()
    )
    monkeypatch.setattr(numerical, "fit_grouped_ridge", lambda *a, **k: pytest.fail("refit"))
    run.validate_feature_comparison(root)
    assert file_sha256(reference / run.earlier.MANIFEST) == before


def test_test_prediction_failure_retains_error_and_all_slots(tmp_path, monkeypatch):
    config, source = _fixture(tmp_path, monkeypatch)
    data = local.load_local_line_dataset(source)
    test_rates = run.inputs_module.assemble_feature_inputs(data).batch("common_only", "test")[0]
    original = numerical.GroupedRidgeModel.predict

    def predict(self, rates, exposure, metadata):
        if rates.shape == test_rates.shape and np.array_equal(rates, test_rates):
            raise ArithmeticError("explicit test-prediction software failure")
        return original(self, rates, exposure, metadata)

    monkeypatch.setattr(numerical.GroupedRidgeModel, "predict", predict)
    root = run.run_feature_comparison(config, tmp_path / "comparison")
    run.validate_feature_comparison(root)
    p = json.loads((root / run.MANIFEST).read_text("utf-8"))
    failures = [r for r in p["sample_records"] if r["status"].startswith("prediction_failed")]
    assert len(failures) == 4 and all(r["prediction_error"] for r in failures)
    assert len(p["sample_records"]) == 120
    assert run.inspect_feature_comparison(root)["status"] == "completed_with_failures"
