"""Saved model integration uses real local artifacts; no replacement physical data."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.learn.saved_prediction import (
    ModelReference,
    SpectrumBatch,
    load_saved_predictor,
    run_saved_predictions,
    validate_saved_predictions,
)

REPO = Path(__file__).resolve().parents[1]
DATASET = REPO / "reports/pre_experiment_ar_i_m1_joint_learning_dataset_v0.1.0"
MODELS = {
    "pixel_ridge": REPO / "reports/pre_experiment_ar_i_m1_ridge_baseline_v0.1.0",
    "summary_ridge": REPO / "reports/pre_experiment_ar_i_m1_summary_ridge_v0.1.0",
    "branch_ablation": REPO / "reports/pre_experiment_ar_i_m1_branch_ablation_v0.1.0",
}


pytestmark = pytest.mark.local_reports


def _loaded(kind="summary_ridge"):
    if not DATASET.exists() or not MODELS[kind].exists():
        pytest.skip("source-bound local data/models are not distributed")
    predictor = load_saved_predictor(
        ModelReference(model_id=kind, kind=kind, directory=MODELS[kind])
    )
    with np.load(DATASET / "m1-learning-dataset.npz", allow_pickle=False) as a:
        # Eight actual noisy observations; no test-generated spectral/atomic values.
        indices = np.flatnonzero(a["eligible_for_model"])[:8]
        batch = SpectrumBatch(
            a["spectra_counts"][indices],
            a["feature_mask"][indices],
            a["exposure_s"][indices],
            a["feature_wavelength_m"],
            predictor.contract["wavelength_medium"],
            "detector_integrated_counts",
            predictor.contract["instrument_source_hash"],
        )
    return predictor, batch, indices


@pytest.mark.parametrize("kind", list(MODELS))
def test_frozen_predictors_need_no_truth_and_reproduce_saved_predictions(kind):
    predictor, batch, indices = _loaded(kind)
    result = predictor.predict(batch)
    if kind == "pixel_ridge":
        path, key = MODELS[kind] / "predictions.npz", "predictions_SI"
    elif kind == "summary_ridge":
        path, key = MODELS[kind] / "summaries-and-predictions.npz", "predictions_SI"
    else:
        path, key = MODELS[kind] / "branch-ablation.npz", "predictions_branch_background_SI"
    with np.load(path, allow_pickle=False) as a:
        np.testing.assert_allclose(
            result.predictions_SI / predictor.model.target_scale_SI,
            a[key][indices] / predictor.model.target_scale_SI,
            rtol=0,
            atol=1e-10,
        )
    assert len(result.records) == len(indices)
    assert all(r["status"].startswith("predicted") for r in result.records)
    assert all(r["status"] != "predicted_nonphysical" for r in result.records)


def test_per_row_failures_exclusions_and_masks_preserve_input_slots():
    predictor, batch, _ = _loaded()
    counts, mask, exposure = batch.counts.copy(), batch.usable_mask.copy(), batch.exposure_s.copy()
    exposure[0], exposure[1] = 0, np.nan
    mask[2] = False
    saturated = np.zeros_like(mask)
    saturated[3, 0] = True
    requested = np.ones(8, bool)
    requested[4] = False
    mask[5] = False
    mask[5, 0] = True
    counts[6, 0] = np.nan
    bad = replace(
        batch,
        counts=counts,
        usable_mask=mask,
        exposure_s=exposure,
        saturated_mask=saturated,
        requested=requested,
    )
    raw = counts.copy()
    result = predictor.predict(bad)
    assert [r["status"] for r in result.records[:7]] == [
        "failed_invalid_exposure",
        "failed_invalid_exposure",
        "failed_insufficient_usable_pixels",
        "failed_mask_conflict",
        "excluded_source",
        "failed_insufficient_usable_pixels",
        "failed_nonfinite_usable_counts",
    ]
    assert np.isnan(result.predictions_SI[:7]).all()
    np.testing.assert_array_equal(counts, raw)
    assert result.records[7]["status"].startswith("predicted")


def test_axes_units_medium_and_instrument_mismatch_are_global_contract_errors():
    predictor, batch, _ = _loaded()
    changes = [
        dict(wavelength_m=batch.wavelength_m + 1e-9),
        dict(wavelength_medium="vacuum"),
        dict(count_definition="counts_per_s"),
        dict(instrument_source_hash="mismatched-source"),
    ]
    for change in changes:
        with pytest.raises(ValueError, match="contract"):
            predictor.predict(replace(batch, **change))


def test_full_native_detector_axis_and_selected_axis_give_same_prediction():
    predictor, batch, indices = _loaded()
    source = json.loads((DATASET / "m1-learning-dataset.manifest.json").read_text(encoding="utf-8"))
    path = next(
        r["path"] for r in source["source_records"] if r["role"] == "joint_observation_arrays"
    )
    with np.load(path, allow_pickle=False) as a:
        native = replace(
            batch,
            counts=a["sampled_counts"][indices],
            usable_mask=a["usable_mask"][indices],
            wavelength_m=a["pixel_centers_m"],
        )
    np.testing.assert_array_equal(
        predictor.predict(native).predictions_SI, predictor.predict(batch).predictions_SI
    )


def test_nonfinite_prediction_is_retained_as_explicit_row_failure(monkeypatch):
    predictor, batch, _ = _loaded()
    monkeypatch.setattr(
        type(predictor.model), "predict", lambda self, *args: np.full((1, 6), np.nan)
    )
    result = predictor.predict(batch)
    assert len(result.records) == 8 and np.isnan(result.predictions_SI).all()
    assert {r["status"] for r in result.records} == {"failed_nonfinite_prediction"}


def test_nonphysical_estimate_is_flagged_without_clipping(monkeypatch):
    predictor, batch, _ = _loaded()
    estimate = predictor.model.target_mean_SI.copy()
    estimate[0] = -1
    monkeypatch.setattr(type(predictor.model), "predict", lambda self, *args: estimate[None, :])
    result = predictor.predict(batch)
    assert {r["status"] for r in result.records} == {"predicted_nonphysical"}
    assert np.all(result.predictions_SI[:, 0] == -1)


def test_masked_nonfinite_counts_are_not_a_row_failure():
    predictor, batch, _ = _loaded()
    counts, mask = batch.counts.copy(), batch.usable_mask.copy()
    counts[:, 0], mask[:, 0] = np.nan, False
    result = predictor.predict(replace(batch, counts=counts, usable_mask=mask))
    assert all(r["status"].startswith("predicted") for r in result.records)


def test_saved_batch_run_and_rehashed_prediction_rejection(tmp_path):
    if not all(p.exists() for p in MODELS.values()):
        pytest.skip("saved models are local research artifacts")
    config = {
        "schema_version": "1.0.0",
        "run_id": "local-inference-replay",
        "input_dataset_directory": str(DATASET),
        "models": [dict(model_id=k, kind=k, directory=str(v)) for k, v in MODELS.items()],
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    root = run_saved_predictions(path, tmp_path / "output")
    p = json.loads((root / "saved-predictions.manifest.json").read_text(encoding="utf-8"))
    assert (
        p["new_training_fit_count"]
        == p["new_physical_simulation_count"]
        == p["new_noise_draw_count"]
        == 0
    )
    with np.load(root / "saved-predictions.npz", allow_pickle=False) as a:
        assert a["predictions_SI"].shape == (132, 3, 6)
        assert np.isnan(a["predictions_SI"][::4]).all()
        arrays = {k: a[k] for k in a.files}
    assert all(len(records) == 132 for records in p["records"].values())
    validate_saved_predictions(root)
    arrays["predictions_SI"][1, 0, 0] += 100
    array_path = root / "saved-predictions.npz"
    np.savez_compressed(array_path, **arrays)
    p["output_hashes"][array_path.name] = file_sha256(array_path)
    (root / "saved-predictions.manifest.json").write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="replay mismatch"):
        validate_saved_predictions(root)


def test_prediction_cli_refuses_existing_output_before_config_read(tmp_path):
    result = CliRunner().invoke(
        app, ["simulate", "predict-m1-saved", str(tmp_path), "missing.yaml"]
    )
    assert result.exit_code == 1 and "exists" in result.output
