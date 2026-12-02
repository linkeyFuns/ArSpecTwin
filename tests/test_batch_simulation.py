from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from arspectwin.simulate import (
    BatchForwardOutput,
    BatchQCPolicy,
    BatchSampleStatus,
    ParameterDesign,
    ParameterRange,
    batch_sample_detector_masks,
    load_batch_artifact_arrays,
    run_batch_simulation,
    sample_parameter_design,
    validate_batch_artifacts,
    write_batch_dataset,
)


def _design() -> ParameterDesign:
    return sample_parameter_design(
        (ParameterRange("synthetic_x", 0.0, 1.0),),
        8,
        method="sobol",
        seed=17,
    )


def test_batch_is_reproducible_for_same_seed_and_changes_for_different_seed() -> None:
    design = _design()

    def forward(parameters: dict[str, float], rng: np.random.Generator) -> BatchForwardOutput:
        return BatchForwardOutput(values=np.array([parameters["synthetic_x"], rng.normal()]))

    first = run_batch_simulation(
        design,
        forward,
        dataset_id="synthetic-reproducibility",
        tier="tiny",
        purpose="unit test only",
        forward_model_id="synthetic-function",
        input_identity={"fixture": "synthetic"},
        random_seed=123,
    )
    second = run_batch_simulation(
        design,
        forward,
        dataset_id="synthetic-reproducibility",
        tier="tiny",
        purpose="unit test only",
        forward_model_id="synthetic-function",
        input_identity={"fixture": "synthetic"},
        random_seed=123,
    )
    changed = run_batch_simulation(
        design,
        forward,
        dataset_id="synthetic-reproducibility",
        tier="tiny",
        purpose="unit test only",
        forward_model_id="synthetic-function",
        input_identity={"fixture": "synthetic"},
        random_seed=124,
    )

    np.testing.assert_array_equal(first.outputs, second.outputs)
    assert first.content_sha256 == second.content_sha256
    assert [record.sample_seed for record in first.records] == [
        record.sample_seed for record in second.records
    ]
    assert not np.array_equal(first.outputs, changed.outputs)
    assert first.content_sha256 != changed.content_sha256


def test_batch_preserves_model_failures_without_dropping_parameter_rows() -> None:
    design = _design()

    def forward(parameters: dict[str, float], rng: np.random.Generator) -> BatchForwardOutput:
        del rng
        if parameters["synthetic_x"] > 0.5:
            raise RuntimeError("synthetic deliberate failure")
        return BatchForwardOutput(values=np.array([parameters["synthetic_x"]]))

    result = run_batch_simulation(
        design,
        forward,
        dataset_id="synthetic-failure-preservation",
        tier="tiny",
        purpose="unit test only",
        forward_model_id="synthetic-function",
        input_identity={"fixture": "synthetic"},
        random_seed=1,
    )

    assert len(result.records) == design.values.shape[0]
    failed = [
        record for record in result.records if record.status is BatchSampleStatus.MODEL_FAILED
    ]
    assert failed
    assert all(record.error_type == "RuntimeError" for record in failed)
    assert all("deliberate failure" in (record.error_message or "") for record in failed)
    for record in failed:
        assert np.isnan(result.outputs[record.sample_index]).all()
        assert not result.saturated_mask_available[record.sample_index]
        assert not result.bad_pixel_mask_available[record.sample_index]
        assert not result.cosmic_ray_mask_available[record.sample_index]


def test_batch_qc_retains_flagged_output_and_distinguishes_failure_status() -> None:
    design = sample_parameter_design(
        (ParameterRange("synthetic_x", 0.0, 1.0),), method="lhs", sample_count=2, seed=3
    )

    def forward(parameters: dict[str, float], rng: np.random.Generator) -> BatchForwardOutput:
        del parameters, rng
        return BatchForwardOutput(
            values=np.array([1.0, 2.0]),
            saturated_mask=np.array([False, True]),
            bad_pixel_mask=np.array([True, False]),
        )

    result = run_batch_simulation(
        design,
        forward,
        dataset_id="synthetic-qc",
        tier="tiny",
        purpose="unit test only",
        forward_model_id="synthetic-function",
        input_identity={"fixture": "synthetic"},
        random_seed=2,
        qc_policy=BatchQCPolicy(max_saturated_fraction=0.0, max_bad_pixel_fraction=1.0),
    )

    assert all(record.status is BatchSampleStatus.QC_FAILED for record in result.records)
    assert all("saturated_fraction_exceeded" in record.qc_flags for record in result.records)
    assert all("bad_pixels_present" in record.qc_flags for record in result.records)
    assert np.isfinite(result.outputs).all()
    assert result.saturated_masks.shape == result.outputs.shape
    assert result.bad_pixel_masks.shape == result.outputs.shape
    assert result.cosmic_ray_masks.shape == result.outputs.shape
    assert np.all(result.saturated_mask_available)
    assert np.all(result.bad_pixel_mask_available)
    assert not np.any(result.cosmic_ray_mask_available)
    assert np.all(result.saturated_masks[:, 1])
    assert np.all(result.bad_pixel_masks[:, 0])


def test_batch_writer_emits_arrays_manifest_and_data_card_without_overwrite(tmp_path: Path) -> None:
    design = _design()

    def forward(parameters: dict[str, float], rng: np.random.Generator) -> BatchForwardOutput:
        del rng
        return BatchForwardOutput(
            values=np.array([parameters["synthetic_x"]]),
            saturated_mask=np.array([False]),
            bad_pixel_mask=np.array([False]),
            cosmic_ray_mask=np.array([False]),
        )

    result = run_batch_simulation(
        design,
        forward,
        dataset_id="synthetic-artifact",
        tier="tiny",
        purpose="unit test artifact only",
        forward_model_id="synthetic-function",
        input_identity={"fixture": "synthetic-test-only"},
        random_seed=9,
    )
    written = write_batch_dataset(result, tmp_path)

    assert written.arrays_path.exists()
    assert written.manifest_path.exists()
    assert written.data_card_path.exists()
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "1.1.0"
    assert manifest["dataset_id"] == result.dataset_id
    assert manifest["content_sha256"] == result.content_sha256
    assert len(manifest["samples"]) == 8
    assert manifest["mask_contract"]["storage"] == "per_sample_per_pixel"
    assert "unit test artifact only" in written.data_card_path.read_text(encoding="utf-8")
    with np.load(written.arrays_path, allow_pickle=False) as archive:
        assert set(archive.files) == {
            "parameter_values",
            "outputs",
            "saturated_masks",
            "bad_pixel_masks",
            "cosmic_ray_masks",
            "saturated_mask_available",
            "bad_pixel_mask_available",
            "cosmic_ray_mask_available",
        }
    validated = validate_batch_artifacts(written.manifest_path, written.arrays_path)
    assert validated.content_sha256 == result.content_sha256
    assert validated.status_counts == {"success": 8}
    assert validated.schema_version == "1.1.0"
    assert validated.per_pixel_masks_stored
    loaded = load_batch_artifact_arrays(written.manifest_path, written.arrays_path)
    np.testing.assert_array_equal(loaded.outputs, result.outputs)
    np.testing.assert_array_equal(loaded.saturated_masks, result.saturated_masks)
    assert loaded.saturated_mask_available is not None
    sample_masks = batch_sample_detector_masks(loaded, 0)
    assert sample_masks.source == "stored_per_pixel"
    assert sample_masks.saturated_mask is not None

    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_batch_dataset(result, tmp_path)

    manifest["mask_contract"]["array_members"]["saturated"] = "wrong_member"
    written.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="mask contract"):
        validate_batch_artifacts(written.manifest_path, written.arrays_path)
    manifest["mask_contract"]["array_members"]["saturated"] = "saturated_masks"
    written.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    np.savez_compressed(
        written.arrays_path,
        parameter_values=result.parameter_values,
        outputs=result.outputs + 1.0,
    )
    with pytest.raises(ValueError, match="file hash"):
        validate_batch_artifacts(written.manifest_path, written.arrays_path)


@pytest.mark.local_reports
def test_batch_validator_accepts_legacy_v1_artifact() -> None:
    root = Path(__file__).resolve().parents[1]
    directory = root / "reports" / "m6_tiny_synthetic_contract_v0.1.0"
    validated = validate_batch_artifacts(
        directory / "synthetic-tiny-contract-v0.1.0.manifest.json",
        directory / "synthetic-tiny-contract-v0.1.0.npz",
    )

    assert validated.schema_version == "1.0.0"
    assert not validated.per_pixel_masks_stored
    loaded = load_batch_artifact_arrays(
        directory / "synthetic-tiny-contract-v0.1.0.manifest.json",
        directory / "synthetic-tiny-contract-v0.1.0.npz",
    )
    assert loaded.saturated_masks is None
    assert loaded.bad_pixel_masks is None
    assert loaded.cosmic_ray_masks is None
    assert batch_sample_detector_masks(loaded, 0).source == "legacy_unavailable"
