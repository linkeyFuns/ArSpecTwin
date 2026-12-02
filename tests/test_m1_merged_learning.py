"""Merge contracts use source-bound observations or nonphysical structural edits."""

import copy
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import load_m1_learning_dataset, write_m1_learning_dataset
from arspectwin.datasets.m1_merged_learning import (
    MergedLearningConfig,
    build_merged_learning_dataset,
    merge_learning_views,
)

REPO = Path(__file__).resolve().parents[1]
ORIGINAL = REPO / "reports/pre_experiment_ar_i_m1_joint_learning_dataset_v0.1.0"
NEW = REPO / "reports/pre_experiment_ar_i_m1_development_learning_v0.1.0"


pytestmark = pytest.mark.local_reports


def _existing():
    if not ORIGINAL.exists():
        pytest.skip("local source-bound dataset is not distributed")
    return load_m1_learning_dataset(ORIGINAL)


def test_duplicate_reference_rows_are_retained_not_silently_dropped():
    original = _existing()
    # Reuse only the saved reference case in a structural fixture, not generated data.
    one = copy.deepcopy(original)
    one.payload["case_records"] = original.payload["case_records"][:1]
    one.payload["sample_records"] = original.payload["sample_records"][:4]
    for k, a in one.arrays.items():
        if k not in ("feature_pixel_indices", "feature_wavelength_m", "bad_pixel_mask"):
            one.arrays[k] = a[:4].copy()
    built = merge_learning_views([original, one], "reference-alias-test")
    assert built.arrays["spectra_counts"].shape == (136, 804)
    assert built.payload["retained_reference_case_count"] == 2
    assert built.payload["retained_reference_eligible_row_count"] == 6
    assert built.payload["unique_physical_group_count"] == 33
    np.testing.assert_array_equal(
        built.arrays["spectra_counts"][:132], original.arrays["spectra_counts"]
    )


def test_nonreference_overlap_and_axis_mismatch_are_rejected():
    original = _existing()
    with pytest.raises(ValueError, match="overlap"):
        merge_learning_views([original, original], "overlap-test")
    changed = copy.deepcopy(original)
    changed.arrays["feature_wavelength_m"][0] += 1e-9
    with pytest.raises(ValueError, match="axis"):
        merge_learning_views([original, changed], "axis-test")


def test_merged_file_roundtrip_replays_source_arrays(tmp_path):
    if not NEW.exists():
        pytest.skip("development CPU generation/export is not complete")
    config = MergedLearningConfig(
        schema_version="1.2.0",
        dataset_id="merge-test",
        parent_directories=(ORIGINAL, NEW),
        include_noise_off=False,
        minimum_usable_pixels=32,
        forbidden_evaluation_directory=REPO
        / "reports/pre_experiment_ar_i_m1_frozen_evaluation_v0.1.0",
    )
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config.model_dump(mode="json")), encoding="utf-8")
    built = build_merged_learning_dataset(path)
    root = write_m1_learning_dataset(built, tmp_path / "merged")
    dataset = load_m1_learning_dataset(root)
    assert dataset.payload["sample_count"] == 200
    assert dataset.payload["unique_physical_group_count"] == 49
    assert len(dataset.view("train").sample_indices) == 114
    assert len(dataset.view("validation").sample_indices) == 18
    assert len(dataset.view("test").sample_indices) == 18


def test_parent_partition_is_preserved_without_resplitting():
    original = _existing()
    built = merge_learning_views([original], "one-source-test")
    np.testing.assert_array_equal(built.arrays["split_names"], original.arrays["split_names"])
    assert built.payload["source_binding"] == "in_memory_unbound"


def test_reference_alias_cannot_cross_partitions():
    original = _existing()
    one = copy.deepcopy(original)
    one.payload["case_records"] = original.payload["case_records"][:1]
    one.payload["sample_records"] = copy.deepcopy(original.payload["sample_records"][:4])
    for key, array in one.arrays.items():
        if key not in ("feature_pixel_indices", "feature_wavelength_m", "bad_pixel_mask"):
            one.arrays[key] = array[:4].copy()
    one.arrays["split_names"][:] = "validation"
    for row in one.payload["sample_records"]:
        row["split"] = "validation"
    with pytest.raises(ValueError, match="crosses dataset splits"):
        merge_learning_views([original, one], "reference-cross-split-test")


def test_no_parent_and_duplicate_file_parents_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="at least one parent"):
        merge_learning_views([], "empty-test")
    config = MergedLearningConfig(
        schema_version="1.2.0",
        dataset_id="duplicate-test",
        parent_directories=(ORIGINAL, ORIGINAL),
        minimum_usable_pixels=32,
        forbidden_evaluation_directory=tmp_path / "not-read",
    )
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config.model_dump(mode="json")), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate parent"):
        build_merged_learning_dataset(path)


def test_rehashed_merged_array_tamper_is_rejected(tmp_path):
    source = REPO / "reports/pre_experiment_ar_i_m1_merged_learning_v0.1.0"
    if not source.exists():
        pytest.skip("merged local artifact is not distributed")
    root = tmp_path / "merged"
    shutil.copytree(source, root)
    path = root / "m1-learning-dataset.npz"
    with np.load(path, allow_pickle=False) as saved:
        arrays = {key: saved[key].copy() for key in saved.files}
    # Deliberate structural corruption, not a new physical data source.
    arrays["spectra_counts"][1, 0] += 1
    np.savez_compressed(path, **arrays)
    manifest = root / "m1-learning-dataset.manifest.json"
    p = json.loads(manifest.read_text(encoding="utf-8"))
    p["output_hashes"][path.name] = file_sha256(path)
    manifest.write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="array replay mismatch"):
        load_m1_learning_dataset(root)
