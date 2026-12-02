"""Experimental count comparison and correlated Gaussian likelihood boundary."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.experiment import PreparedExperimentalObservation
from arspectwin.instrument import (
    CalibratedDetectorPrediction,
    CalibratedInstrumentContext,
)

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
BoolArray = NDArray[np.bool_]

CalibrationCoverage = Literal["full_instrument_calibration"]
LikelihoodBlockReason = Literal[
    "observation_not_approved",
    "instrument_not_approved",
    "count_variance_unavailable",
    "calibration_covariance_provider_unavailable",
    "calibration_covariance_provider_not_approved",
    "incomplete_calibration_uncertainty_coverage",
]
PredictionBlockReason = Literal[
    "prediction_conversion_error",
    "prediction_shape_mismatch",
    "nonfinite_prediction",
    "negative_prediction",
]
WeightedEvaluationBlockReason = Literal[
    "calibration_covariance_provider_error",
    "invalid_calibration_covariance",
]


class FullCalibrationCovarianceProvider(Protocol):
    """Plug-in for a reviewed, prediction-dependent full calibration covariance.

    Implementations declare that wavelength, ILSF, response, absolute-conversion and other
    applicable instrument-calibration uncertainties and correlations have been propagated. The
    core validates the returned numerical covariance but cannot establish scientific completeness;
    that remains an identified review decision on the provider implementation and its inputs.
    """

    provider_id: str
    provider_version: str
    implementation_sha256: str
    coverage_declaration: CalibrationCoverage
    approved_for_scientific_use: bool
    reviewer: str | None
    reviewed_at: datetime | None

    def covariance_counts2(
        self,
        predicted_counts: FloatArray,
        context: ExperimentalLikelihoodContext,
    ) -> ArrayLike: ...


@dataclass(frozen=True)
class ExperimentalLikelihoodContext:
    context_id: str
    measurement_id: str
    condition_id: str
    replicate_id: str
    preprocessing_id: str
    preprocessing_config_file_sha256: str
    instrument_context_id: str
    instrument_compilation_config_file_sha256: str
    pixel_index: IntArray
    observed_counts: FloatArray
    fit_mask: BoolArray
    count_variance_counts2: FloatArray | None
    count_variance_provider_id: str | None
    instrument_context: CalibratedInstrumentContext
    calibration_covariance_provider: FullCalibrationCovarianceProvider | None
    calibration_covariance_provider_id: str | None
    calibration_covariance_provider_version: str | None
    calibration_covariance_implementation_sha256: str | None
    calibration_coverage_declaration: str | None
    calibration_covariance_reviewer: str | None
    calibration_covariance_reviewed_at: datetime | None
    calibration_covariance_enabled: bool
    ablation_override: dict[
        Literal["calibration_covariance_enabled"], Literal[False]
    ]
    data_and_instrument_approved_for_scientific_use: bool
    weighted_likelihood_block_reasons: tuple[LikelihoodBlockReason, ...]

    @property
    def ready_for_weighted_likelihood(self) -> bool:
        return not self.weighted_likelihood_block_reasons


@dataclass(frozen=True)
class ExperimentalPredictionComparison:
    context_id: str
    measurement_id: str
    status: Literal["compared", "blocked"]
    reason_code: PredictionBlockReason | None
    error_message: str | None
    prediction_shape: tuple[int, ...]
    predicted_counts: FloatArray | None
    residual_counts: FloatArray | None
    selected_residual_counts: FloatArray | None
    weighted_likelihood_status: Literal["evaluated", "blocked"]
    weighted_block_reasons: tuple[
        LikelihoodBlockReason | PredictionBlockReason | WeightedEvaluationBlockReason, ...
    ]
    weighted_reason_code: WeightedEvaluationBlockReason | None
    weighted_error_message: str | None
    calibration_covariance_counts2: FloatArray | None
    total_covariance_counts2: FloatArray | None
    whitened_residuals: FloatArray | None
    gaussian_negative_log_likelihood: float | None

    def __post_init__(self) -> None:
        if self.status == "blocked":
            if self.reason_code is None or self.error_message is None:
                raise ValueError("blocked prediction comparisons require a reason")
            if self.predicted_counts is not None or self.residual_counts is not None:
                raise ValueError("blocked prediction comparisons cannot contain result arrays")
        elif self.reason_code is not None or self.error_message is not None:
            raise ValueError("successful raw comparisons cannot contain a prediction failure")
        if self.weighted_likelihood_status == "evaluated":
            required = (
                self.calibration_covariance_counts2,
                self.total_covariance_counts2,
                self.whitened_residuals,
                self.gaussian_negative_log_likelihood,
            )
            if self.weighted_block_reasons or any(value is None for value in required):
                raise ValueError("evaluated likelihood requires complete numerical outputs")
        elif not self.weighted_block_reasons:
            raise ValueError("blocked likelihood requires at least one reason")


class _CalibrationCovarianceError(ValueError):
    pass


def _immutable_float(values: ArrayLike) -> FloatArray:
    result = np.asarray(values, dtype=np.float64).copy()
    result.flags.writeable = False
    return result


def _immutable_int(values: ArrayLike) -> IntArray:
    result = np.asarray(values, dtype=np.int64).copy()
    result.flags.writeable = False
    return result


def _immutable_bool(values: ArrayLike) -> BoolArray:
    result = np.asarray(values, dtype=np.bool_).copy()
    result.flags.writeable = False
    return result


def _require_context_alignment(
    prepared: PreparedExperimentalObservation,
    instrument: CalibratedInstrumentContext,
) -> None:
    observation = prepared.input_observation
    identity_pairs = (
        (observation.intake_id, instrument.input_intake_id),
        (observation.instrument_id, instrument.input_instrument_id),
        (observation.measurement_id, instrument.input_measurement_id),
        (observation.condition_id, instrument.input_condition_id),
        (observation.replicate_id, instrument.input_replicate_id),
        (observation.calibration_id, instrument.input_calibration_id),
        (observation.manifest_file_sha256, instrument.input_manifest_file_sha256),
        (observation.intake_report_file_sha256, instrument.input_intake_report_file_sha256),
        (
            observation.intake_report_content_sha256,
            instrument.input_intake_report_content_sha256,
        ),
        (prepared.preprocessing_id, instrument.preprocessing_id),
        (
            prepared.preprocessing_config_file_sha256,
            instrument.preprocessing_config_file_sha256,
        ),
    )
    if any(left != right for left, right in identity_pairs):
        raise ValueError("prepared observation and instrument measurement identity do not match")
    if dict(observation.file_sha256_by_role) != dict(
        instrument.calibration_file_sha256_by_role
    ):
        raise ValueError("prepared observation and instrument calibration identities do not match")
    if observation.wavelength_medium != instrument.model.wavelength_medium:
        raise ValueError("prepared observation and instrument wavelength media do not match")
    if not np.array_equal(
        observation.wavelength_m,
        instrument.measured_pixel_center_wavelength_m,
    ):
        raise ValueError("prepared observation and instrument wavelength alignment do not match")

    pixel_count = observation.pixel_index.size
    vectors = (
        observation.wavelength_m,
        prepared.corrected_counts,
        prepared.usable_mask,
        observation.bad_pixel_mask,
    )
    if pixel_count == 0 or any(value.shape != (pixel_count,) for value in vectors):
        raise ValueError("experimental likelihood inputs must share one non-empty pixel axis")
    if instrument.model.pixel_edges_m.size - 1 != pixel_count:
        raise ValueError("instrument pixel count does not match the prepared observation")
    if not np.all(np.isfinite(prepared.corrected_counts)):
        raise ValueError("prepared corrected counts must be finite")
    if not np.any(prepared.usable_mask):
        raise ValueError("experimental likelihood requires at least one usable pixel")

    model_bad = np.zeros(pixel_count, dtype=np.bool_)
    if instrument.model.bad_pixel_indices:
        model_bad[np.asarray(instrument.model.bad_pixel_indices, dtype=np.int64)] = True
    if not np.array_equal(model_bad, observation.bad_pixel_mask):
        raise ValueError("instrument bad-pixel mask does not match the prepared observation")
    expected_dark_enabled = not prepared.dark_subtraction_applied
    if instrument.dark_current_enabled != expected_dark_enabled:
        raise ValueError("instrument dark-current switch does not match preprocessing")


def _validate_count_variance(
    prepared: PreparedExperimentalObservation,
) -> tuple[FloatArray | None, str | None]:
    variance = prepared.variance_counts2
    provider_id = prepared.variance_provider_id
    if variance is None:
        if prepared.uncertainty_status != "unavailable" or provider_id is not None:
            raise ValueError("prepared count-variance status is internally inconsistent")
        return None, None
    if prepared.uncertainty_status != "provided" or not provider_id:
        raise ValueError("provided count variance requires its provider identity")
    values = np.asarray(variance, dtype=np.float64)
    if values.shape != prepared.corrected_counts.shape:
        raise ValueError("count variance does not match the experimental pixel axis")
    if not np.all(np.isfinite(values)) or np.any(values < 0.0):
        raise ValueError("count variance must be finite and non-negative")
    if np.any(values[prepared.usable_mask] <= 0.0):
        raise ValueError("count variance must be positive on every usable pixel")
    return _immutable_float(values), provider_id


def build_experimental_likelihood_context(
    prepared: PreparedExperimentalObservation,
    instrument: CalibratedInstrumentContext,
    *,
    calibration_covariance_provider: FullCalibrationCovarianceProvider | None = None,
) -> ExperimentalLikelihoodContext:
    """Bind one prepared spectrum to its exact instrument and uncertainty providers."""

    _require_context_alignment(prepared, instrument)
    count_variance, count_provider_id = _validate_count_variance(prepared)
    observation = prepared.input_observation

    calibration_provider_id: str | None = None
    calibration_provider_version: str | None = None
    calibration_implementation_sha256: str | None = None
    coverage: str | None = None
    reviewer: str | None = None
    reviewed_at: datetime | None = None
    if calibration_covariance_provider is not None:
        calibration_provider_id = calibration_covariance_provider.provider_id
        calibration_provider_version = calibration_covariance_provider.provider_version
        calibration_implementation_sha256 = (
            calibration_covariance_provider.implementation_sha256
        )
        coverage = calibration_covariance_provider.coverage_declaration
        reviewer = calibration_covariance_provider.reviewer
        reviewed_at = calibration_covariance_provider.reviewed_at
        if not calibration_provider_id or not calibration_provider_version:
            raise ValueError("calibration covariance provider identity must be non-empty")
        if (
            not calibration_implementation_sha256.startswith("sha256:")
            or len(calibration_implementation_sha256) != 71
            or any(
                character not in "0123456789abcdef"
                for character in calibration_implementation_sha256[7:]
            )
        ):
            raise ValueError(
                "calibration covariance implementation hash must use sha256:<64 lowercase hex>"
            )
        if calibration_covariance_provider.approved_for_scientific_use:
            if not reviewer or reviewed_at is None:
                raise ValueError(
                    "approved calibration covariance provider requires reviewer identity"
                )
            if reviewed_at.tzinfo is None or reviewed_at.utcoffset() is None:
                raise ValueError(
                    "calibration covariance provider reviewed_at must include a timezone offset"
                )

    reasons: list[LikelihoodBlockReason] = []
    if not observation.approved_for_scientific_use:
        reasons.append("observation_not_approved")
    if not instrument.approved_for_scientific_use:
        reasons.append("instrument_not_approved")
    if count_variance is None:
        reasons.append("count_variance_unavailable")
    if calibration_covariance_provider is None:
        reasons.append("calibration_covariance_provider_unavailable")
    else:
        if not calibration_covariance_provider.approved_for_scientific_use:
            reasons.append("calibration_covariance_provider_not_approved")
        if coverage != "full_instrument_calibration":
            reasons.append("incomplete_calibration_uncertainty_coverage")

    return ExperimentalLikelihoodContext(
        context_id=f"experimental-likelihood:{instrument.context_id}:{prepared.preprocessing_id}",
        measurement_id=observation.measurement_id,
        condition_id=observation.condition_id,
        replicate_id=observation.replicate_id,
        preprocessing_id=prepared.preprocessing_id,
        preprocessing_config_file_sha256=prepared.preprocessing_config_file_sha256,
        instrument_context_id=instrument.context_id,
        instrument_compilation_config_file_sha256=(
            instrument.compilation_config_file_sha256
        ),
        pixel_index=_immutable_int(observation.pixel_index),
        observed_counts=_immutable_float(prepared.corrected_counts),
        fit_mask=_immutable_bool(prepared.usable_mask),
        count_variance_counts2=count_variance,
        count_variance_provider_id=count_provider_id,
        instrument_context=instrument,
        calibration_covariance_provider=calibration_covariance_provider,
        calibration_covariance_provider_id=calibration_provider_id,
        calibration_covariance_provider_version=calibration_provider_version,
        calibration_covariance_implementation_sha256=(
            calibration_implementation_sha256
        ),
        calibration_coverage_declaration=coverage,
        calibration_covariance_reviewer=reviewer,
        calibration_covariance_reviewed_at=reviewed_at,
        calibration_covariance_enabled=calibration_covariance_provider is not None,
        ablation_override={"calibration_covariance_enabled": False},
        data_and_instrument_approved_for_scientific_use=(
            observation.approved_for_scientific_use
            and instrument.approved_for_scientific_use
        ),
        weighted_likelihood_block_reasons=tuple(reasons),
    )


def _blocked_prediction(
    context: ExperimentalLikelihoodContext,
    *,
    shape: tuple[int, ...],
    reason: PredictionBlockReason,
    message: str,
) -> ExperimentalPredictionComparison:
    return ExperimentalPredictionComparison(
        context_id=context.context_id,
        measurement_id=context.measurement_id,
        status="blocked",
        reason_code=reason,
        error_message=message,
        prediction_shape=shape,
        predicted_counts=None,
        residual_counts=None,
        selected_residual_counts=None,
        weighted_likelihood_status="blocked",
        weighted_block_reasons=(reason,),
        weighted_reason_code=None,
        weighted_error_message=None,
        calibration_covariance_counts2=None,
        total_covariance_counts2=None,
        whitened_residuals=None,
        gaussian_negative_log_likelihood=None,
    )


def _validated_calibration_covariance(
    values: ArrayLike,
    *,
    pixel_count: int,
) -> FloatArray:
    try:
        covariance = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as error:
        raise _CalibrationCovarianceError(
            "calibration covariance could not be converted to a numeric matrix"
        ) from error
    if covariance.shape != (pixel_count, pixel_count):
        raise _CalibrationCovarianceError(
            "calibration covariance must match the full experimental pixel axis"
        )
    if not np.all(np.isfinite(covariance)):
        raise _CalibrationCovarianceError("calibration covariance must be finite")
    scale = max(1.0, float(np.max(np.abs(covariance))))
    tolerance = 64.0 * np.finfo(np.float64).eps * scale
    if not np.allclose(covariance, covariance.T, rtol=1e-12, atol=tolerance):
        raise _CalibrationCovarianceError("calibration covariance must be symmetric")
    symmetric = 0.5 * (covariance + covariance.T)
    try:
        minimum_eigenvalue = float(np.min(np.linalg.eigvalsh(symmetric)))
    except np.linalg.LinAlgError as error:
        raise _CalibrationCovarianceError(
            "calibration covariance eigendecomposition failed"
        ) from error
    if minimum_eigenvalue < -tolerance:
        raise _CalibrationCovarianceError(
            "calibration covariance must be positive semidefinite"
        )
    return _immutable_float(symmetric)


def _raw_comparison(
    context: ExperimentalLikelihoodContext,
    predicted: FloatArray,
    residual: FloatArray,
    *,
    weighted_reasons: tuple[
        LikelihoodBlockReason | WeightedEvaluationBlockReason, ...
    ],
    weighted_reason_code: WeightedEvaluationBlockReason | None = None,
    weighted_error_message: str | None = None,
) -> ExperimentalPredictionComparison:
    return ExperimentalPredictionComparison(
        context_id=context.context_id,
        measurement_id=context.measurement_id,
        status="compared",
        reason_code=None,
        error_message=None,
        prediction_shape=predicted.shape,
        predicted_counts=_immutable_float(predicted),
        residual_counts=_immutable_float(residual),
        selected_residual_counts=_immutable_float(residual[context.fit_mask]),
        weighted_likelihood_status="blocked",
        weighted_block_reasons=weighted_reasons,
        weighted_reason_code=weighted_reason_code,
        weighted_error_message=weighted_error_message,
        calibration_covariance_counts2=None,
        total_covariance_counts2=None,
        whitened_residuals=None,
        gaussian_negative_log_likelihood=None,
    )


def compare_experimental_prediction(
    context: ExperimentalLikelihoodContext,
    predicted_counts: ArrayLike,
) -> ExperimentalPredictionComparison:
    """Compare full-pixel expected counts and conditionally evaluate their likelihood."""

    try:
        predicted = np.asarray(predicted_counts, dtype=np.float64)
    except (TypeError, ValueError) as error:
        return _blocked_prediction(
            context,
            shape=(),
            reason="prediction_conversion_error",
            message=f"prediction could not be converted to counts: {type(error).__name__}: {error}",
        )
    expected_shape = context.observed_counts.shape
    if predicted.shape != expected_shape:
        return _blocked_prediction(
            context,
            shape=predicted.shape,
            reason="prediction_shape_mismatch",
            message=f"prediction shape {predicted.shape} does not match {expected_shape}",
        )
    if not np.all(np.isfinite(predicted)):
        return _blocked_prediction(
            context,
            shape=predicted.shape,
            reason="nonfinite_prediction",
            message="prediction contains a non-finite count",
        )
    if np.any(predicted < 0.0):
        return _blocked_prediction(
            context,
            shape=predicted.shape,
            reason="negative_prediction",
            message="expected detector counts must be non-negative",
        )

    residual = np.asarray(predicted - context.observed_counts, dtype=np.float64)
    if not context.ready_for_weighted_likelihood:
        return _raw_comparison(
            context,
            predicted,
            residual,
            weighted_reasons=context.weighted_likelihood_block_reasons,
        )

    provider = context.calibration_covariance_provider
    count_variance = context.count_variance_counts2
    assert provider is not None
    assert count_variance is not None
    try:
        provided = provider.covariance_counts2(predicted, context)
        calibration_full = _validated_calibration_covariance(
            provided,
            pixel_count=predicted.size,
        )
    except _CalibrationCovarianceError as error:
        return _raw_comparison(
            context,
            predicted,
            residual,
            weighted_reasons=("invalid_calibration_covariance",),
            weighted_reason_code="invalid_calibration_covariance",
            weighted_error_message=str(error),
        )
    except Exception as error:
        return _raw_comparison(
            context,
            predicted,
            residual,
            weighted_reasons=("calibration_covariance_provider_error",),
            weighted_reason_code="calibration_covariance_provider_error",
            weighted_error_message=(
                "calibration covariance provider failed: "
                f"{type(error).__name__}: {error}"
            ),
        )

    selected = context.fit_mask
    calibration = calibration_full[np.ix_(selected, selected)]
    total = calibration + np.diag(count_variance[selected])
    if not np.all(np.isfinite(total)):
        return _raw_comparison(
            context,
            predicted,
            residual,
            weighted_reasons=("invalid_calibration_covariance",),
            weighted_reason_code="invalid_calibration_covariance",
            weighted_error_message="combined count covariance is not finite",
        )
    try:
        cholesky = np.linalg.cholesky(total)
        selected_residual = residual[selected]
        whitened = np.linalg.solve(cholesky, selected_residual)
    except np.linalg.LinAlgError as error:
        return _raw_comparison(
            context,
            predicted,
            residual,
            weighted_reasons=("invalid_calibration_covariance",),
            weighted_reason_code="invalid_calibration_covariance",
            weighted_error_message=f"combined count covariance is not positive definite: {error}",
        )
    log_determinant = 2.0 * float(np.sum(np.log(np.diag(cholesky))))
    negative_log_likelihood = 0.5 * (
        float(whitened @ whitened)
        + log_determinant
        + selected_residual.size * float(np.log(2.0 * np.pi))
    )
    return ExperimentalPredictionComparison(
        context_id=context.context_id,
        measurement_id=context.measurement_id,
        status="compared",
        reason_code=None,
        error_message=None,
        prediction_shape=predicted.shape,
        predicted_counts=_immutable_float(predicted),
        residual_counts=_immutable_float(residual),
        selected_residual_counts=_immutable_float(selected_residual),
        weighted_likelihood_status="evaluated",
        weighted_block_reasons=(),
        weighted_reason_code=None,
        weighted_error_message=None,
        calibration_covariance_counts2=_immutable_float(calibration),
        total_covariance_counts2=_immutable_float(total),
        whitened_residuals=_immutable_float(whitened),
        gaussian_negative_log_likelihood=float(negative_log_likelihood),
    )


def compare_calibrated_detector_prediction(
    context: ExperimentalLikelihoodContext,
    prediction: CalibratedDetectorPrediction,
) -> ExperimentalPredictionComparison:
    """Compare the unambiguous preprocessing-matched output of a calibrated prediction."""

    instrument = context.instrument_context
    identity_pairs = (
        (prediction.instrument_context_id, context.instrument_context_id),
        (
            prediction.instrument_compilation_config_file_sha256,
            context.instrument_compilation_config_file_sha256,
        ),
        (
            prediction.detector_electronics_snapshot_file_sha256,
            instrument.detector_electronics_snapshot_file_sha256,
        ),
        (prediction.preprocessing_id, context.preprocessing_id),
        (
            prediction.preprocessing_config_file_sha256,
            context.preprocessing_config_file_sha256,
        ),
        (prediction.measurement_id, context.measurement_id),
    )
    if any(left != right for left, right in identity_pairs):
        raise ValueError("calibrated prediction and likelihood context identities do not match")
    if dict(prediction.calibration_file_sha256_by_role) != dict(
        instrument.calibration_file_sha256_by_role
    ):
        raise ValueError("calibrated prediction and likelihood calibration identities differ")
    if not np.array_equal(prediction.pixel_index, context.pixel_index):
        raise ValueError("calibrated prediction and likelihood pixel identities do not match")
    return compare_experimental_prediction(context, prediction.predicted_observed_counts)
