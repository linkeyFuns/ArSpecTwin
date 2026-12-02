from __future__ import annotations

from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest
import yaml

from arspectwin.experiment import (
    ExperimentalObservation,
    ExperimentalObservationAssembly,
    ExperimentalObservationRecord,
    ExperimentalPreprocessingConfig,
    load_experimental_preprocessing_config,
    preprocess_experimental_observations,
)


def _observation() -> ExperimentalObservation:
    return ExperimentalObservation(
        intake_id="synthetic-intake-test-only",
        instrument_id="synthetic-instrument-test-only",
        measurement_id="synthetic-measurement-test-only",
        condition_id="synthetic-condition-test-only",
        replicate_id="synthetic-replicate-test-only",
        calibration_id="synthetic-calibration-test-only",
        wavelength_medium="air",
        exposure_s=0.1,
        manifest_file_sha256="sha256:" + "1" * 64,
        intake_report_file_sha256="sha256:" + "2" * 64,
        intake_report_content_sha256="sha256:" + "3" * 64,
        file_sha256_by_role=MappingProxyType({"sample_spectrum": "sha256:" + "4" * 64}),
        source_files=(),
        approved_for_scientific_use=True,
        pixel_index=np.array([0, 1, 2], dtype=np.int64),
        counts=np.array([12.0, 3.0, 1.0]),
        dark_counts=np.array([2.0, 4.0, 1.0]),
        wavelength_m=np.array([650e-9, 660e-9, 670e-9]),
        wavelength_standard_uncertainty_m=np.array([1e-11, 1e-11, 2e-11]),
        ilsf_wavelength_m=np.array([650e-9, 670e-9]),
        ilsf_fwhm_m=np.array([0.5e-9, 0.6e-9]),
        ilsf_lorentz_fraction=np.array([0.1, 0.2]),
        response_wavelength_m=np.array([650e-9, 670e-9]),
        relative_response=np.array([0.8, 0.9]),
        relative_response_standard_uncertainty=np.array([0.02, 0.03]),
        saturated_mask=np.array([False, False, False]),
        bad_pixel_mask=np.array([False, False, True]),
        cosmic_ray_mask=np.array([False, False, False]),
        usable_mask=np.array([True, True, False]),
    )


def _assembly(*, loaded: bool = True) -> ExperimentalObservationAssembly:
    if loaded:
        record = ExperimentalObservationRecord(
            measurement_id="synthetic-measurement-test-only",
            condition_id="synthetic-condition-test-only",
            replicate_id="synthetic-replicate-test-only",
            status="loaded",
            reason_code=None,
            error_message=None,
            observation=_observation(),
        )
    else:
        record = ExperimentalObservationRecord(
            measurement_id="synthetic-measurement-test-only",
            condition_id="synthetic-condition-test-only",
            replicate_id="synthetic-replicate-test-only",
            status="blocked",
            reason_code="missing_detector_mask",
            error_message="synthetic blocked input",
            observation=None,
        )
    return ExperimentalObservationAssembly(
        intake_id="synthetic-intake-test-only",
        manifest_file_sha256="sha256:" + "1" * 64,
        intake_report_file_sha256="sha256:" + "2" * 64,
        review_policy="approved_only",
        records=(record,),
    )


def _config(
    *,
    dark_subtraction_enabled: bool = True,
    negative_corrected_counts_policy: str = "retain",
    uncertainty_mode: str = "unavailable",
) -> ExperimentalPreprocessingConfig:
    return ExperimentalPreprocessingConfig(
        schema_version="1.0.0",
        preprocessing_id="synthetic-preprocessing-test-only",
        review_status="synthetic_test_only",
        dark_subtraction_enabled=dark_subtraction_enabled,
        dark_match_requirement="same_exposure_and_detector_settings",
        negative_corrected_counts_policy=negative_corrected_counts_policy,
        uncertainty_mode=uncertainty_mode,
    )


def _preprocess(
    config: ExperimentalPreprocessingConfig,
    *,
    assembly: ExperimentalObservationAssembly | None = None,
    variance_provider=None,  # type: ignore[no-untyped-def]
):  # type: ignore[no-untyped-def]
    return preprocess_experimental_observations(
        assembly or _assembly(),
        config=config,
        config_file_sha256="sha256:" + "5" * 64,
        variance_provider=variance_provider,
    )


def test_matched_dark_subtraction_preserves_negative_counts_and_ablation() -> None:
    result = _preprocess(_config())
    record = result.records[0]

    assert record.status == "processed"
    assert record.prepared is not None
    np.testing.assert_allclose(record.prepared.corrected_counts, [10.0, -1.0, 0.0])
    np.testing.assert_array_equal(
        record.prepared.negative_corrected_counts_mask,
        [False, True, False],
    )
    np.testing.assert_array_equal(record.prepared.usable_mask, [True, True, False])
    assert record.prepared.dark_subtraction_applied is True
    assert record.prepared.ablation_override == {"dark_subtraction_enabled": False}
    assert record.prepared.corrected_counts.flags.writeable is False


def test_dark_subtraction_switch_off_is_exact_raw_count_ablation() -> None:
    record = _preprocess(_config(dark_subtraction_enabled=False)).records[0]

    assert record.prepared is not None
    np.testing.assert_array_equal(record.prepared.corrected_counts, _observation().counts)
    assert record.prepared.dark_subtraction_applied is False


def test_negative_count_mask_policy_never_clips_values() -> None:
    record = _preprocess(
        _config(negative_corrected_counts_policy="mask")
    ).records[0]

    assert record.prepared is not None
    np.testing.assert_allclose(record.prepared.corrected_counts, [10.0, -1.0, 0.0])
    np.testing.assert_array_equal(record.prepared.usable_mask, [True, False, False])


class _SyntheticVarianceProvider:
    provider_id = "synthetic-test-variance-provider"

    def variance_counts2(
        self,
        observation: ExperimentalObservation,
        corrected_counts: np.ndarray,
    ) -> np.ndarray:
        del observation, corrected_counts
        return np.array([4.0, 5.0, 6.0])


def test_uncertainty_is_unavailable_unless_explicit_provider_is_configured() -> None:
    unavailable = _preprocess(_config()).records[0]
    assert unavailable.prepared is not None
    assert unavailable.prepared.variance_counts2 is None
    assert unavailable.prepared.uncertainty_status == "unavailable"
    assert unavailable.prepared.ready_for_weighted_inference is False

    missing = _preprocess(_config(uncertainty_mode="provided")).records[0]
    assert missing.status == "blocked"
    assert missing.reason_code == "uncertainty_provider_missing"

    provided = _preprocess(
        _config(uncertainty_mode="provided"),
        variance_provider=_SyntheticVarianceProvider(),
    ).records[0]
    assert provided.prepared is not None
    np.testing.assert_allclose(provided.prepared.variance_counts2, [4.0, 5.0, 6.0])
    assert provided.prepared.uncertainty_status == "provided"
    assert provided.prepared.ready_for_weighted_inference is True


class _InvalidVarianceProvider:
    provider_id = "synthetic-invalid-variance-provider"

    def variance_counts2(
        self,
        observation: ExperimentalObservation,
        corrected_counts: np.ndarray,
    ) -> np.ndarray:
        del observation, corrected_counts
        return np.array([1.0, -1.0])


def test_invalid_variance_and_upstream_failure_are_preserved() -> None:
    invalid = _preprocess(
        _config(uncertainty_mode="provided"),
        variance_provider=_InvalidVarianceProvider(),
    ).records[0]
    assert invalid.status == "blocked"
    assert invalid.reason_code == "invalid_count_variance"

    upstream = _preprocess(_config(), assembly=_assembly(loaded=False)).records[0]
    assert upstream.status == "blocked"
    assert upstream.reason_code == "upstream_observation_blocked"
    assert "missing_detector_mask" in (upstream.error_message or "")


def test_config_loader_hashes_file_and_rejects_unreviewed_dark_matching(tmp_path: Path) -> None:
    config_path = tmp_path / "preprocessing.yaml"
    config_path.write_text(
        yaml.safe_dump(_config().model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
    loaded = load_experimental_preprocessing_config(config_path)
    assert loaded.file_hash.startswith("sha256:")

    payload = _config().model_dump()
    payload["dark_match_requirement"] = "unknown"
    with pytest.raises(ValueError, match="dark_match_requirement"):
        ExperimentalPreprocessingConfig.model_validate(payload)
