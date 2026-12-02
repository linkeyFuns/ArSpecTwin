"""Dataset contracts use synthetic bookkeeping arrays, not physical measurements."""

import json
from pathlib import Path

import numpy as np
import pytest
from scipy.constants import Boltzmann, elementary_charge

from arspectwin.datasets.m1_learning import (
    M1LearningDatasetConfig,
    assign_case_splits,
    build_dataset_from_records,
    load_m1_learning_dataset,
    validate_m1_learning_dataset,
    write_m1_learning_dataset,
)


def _config():
    return M1LearningDatasetConfig(
        schema_version="1.0.0",
        dataset_id="software-fixture",
        source_recovery_directory=Path("fixture"),
        train_case_ids=("base", "exposure-alias"),
        validation_case_ids=("temperature",),
        test_case_ids=("column",),
        include_noise_off=False,
        minimum_usable_pixels=4,
    )


def _fixture():
    physical = [
        [1.5, 1e10, 2e-11, 3e4, 0.0, 0.2],
        [1.5, 1e10, 2e-11, 3e4, 0.0, 0.2],
        [1.2, 1e10, 2e-11, 3e4, 0.0, 0.2],
        [1.5, 2e10, 2e-11, 3e4, 0.0, 0.2],
    ]
    ids = ["base", "exposure-alias", "temperature", "column"]
    cases = [
        dict(
            case_index=i,
            case_id=ids[i],
            truth_physical=physical[i],
            exposure_s=0.1 * (i + 1),
            status="ready",
        )
        for i in range(4)
    ]
    samples = [
        dict(
            sample_index=i,
            case_index=i // 2,
            case_id=ids[i // 2],
            draw_index=i % 2,
            noise_mode="off" if i % 2 == 0 else "shot_read",
            status="sampled",
        )
        for i in range(8)
    ]
    rows = [
        dict(
            sample_index=si,
            prior_arm=arm,
            status="converged",
            estimated_physical=[9.0, 8.0, 7.0, 6.0, 0.1, 0.2],
        )
        for si in range(8)
        for arm in ("no_prior", "weak_response_prior")
    ]
    recovery = dict(
        case_records=cases,
        sample_records=samples,
        arm_order=["no_prior", "weak_response_prior"],
        fit_rows=rows,
    )
    counts = np.arange(64, dtype=float).reshape(8, 8) + 20.0
    usable = np.ones((8, 8), dtype=bool)
    usable[3, 0] = False
    operating_arrays = dict(
        sampled_counts=counts,
        sigma_counts=np.ones_like(counts),
        usable_mask=usable,
        saturated_mask=~usable,
        bad_pixel_mask=np.zeros(8, dtype=bool),
        pixel_centers_m=np.arange(1.0, 9.0) * 1e-7,
    )
    recovery_arrays = dict(selected_mask=np.ones(8, dtype=bool), fit_masks=usable.copy())
    return recovery, operating_arrays, recovery_arrays


def test_aliases_with_identical_physics_cannot_cross_splits():
    p, _, _ = _fixture()
    config = _config().model_copy(
        update=dict(train_case_ids=("base",), validation_case_ids=("exposure-alias", "temperature"))
    )
    with pytest.raises(ValueError, match="physical group"):
        assign_case_splits(p["case_records"], config)
    labels, groups = assign_case_splits(p["case_records"], _config())
    assert labels == ["train", "train", "validation", "test"]
    assert groups[0] == groups[1] and len(set(groups)) == 3


def test_si_targets_use_truth_not_inverse_estimates_and_no_rows_are_dropped():
    p, a, r = _fixture()
    built = build_dataset_from_records(_config(), p, a, r)
    assert built.arrays["targets_SI"].shape == (8, 6)
    assert built.arrays["targets_SI"][0, 0] == pytest.approx(1.5 * elementary_charge / Boltzmann)
    assert built.arrays["targets_SI"][0, 1] == 1e10
    assert np.array_equal(
        built.arrays["source_truth_physical"][0], p["case_records"][0]["truth_physical"]
    )
    assert built.arrays["baseline_estimates_SI"][0, 0, 1] == 8.0
    assert len(built.payload["sample_records"]) == 8
    assert built.arrays["eligible_for_model"].sum() == 4
    assert not built.arrays["eligible_for_model"][::2].any()
    assert built.payload["constant_target_names"] == [
        "intrinsic_gaussian_sigma_m",
        "source_background_amplitude_W_m2_sr_m",
        "response_tilt_fraction",
        "background_slope_fraction",
    ]


def test_failed_spectrum_and_failed_inverse_are_retained_independently():
    p, a, r = _fixture()
    p["sample_records"][5]["status"] = "sample_failed"
    a["sampled_counts"][5] = np.nan
    a["sigma_counts"][5] = np.nan
    a["usable_mask"][5] = False
    r["fit_masks"][5] = False
    p["fit_rows"][3].update(status="fit_failed", estimated_physical=None)
    built = build_dataset_from_records(_config(), p, a, r)
    assert not built.arrays["eligible_for_model"][5]
    assert built.payload["sample_records"][5]["eligibility_reason"] == "source_failed"
    assert np.isnan(built.arrays["spectra_counts"][5]).all()
    assert np.isnan(built.arrays["baseline_estimates_SI"][1, 1]).all()
    assert built.arrays["eligible_for_model"][1]


def test_saved_dataset_view_has_mask_channel_and_split_isolation(tmp_path):
    p, a, r = _fixture()
    root = write_m1_learning_dataset(
        build_dataset_from_records(_config(), p, a, r), tmp_path / "dataset"
    )
    validate_m1_learning_dataset(root)
    dataset = load_m1_learning_dataset(root)
    train = dataset.view("train")
    assert train.sample_indices.tolist() == [1, 3]
    assert train.spectra_counts[1, 0] == 0.0 and not train.feature_mask[1, 0]
    assert train.raw_spectra_counts[1, 0] == a["sampled_counts"][3, 0]
    assert dataset.view("validation").sample_indices.tolist() == [5]
    assert dataset.view("test").sample_indices.tolist() == [7]
    assert train.exposure_s.tolist() == [0.1, 0.2]
    with pytest.raises(ValueError, match="exists"):
        write_m1_learning_dataset(build_dataset_from_records(_config(), p, a, r), root)
    (root / "sample-index.csv").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        validate_m1_learning_dataset(root)


def test_missing_or_unknown_case_and_duplicate_partition_are_rejected():
    p, _, _ = _fixture()
    with pytest.raises(ValueError, match="inventory"):
        assign_case_splits(
            p["case_records"], _config().model_copy(update=dict(test_case_ids=("unknown",)))
        )
    payload = _config().model_dump(mode="json")
    payload["test_case_ids"] = ["base"]
    with pytest.raises(ValueError, match="disjoint"):
        M1LearningDatasetConfig.model_validate(payload)


def test_noise_off_switch_and_insufficient_pixels_keep_all_records():
    p, a, r = _fixture()
    a["usable_mask"][7, :5] = False
    r["fit_masks"][7, :5] = False
    config = _config().model_copy(update=dict(include_noise_off=True))
    built = build_dataset_from_records(config, p, a, r)
    assert len(built.payload["sample_records"]) == 8
    assert built.arrays["eligible_for_model"].sum() == 7
    assert built.payload["sample_records"][7]["eligibility_reason"] == "insufficient_usable_pixels"
    assert built.arrays["eligible_for_model"][::2].all()


def test_validator_rejects_wrong_target_units(tmp_path):
    p, a, r = _fixture()
    root = write_m1_learning_dataset(
        build_dataset_from_records(_config(), p, a, r), tmp_path / "dataset"
    )
    path = root / "m1-learning-dataset.manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["target_units"][0] = "eV"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="target metadata"):
        validate_m1_learning_dataset(root)
