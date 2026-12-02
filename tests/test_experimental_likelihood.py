from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.experiment import ExperimentalObservation, PreparedExperimentalObservation
from arspectwin.infer import (
    ExperimentalLikelihoodContext,
    build_experimental_likelihood_context,
    compare_experimental_prediction,
    load_full_calibration_covariance_snapshot,
)
from arspectwin.instrument import (
    CalibratedInstrumentCompileConfig,
    CalibratedInstrumentContext,
    DetectorElectronicsSnapshot,
    LoadedDetectorElectronicsSnapshot,
    compile_calibrated_instrument_context,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _prepared(*, with_variance: bool = False) -> PreparedExperimentalObservation:
    observation = ExperimentalObservation(
        intake_id="synthetic-intake-test-only",
        instrument_id="synthetic-instrument-test-only",
        measurement_id="synthetic-measurement-test-only",
        condition_id="synthetic-condition-test-only",
        replicate_id="synthetic-replicate-test-only",
        calibration_id="synthetic-calibration-test-only",
        wavelength_medium="air",
        exposure_s=0.2,
        manifest_file_sha256="sha256:" + "1" * 64,
        intake_report_file_sha256="sha256:" + "2" * 64,
        intake_report_content_sha256="sha256:" + "3" * 64,
        file_sha256_by_role=MappingProxyType(
            {
                "wavelength_calibration": "sha256:" + "4" * 64,
                "ilsf_calibration": "sha256:" + "5" * 64,
                "relative_response_calibration": "sha256:" + "6" * 64,
            }
        ),
        source_files=(),
        approved_for_scientific_use=True,
        pixel_index=np.array([10, 11, 12]),
        counts=np.array([12.0, 8.0, 3.0]),
        dark_counts=np.array([1.0, 2.0, 1.0]),
        wavelength_m=np.array([650e-9, 660e-9, 670e-9]),
        wavelength_standard_uncertainty_m=np.array([1e-11, 1e-11, 2e-11]),
        ilsf_wavelength_m=np.array([645e-9, 675e-9]),
        ilsf_fwhm_m=np.array([0.5e-9, 0.6e-9]),
        ilsf_lorentz_fraction=np.array([0.1, 0.2]),
        response_wavelength_m=np.array([645e-9, 675e-9]),
        relative_response=np.array([0.8, 0.9]),
        relative_response_standard_uncertainty=np.array([0.02, 0.03]),
        saturated_mask=np.array([False, False, False]),
        bad_pixel_mask=np.array([False, True, False]),
        cosmic_ray_mask=np.array([False, False, False]),
        usable_mask=np.array([True, False, True]),
    )
    return PreparedExperimentalObservation(
        preprocessing_id="synthetic-preprocessing-test-only",
        preprocessing_config_file_sha256="sha256:" + "7" * 64,
        input_observation=observation,
        dark_subtraction_applied=True,
        ablation_override={"dark_subtraction_enabled": False},
        negative_corrected_counts_policy="retain",
        corrected_counts=np.array([11.0, 6.0, 2.0]),
        negative_corrected_counts_mask=np.zeros(3, dtype=np.bool_),
        usable_mask=observation.usable_mask.copy(),
        uncertainty_status="provided" if with_variance else "unavailable",
        variance_provider_id="synthetic-count-variance-test-only" if with_variance else None,
        variance_counts2=np.array([4.0, 5.0, 9.0]) if with_variance else None,
    )


def _instrument_context(tmp_path: Path, prepared: PreparedExperimentalObservation):
    source_path = tmp_path / "electronics-source.txt"
    source_path.write_text("synthetic unit-test electronics evidence\n", encoding="utf-8")
    electronics = LoadedDetectorElectronicsSnapshot(
        snapshot=DetectorElectronicsSnapshot(
            schema_version="1.0.0",
            snapshot_id="synthetic-electronics-test-only",
            review_status="approved",
            reviewer="synthetic test reviewer",
            reviewed_at=datetime.fromisoformat("2026-09-15T12:00:00+08:00"),
            source_name="synthetic electronics source",
            source_version="test-only",
            access_date=date(2026, 9, 15),
            source_sha256=_sha256(source_path),
            license_status="reviewed",
            applicability_statement="synthetic unit test only",
            conversion_counts_m2_sr_per_joule=2.0e8,
            conversion_relative_standard_uncertainty=0.04,
            dark_rate_counts_s=3.0,
            read_noise_std_counts=2.0,
            full_well_counts=60000.0,
            adc_bits=16,
            nonlinearity_curvature=0.01,
        ),
        path=Path("synthetic-electronics.yaml"),
        file_hash="sha256:" + "8" * 64,
    )
    config = CalibratedInstrumentCompileConfig(
        schema_version="1.0.0",
        compilation_id="synthetic-instrument-compilation-test-only",
        review_status="synthetic_test_only",
        electronics_snapshot_sha256="8" * 64,
        pixel_edge_method="center_midpoint_linear_endpoint",
    )
    return compile_calibrated_instrument_context(
        prepared,
        config=config,
        config_file_sha256="sha256:" + "9" * 64,
        electronics=electronics,
        electronics_source_path=source_path,
    )


def _static_covariance_snapshot(
    tmp_path: Path,
    instrument: CalibratedInstrumentContext,
    *,
    reviewed: bool,
) -> Path:
    matrix_path = tmp_path / "covariance-synthetic-test-only.npz"
    np.savez_compressed(
        matrix_path,
        pixel_index=np.array([10, 11, 12], dtype=np.int64),
        reference_predicted_counts=np.array([10.0, 100.0, 5.0]),
        covariance_counts2=np.array([
            [1.0, 0.0, 0.25], [0.0, 2.0, 0.0], [0.25, 0.0, 4.0],
        ]),
    )
    method_path = tmp_path / "covariance-method-synthetic-test-only.txt"
    method_path.write_text(
        "Synthetic unit-test matrix only; no real calibration evidence.\n", encoding="utf-8"
    )
    matrix_hash = file_sha256(matrix_path)
    metadata = {
        "schema_version": "1.0.0",
        "snapshot_id": "synthetic-static-covariance-test-only",
        "provider_version": "test-only-v1",
        "measurement_id": "synthetic-measurement-test-only",
        "instrument_context_id": instrument.context_id,
        "calibration_id": "synthetic-calibration-test-only",
        "input_manifest_file_sha256": instrument.input_manifest_file_sha256,
        "input_intake_report_file_sha256": instrument.input_intake_report_file_sha256,
        "input_intake_report_content_sha256": instrument.input_intake_report_content_sha256,
        "preprocessing_config_file_sha256": instrument.preprocessing_config_file_sha256,
        "instrument_compilation_config_file_sha256": (
            instrument.compilation_config_file_sha256
        ),
        "detector_electronics_snapshot_file_sha256": (
            instrument.detector_electronics_snapshot_file_sha256
        ),
        "calibration_file_sha256_by_role": dict(instrument.calibration_file_sha256_by_role),
        "source": {
            "source_id": "synthetic-covariance-file-test-only",
            "source_version": "test-only", "access_date": "2026-09-16",
            "source_hash": matrix_hash, "license_status": "reviewed",
        },
        "npz_relative_path": matrix_path.name,
        "npz_file_sha256": matrix_hash,
        "method_document_relative_path": method_path.name,
        "method_document_sha256": file_sha256(method_path),
        "coverage_categories": [
            "wavelength_axis", "ilsf", "relative_response",
            "absolute_conversion", "detector_electronics",
        ],
        "review_status": "approved" if reviewed else "pending_human_review",
    }
    if reviewed:
        metadata["reviewer"] = "synthetic test reviewer"
        metadata["reviewed_at"] = "2026-09-16T12:00:00+08:00"
    metadata_path = tmp_path / "covariance-synthetic-test-only.yaml"
    metadata_path.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    return metadata_path


def test_static_covariance_snapshot_requires_review_and_binds_one_prediction(
    tmp_path: Path,
) -> None:
    prepared = _prepared(with_variance=True)
    instrument = _instrument_context(tmp_path, prepared)
    metadata_path = _static_covariance_snapshot(
        tmp_path, instrument, reviewed=False
    )
    pending = load_full_calibration_covariance_snapshot(
        metadata_path, data_root=tmp_path
    )
    assert pending.approved_for_scientific_use is False
    context = build_experimental_likelihood_context(
        prepared, instrument, calibration_covariance_provider=pending
    )
    assert "calibration_covariance_provider_not_approved" in (
        context.weighted_likelihood_block_reasons
    )
    blocked = compare_experimental_prediction(context, [10.0, 100.0, 5.0])
    assert blocked.status == "compared"
    assert blocked.weighted_likelihood_status == "blocked"
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    metadata["review_status"] = "approved"
    metadata["reviewer"] = "synthetic test reviewer"
    metadata["reviewed_at"] = "2026-09-16T12:00:00+08:00"
    metadata_path.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    approved = load_full_calibration_covariance_snapshot(
        metadata_path, data_root=tmp_path
    )
    context = build_experimental_likelihood_context(
        prepared, instrument, calibration_covariance_provider=approved
    )
    assert context.ready_for_weighted_likelihood is True
    comparison = compare_experimental_prediction(context, [10.0, 100.0, 5.0])
    assert comparison.weighted_likelihood_status == "evaluated"
    assert comparison.gaussian_negative_log_likelihood is not None
    wrong_reference = compare_experimental_prediction(context, [9.0, 100.0, 5.0])
    assert wrong_reference.status == "compared"
    assert wrong_reference.weighted_likelihood_status == "blocked"
    assert wrong_reference.weighted_reason_code == "calibration_covariance_provider_error"


def test_static_covariance_snapshot_rejects_hash_and_coverage_failures(
    tmp_path: Path,
) -> None:
    prepared = _prepared(with_variance=True)
    instrument = _instrument_context(tmp_path, prepared)
    metadata_path = _static_covariance_snapshot(
        tmp_path, instrument, reviewed=True
    )
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    metadata["coverage_categories"] = [
        "wavelength_axis", "relative_response", "absolute_conversion",
        "detector_electronics", "relative_response",
    ]
    metadata_path.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    with pytest.raises(ValueError, match="full five-category coverage"):
        load_full_calibration_covariance_snapshot(metadata_path, data_root=tmp_path)
    metadata["coverage_categories"] = [
        "wavelength_axis", "ilsf", "relative_response",
        "absolute_conversion", "detector_electronics",
    ]
    metadata_path.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    provider = load_full_calibration_covariance_snapshot(
        metadata_path, data_root=tmp_path
    )
    matrix_path = tmp_path / metadata["npz_relative_path"]
    matrix_path.write_bytes(matrix_path.read_bytes() + b"tampered")
    context = build_experimental_likelihood_context(
        prepared, instrument, calibration_covariance_provider=provider
    )
    retained = compare_experimental_prediction(context, [10.0, 100.0, 5.0])
    assert retained.status == "compared"
    assert retained.weighted_reason_code == "calibration_covariance_provider_error"
    with pytest.raises(ValueError, match="covariance NPZ file hash"):
        load_full_calibration_covariance_snapshot(metadata_path, data_root=tmp_path)


def test_cli_inspects_static_covariance_snapshot_without_scientific_autoapproval(
    tmp_path: Path,
) -> None:
    prepared = _prepared(with_variance=True)
    instrument = _instrument_context(tmp_path, prepared)
    metadata_path = _static_covariance_snapshot(
        tmp_path, instrument, reviewed=False
    )
    result = CliRunner().invoke(app, [
        "experiment", "inspect-covariance-snapshot", str(metadata_path), str(tmp_path),
    ])
    assert result.exit_code == 0, result.output
    assert "review: pending_human_review" in result.output
    assert "scope: static_reference_prediction_only" in result.output
    assert "scientific completeness: not machine-certified" in result.output
    assert "source: synthetic-covariance-file-test-only" in result.output
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    metadata["method_document_sha256"] = "sha256:" + "0" * 64
    metadata_path.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    blocked = CliRunner().invoke(app, [
        "experiment", "inspect-covariance-snapshot", str(metadata_path), str(tmp_path),
    ])
    assert blocked.exit_code == 1
    assert "method document hash" in blocked.output


def test_static_covariance_snapshot_blocks_stale_intake_identity(tmp_path: Path) -> None:
    prepared = _prepared(with_variance=True)
    instrument = _instrument_context(tmp_path, prepared)
    metadata_path = _static_covariance_snapshot(
        tmp_path, instrument, reviewed=True
    )
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    metadata["input_manifest_file_sha256"] = "sha256:" + "f" * 64
    metadata_path.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    provider = load_full_calibration_covariance_snapshot(
        metadata_path, data_root=tmp_path
    )
    context = build_experimental_likelihood_context(
        prepared, instrument, calibration_covariance_provider=provider
    )
    retained = compare_experimental_prediction(context, [10.0, 100.0, 5.0])
    assert retained.status == "compared"
    assert retained.weighted_reason_code == "calibration_covariance_provider_error"
    assert "intake/calibration file identity" in retained.weighted_error_message


def test_static_covariance_snapshot_rejects_unreviewed_rights_and_non_psd_matrix(
    tmp_path: Path,
) -> None:
    prepared = _prepared(with_variance=True)
    instrument = _instrument_context(tmp_path, prepared)
    metadata_path = _static_covariance_snapshot(tmp_path, instrument, reviewed=True)
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    metadata["source"]["license_status"] = "unknown"
    metadata_path.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    with pytest.raises(ValueError, match="reviewed source rights"):
        load_full_calibration_covariance_snapshot(metadata_path, data_root=tmp_path)
    metadata["source"]["license_status"] = "reviewed"
    matrix_path = tmp_path / metadata["npz_relative_path"]
    np.savez_compressed(
        matrix_path,
        pixel_index=np.array([10, 11, 12], dtype=np.int64),
        reference_predicted_counts=np.array([10.0, 100.0, 5.0]),
        covariance_counts2=np.diag([1.0, -1.0, 4.0]),
    )
    metadata["npz_file_sha256"] = file_sha256(matrix_path)
    metadata["source"]["source_hash"] = metadata["npz_file_sha256"]
    metadata_path.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    with pytest.raises(ValueError, match="positive semidefinite"):
        load_full_calibration_covariance_snapshot(metadata_path, data_root=tmp_path)


class _FullCalibrationCovariance:
    provider_id = "synthetic-full-calibration-covariance-test-only"
    provider_version = "test-only-v1"
    implementation_sha256 = "sha256:" + "a" * 64
    coverage_declaration = "full_instrument_calibration"
    approved_for_scientific_use = True
    reviewer = "synthetic covariance reviewer"
    reviewed_at = datetime.fromisoformat("2026-09-15T13:00:00+08:00")

    def covariance_counts2(
        self,
        predicted_counts: np.ndarray,
        context: ExperimentalLikelihoodContext,
    ) -> np.ndarray:
        assert predicted_counts.shape == context.observed_counts.shape
        return np.array(
            [
                [1.0, 0.0, 0.25],
                [0.0, 2.0, 0.0],
                [0.25, 0.0, 4.0],
            ]
        )


def test_context_aligns_pixels_and_blocks_unjustified_weighted_likelihood(
    tmp_path: Path,
) -> None:
    prepared = _prepared()
    context = build_experimental_likelihood_context(
        prepared,
        _instrument_context(tmp_path, prepared),
    )

    np.testing.assert_array_equal(context.pixel_index, [10, 11, 12])
    np.testing.assert_array_equal(context.fit_mask, [True, False, True])
    np.testing.assert_allclose(context.observed_counts, [11.0, 6.0, 2.0])
    assert context.ready_for_weighted_likelihood is False
    assert context.weighted_likelihood_block_reasons == (
        "count_variance_unavailable",
        "calibration_covariance_provider_unavailable",
    )

    comparison = compare_experimental_prediction(context, [10.0, 100.0, 5.0])
    assert comparison.status == "compared"
    np.testing.assert_allclose(comparison.residual_counts, [-1.0, 94.0, 3.0])
    np.testing.assert_allclose(comparison.selected_residual_counts, [-1.0, 3.0])
    assert comparison.weighted_likelihood_status == "blocked"
    assert comparison.gaussian_negative_log_likelihood is None


def test_full_covariance_combines_with_count_variance_and_evaluates_likelihood(
    tmp_path: Path,
) -> None:
    prepared = _prepared(with_variance=True)
    context = build_experimental_likelihood_context(
        prepared,
        _instrument_context(tmp_path, prepared),
        calibration_covariance_provider=_FullCalibrationCovariance(),
    )
    assert context.ready_for_weighted_likelihood is True
    assert context.weighted_likelihood_block_reasons == ()
    assert context.calibration_covariance_enabled is True
    assert context.ablation_override == {"calibration_covariance_enabled": False}
    assert context.calibration_covariance_provider_version == "test-only-v1"
    assert context.calibration_covariance_implementation_sha256 == "sha256:" + "a" * 64

    comparison = compare_experimental_prediction(context, [10.0, 7.0, 5.0])
    expected_covariance = np.array([[5.0, 0.25], [0.25, 13.0]])
    residual = np.array([-1.0, 3.0])
    _, log_determinant = np.linalg.slogdet(expected_covariance)
    expected_nll = 0.5 * (
        residual @ np.linalg.solve(expected_covariance, residual)
        + log_determinant
        + 2.0 * np.log(2.0 * np.pi)
    )

    assert comparison.weighted_likelihood_status == "evaluated"
    np.testing.assert_allclose(comparison.total_covariance_counts2, expected_covariance)
    assert comparison.gaussian_negative_log_likelihood == pytest.approx(expected_nll)


@pytest.mark.parametrize(
    ("prediction", "reason"),
    [
        ([1.0, 2.0], "prediction_shape_mismatch"),
        ([1.0, np.nan, 2.0], "nonfinite_prediction"),
        ([1.0, -1.0, 2.0], "negative_prediction"),
    ],
)
def test_invalid_predictions_are_preserved_as_blocked_records(
    tmp_path: Path,
    prediction: list[float],
    reason: str,
) -> None:
    prepared = _prepared()
    context = build_experimental_likelihood_context(
        prepared,
        _instrument_context(tmp_path, prepared),
    )

    comparison = compare_experimental_prediction(context, prediction)

    assert comparison.status == "blocked"
    assert comparison.reason_code == reason
    assert comparison.error_message is not None
    assert comparison.prediction_shape == np.asarray(prediction).shape
    assert comparison.residual_counts is None


class _InvalidCalibrationCovariance(_FullCalibrationCovariance):
    def covariance_counts2(
        self,
        predicted_counts: np.ndarray,
        context: ExperimentalLikelihoodContext,
    ) -> np.ndarray:
        return np.diag([1.0, -2.0, 1.0])


class _FailingCalibrationCovariance(_FullCalibrationCovariance):
    def covariance_counts2(
        self,
        predicted_counts: np.ndarray,
        context: ExperimentalLikelihoodContext,
    ) -> np.ndarray:
        raise RuntimeError("synthetic provider failure")


class _UnapprovedPartialCalibrationCovariance(_FullCalibrationCovariance):
    coverage_declaration = "partial_instrument_calibration"
    approved_for_scientific_use = False


class _UnidentifiedApprovedCalibrationCovariance(_FullCalibrationCovariance):
    reviewer = None


def test_invalid_calibration_covariance_blocks_weighting_but_retains_comparison(
    tmp_path: Path,
) -> None:
    prepared = _prepared(with_variance=True)
    context = build_experimental_likelihood_context(
        prepared,
        _instrument_context(tmp_path, prepared),
        calibration_covariance_provider=_InvalidCalibrationCovariance(),
    )

    comparison = compare_experimental_prediction(context, [10.0, 7.0, 5.0])

    assert comparison.status == "compared"
    assert comparison.weighted_likelihood_status == "blocked"
    assert comparison.weighted_reason_code == "invalid_calibration_covariance"
    assert comparison.weighted_error_message is not None
    np.testing.assert_allclose(comparison.selected_residual_counts, [-1.0, 3.0])


def test_calibration_provider_exception_is_retained_without_losing_raw_residual(
    tmp_path: Path,
) -> None:
    prepared = _prepared(with_variance=True)
    context = build_experimental_likelihood_context(
        prepared,
        _instrument_context(tmp_path, prepared),
        calibration_covariance_provider=_FailingCalibrationCovariance(),
    )

    comparison = compare_experimental_prediction(context, [10.0, 7.0, 5.0])

    assert comparison.status == "compared"
    assert comparison.weighted_reason_code == "calibration_covariance_provider_error"
    assert "synthetic provider failure" in (comparison.weighted_error_message or "")
    np.testing.assert_allclose(comparison.selected_residual_counts, [-1.0, 3.0])


def test_unapproved_or_incomplete_calibration_provider_cannot_enable_likelihood(
    tmp_path: Path,
) -> None:
    prepared = _prepared(with_variance=True)
    context = build_experimental_likelihood_context(
        prepared,
        _instrument_context(tmp_path, prepared),
        calibration_covariance_provider=_UnapprovedPartialCalibrationCovariance(),  # type: ignore[arg-type]
    )

    assert context.ready_for_weighted_likelihood is False
    assert context.weighted_likelihood_block_reasons == (
        "calibration_covariance_provider_not_approved",
        "incomplete_calibration_uncertainty_coverage",
    )
    comparison = compare_experimental_prediction(context, [10.0, 7.0, 5.0])
    assert comparison.status == "compared"
    assert comparison.weighted_likelihood_status == "blocked"


def test_approved_calibration_provider_requires_identified_review(tmp_path: Path) -> None:
    prepared = _prepared(with_variance=True)

    with pytest.raises(ValueError, match="requires reviewer identity"):
        build_experimental_likelihood_context(
            prepared,
            _instrument_context(tmp_path, prepared),
            calibration_covariance_provider=_UnidentifiedApprovedCalibrationCovariance(),  # type: ignore[arg-type]
        )


def test_context_rejects_cross_measurement_or_calibration_alignment(tmp_path: Path) -> None:
    prepared = _prepared()
    instrument = _instrument_context(tmp_path, prepared)

    other_observation = replace(
        prepared.input_observation,
        measurement_id="different-synthetic-measurement",
    )
    with pytest.raises(ValueError, match="measurement identity"):
        build_experimental_likelihood_context(
            replace(prepared, input_observation=other_observation),
            instrument,
        )

    shifted_observation = replace(
        prepared.input_observation,
        wavelength_m=prepared.input_observation.wavelength_m + 1e-12,
    )
    with pytest.raises(ValueError, match="wavelength alignment"):
        build_experimental_likelihood_context(
            replace(prepared, input_observation=shifted_observation),
            instrument,
        )
