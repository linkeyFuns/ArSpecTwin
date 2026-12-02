"""Algebraic learning fixtures are not atomic or experimental measurements."""

import json
from dataclasses import replace

import numpy as np
import pytest
import yaml
from test_m1_joint_learning import _file_source
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.datasets.m1_joint_learning import build_m1_joint_learning_dataset
from arspectwin.datasets.m1_learning import load_m1_learning_dataset, write_m1_learning_dataset
from arspectwin.learn.m1_ridge import (
    RidgeModel,
    fit_ridge,
    group_metrics,
    run_m1_ridge,
    select_ridge,
    validate_m1_ridge,
)


def _algebra():
    rng = np.random.default_rng(42)
    counts = rng.uniform(10, 100, (18, 5))
    mask = np.ones_like(counts, dtype=bool)
    exposure = np.linspace(0.1, 0.2, 18)
    targets = rng.uniform(1, 3, (18, 6))
    return counts, mask, exposure, targets


def test_training_only_scaling_mask_invariance_and_exposure_contract():
    counts, mask, exposure, targets = _algebra()
    mask[0, 0] = False
    counts[0, 0] = np.nan
    model = fit_ridge(counts, mask, exposure, targets, 1.0)
    np.testing.assert_allclose(model.target_mean_SI, targets.mean(axis=0))
    np.testing.assert_allclose(model.target_scale_SI, targets.std(axis=0))
    first = model.predict(counts, mask, exposure)
    counts[0, 0] = 1e200
    np.testing.assert_array_equal(first, model.predict(counts, mask, exposure))
    saved = model.feature_mean.copy()
    model.predict(counts * 1e3, mask, exposure)
    np.testing.assert_array_equal(saved, model.feature_mean)
    with pytest.raises(ValueError, match="exposure"):
        model.predict(counts, mask, np.zeros(18))
    with pytest.raises(ValueError, match="usable"):
        model.predict(np.full_like(counts, np.nan), np.ones_like(mask), exposure)


def test_ridge_matches_primal_golden_and_roundtrips():
    counts, mask, exposure, targets = _algebra()
    model = fit_ridge(counts, mask, exposure, targets, 0.5)
    x = model.features(counts, mask, exposure)
    y = (targets - model.target_mean_SI) / model.target_scale_SI
    golden = np.linalg.solve(x.T @ x + 0.5 * np.eye(x.shape[1]), x.T @ y)
    np.testing.assert_allclose(model.coefficients, golden, rtol=1e-10, atol=1e-10)
    copy = RidgeModel.from_arrays(model.arrays())
    np.testing.assert_array_equal(
        copy.predict(counts, mask, exposure), model.predict(counts, mask, exposure)
    )


def test_constant_features_allowed_constant_targets_rejected():
    counts, mask, exposure, targets = _algebra()
    counts[:, 0] = 0
    mask[:, 1] = False
    exposure[:] = 0.1
    assert np.isfinite(fit_ridge(counts, mask, exposure, targets, 1).coefficients).all()
    targets[:, 2] = 1
    with pytest.raises(ValueError, match="constant target"):
        fit_ridge(counts, mask, exposure, targets, 1)


def test_unconstrained_predictions_are_not_silently_clipped():
    counts, mask, exposure, targets = _algebra()
    model = fit_ridge(counts, mask, exposure, targets, 1)
    mean = -np.ones(6)
    altered = replace(model, target_mean_SI=mean, coefficients=np.zeros_like(model.coefficients))
    np.testing.assert_array_equal(altered.predict(counts, mask, exposure), np.full((18, 6), -1.0))


def test_group_metrics_do_not_count_replicates_as_independent_cases():
    truth = np.ones((3, 6))
    predictions = np.vstack([np.zeros((2, 6)), np.full((1, 6), 3.0)])
    m = group_metrics(truth, predictions, np.ones(6), np.array(["a", "a", "b"]))
    np.testing.assert_allclose(m["rmse_SI"], np.sqrt(2.5))
    assert m["group_count"] == 2 and m["sample_count"] == 3
    assert m["r2"] == [None] * 6


def test_selection_does_not_accept_or_use_test_labels():
    counts, mask, exposure, targets = _algebra()
    train = (counts[:12], mask[:12], exposure[:12], targets[:12])
    validation = (counts[12:], mask[12:], exposure[12:], targets[12:])
    model, records = select_ridge(train, validation, np.arange(6).astype(str), (0.1, 1, 10))
    assert len(records) == 3
    assert model.alpha == min(records, key=lambda r: r["validation_score"])["alpha"]


def test_file_workflow_preserves_slots_binds_sources_and_cli(tmp_path):
    config, _ = _file_source(tmp_path)
    dataset_root = write_m1_learning_dataset(
        build_m1_joint_learning_dataset(config), tmp_path / "dataset"
    )
    config_path = tmp_path / "learn.yaml"
    config_path.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                run_id="software-fixture",
                dataset_directory=str(dataset_root),
                alpha_candidates=[0.1, 1.0],
            )
        ),
        encoding="utf-8",
    )
    root = run_m1_ridge(config_path, tmp_path / "result")
    validate_m1_ridge(root)
    p = json.loads((root / "m1-ridge.manifest.json").read_text(encoding="utf-8"))
    dataset = load_m1_learning_dataset(dataset_root)
    with np.load(root / "predictions.npz", allow_pickle=False) as a:
        excluded = ~dataset.arrays["eligible_for_model"]
        assert a["predictions_SI"].shape == (27, 6)
        assert np.isnan(a["predictions_SI"][excluded]).all()
    assert len(p["sample_records"]) == 27
    assert all(
        r["status"].startswith("excluded_")
        for r in p["sample_records"]
        if not dataset.arrays["eligible_for_model"][r["sample_index"]]
    )
    assert p["selection_uses_test"] is False
    assert p["scaling_fit_split"] == "train"
    result = CliRunner().invoke(app, ["simulate", "validate-m1-ridge", str(root)])
    assert result.exit_code == 0, result.output
    with pytest.raises(ValueError, match="exists"):
        run_m1_ridge(tmp_path / "missing.yaml", root)
    model_path = root / "model.npz"
    saved_bytes = model_path.read_bytes()
    with np.load(model_path, allow_pickle=False) as a:
        changed = {k: a[k] for k in a.files}
    changed["coefficients"][0, 0] += 1
    np.savez_compressed(model_path, **changed)
    original_manifest = (root / "m1-ridge.manifest.json").read_bytes()
    p["output_hashes"]["model.npz"] = file_sha256(model_path)
    (root / "m1-ridge.manifest.json").write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="normal-equation"):
        validate_m1_ridge(root)
    model_path.write_bytes(saved_bytes)
    (root / "m1-ridge.manifest.json").write_bytes(original_manifest)
    with (root / "model.npz").open("ab") as stream:
        stream.write(b"tamper")
    with pytest.raises(ValueError, match="hash"):
        validate_m1_ridge(root)


def test_cli_refuses_overwrite_before_missing_config(tmp_path):
    result = CliRunner().invoke(
        app, ["simulate", "train-m1-ridge", str(tmp_path), str(tmp_path / "missing")]
    )
    assert result.exit_code == 1 and "exists" in result.output
