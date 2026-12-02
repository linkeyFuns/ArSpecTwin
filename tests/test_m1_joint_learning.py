"""Observation-only exports use explicit bookkeeping fixtures, never fabricated measurements."""

import json

import numpy as np
import pytest
import yaml
from scipy.constants import Boltzmann, elementary_charge
from test_m1_joint_design import _built
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.datasets.m1_joint_learning import (
    M1JointLearningDatasetConfig,
    build_joint_dataset_from_observations,
    build_m1_joint_learning_dataset,
)
from arspectwin.datasets.m1_learning import (
    load_m1_learning_dataset,
    validate_m1_learning_dataset,
    write_m1_learning_dataset,
)
from arspectwin.simulate.m1_operating_sweep import write_m1_operating_sweep


def _config():
    return M1JointLearningDatasetConfig(
        schema_version="1.1.0",
        dataset_id="joint-learning-fixture",
        source_joint_directory="unused-fixture",
        include_noise_off=False,
        minimum_usable_pixels=4,
    )


def _dataset():
    _, _, source = _built()
    return source, build_joint_dataset_from_observations(
        _config(),
        source.payload,
        source.arrays,
        np.ones(8, dtype=bool),
    )


def test_observation_export_has_real_truth_and_no_fictitious_baselines():
    source, built = _dataset()
    assert built.payload["schema_version"] == "1.1.0"
    assert built.payload["source_mode"] == "joint_observations_without_recovery"
    assert built.payload["baseline_arm_order"] == []
    assert built.arrays["baseline_estimates_SI"].shape == (27, 0, 6)
    assert all(r["baseline_status"] == {} for r in built.payload["sample_records"])
    for row in built.payload["sample_records"]:
        si, ci = row["sample_index"], row["case_index"]
        truth = source.payload["case_records"][ci]["truth_physical"]
        assert built.arrays["targets_SI"][si, 0] == pytest.approx(
            truth[0] * elementary_charge / Boltzmann
        )
        np.testing.assert_array_equal(built.arrays["targets_SI"][si, 1:], truth[1:])
        assert row["split"] == source.payload["joint_design"]["case_splits"][row["case_id"]]
    assert (
        built.payload["new_noise_draw_count"] == built.payload["new_optimizer_attempt_count"] == 0
    )


def test_failed_and_ideal_slots_remain_but_are_not_model_rows():
    source, built = _dataset()
    assert len(built.payload["sample_records"]) == len(source.payload["sample_records"])
    assert not built.arrays["eligible_for_model"][::3].any()
    for row in built.payload["sample_records"]:
        if row["sample_status"] == "source_failed":
            assert row["eligibility_reason"] == "source_failed"
            assert not row["eligible_for_model"]
            assert np.isnan(built.arrays["spectra_counts"][row["sample_index"]]).all()
    assert "source_failed" in {r["eligibility_reason"] for r in built.payload["sample_records"]}


def test_selected_pixels_qc_and_exposure_are_returned_without_normalizing(tmp_path):
    _, _, source = _built()
    source.arrays["usable_mask"][1, 0] = False
    source.arrays["saturated_mask"][1, 0] = True
    selected = np.array([True] * 6 + [False] * 2)
    built = build_joint_dataset_from_observations(
        _config(), source.payload, source.arrays, selected
    )
    root = write_m1_learning_dataset(built, tmp_path / "dataset")
    view = load_m1_learning_dataset(root).view("train")
    i = view.sample_indices.tolist().index(1)
    assert view.spectra_counts[i, 0] == 0 and not view.feature_mask[i, 0]
    assert view.raw_spectra_counts[i, 0] == source.arrays["sampled_counts"][1, 0]
    assert view.exposure_s[i] == 0.1
    assert not built.payload["normalization_fitted"]
    with pytest.raises(ValueError, match="exists"):
        write_m1_learning_dataset(built, root)


def test_noise_off_switch_and_physical_alias_leakage_are_checked():
    source, _ = _dataset()
    included = build_joint_dataset_from_observations(
        _config().model_copy(update=dict(include_noise_off=True)),
        source.payload,
        source.arrays,
        np.ones(8, dtype=bool),
    )
    assert included.arrays["eligible_for_model"][0]
    # Altered bookkeeping must not permit exposure/noise aliases across splits.
    source.payload["case_records"][1]["truth_physical"] = source.payload["case_records"][0][
        "truth_physical"
    ]
    source.payload["joint_design"]["case_splits"]["joint-0000"] = "test"
    with pytest.raises(ValueError, match="physical group"):
        build_joint_dataset_from_observations(
            _config(),
            source.payload,
            source.arrays,
            np.ones(8, dtype=bool),
        )


def _file_source(tmp_path):
    _, _, source = _built()
    demo = tmp_path / "demo"
    demo.mkdir()
    demo_arrays = demo / "m1-simulation-demo.npz"
    np.savez_compressed(
        demo_arrays,
        pixel_centers_m=source.arrays["pixel_centers_m"],
        selected_mask=np.ones(8, dtype=bool),
    )
    demo_manifest = demo / "m1-simulation-demo.manifest.json"
    demo_manifest.write_text(
        json.dumps(dict(output_hashes={demo_arrays.name: file_sha256(demo_arrays)})),
        encoding="utf-8",
    )
    source.payload["source_records"] = [
        dict(
            role="source_demo_manifest", path=str(demo_manifest), sha256=file_sha256(demo_manifest)
        )
    ]
    source_root = write_m1_operating_sweep(source, tmp_path / "source")
    config_path = tmp_path / "dataset.yaml"
    config = _config().model_copy(update=dict(source_joint_directory=source_root))
    config_path.write_text(yaml.safe_dump(config.model_dump(mode="json")), encoding="utf-8")
    return config_path, demo_arrays


def test_file_builder_and_standard_cli_loader_need_no_recovery(tmp_path):
    config, demo_arrays = _file_source(tmp_path)
    built = build_m1_joint_learning_dataset(config)
    root = write_m1_learning_dataset(built, tmp_path / "export")
    validate_m1_learning_dataset(root)
    assert any(r["role"] == "feature_selection_arrays" for r in built.payload["source_records"])
    result = CliRunner().invoke(app, ["simulate", "validate-m1-learning-dataset", str(root)])
    assert result.exit_code == 0, result.output
    generated = CliRunner().invoke(
        app, ["simulate", "build-m1-joint-learning-dataset", str(tmp_path / "cli"), str(config)]
    )
    assert generated.exit_code == 0, generated.output
    # Fixed selector identity is checked separately from the observation file.
    with demo_arrays.open("ab") as stream:
        stream.write(b"changed-selector")
    with pytest.raises(ValueError, match="hash"):
        validate_m1_learning_dataset(root)


def test_rehashed_output_still_cannot_change_source_observations_or_forge_a_baseline(tmp_path):
    config, _ = _file_source(tmp_path)
    root = write_m1_learning_dataset(build_m1_joint_learning_dataset(config), tmp_path / "export")
    array_path = root / "m1-learning-dataset.npz"
    with np.load(array_path, allow_pickle=False) as npz:
        arrays = {k: npz[k].copy() for k in npz.files}
    arrays["spectra_counts"][1, 1] += 1
    np.savez_compressed(array_path, **arrays)
    manifest_path = root / "m1-learning-dataset.manifest.json"
    p = json.loads(manifest_path.read_text(encoding="utf-8"))
    p["output_hashes"][array_path.name] = file_sha256(array_path)
    manifest_path.write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="source array"):
        validate_m1_learning_dataset(root)
    p["baseline_arm_order"] = ["invented"]
    manifest_path.write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="baseline"):
        validate_m1_learning_dataset(root)


def test_new_generation_cli_refuses_existing_directory_before_config_read(tmp_path):
    result = CliRunner().invoke(
        app,
        [
            "simulate",
            "build-m1-joint-learning-dataset",
            str(tmp_path),
            str(tmp_path / "missing.yaml"),
        ],
    )
    assert result.exit_code == 1 and "already exists" in result.output
