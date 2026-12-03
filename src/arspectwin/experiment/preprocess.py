"""Versioned, non-destructive preprocessing for aligned experimental OES observations."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

import numpy as np
import yaml
from numpy.typing import ArrayLike, NDArray
from pydantic import Field

from arspectwin.atomic.io import file_sha256
from arspectwin.experiment.observation import (
    ExperimentalObservation,
    ExperimentalObservationAssembly,
    pixel_channel_sample_labels,
)
from arspectwin.schemas import StrictModel

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]


class ExperimentalPreprocessingConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    preprocessing_id: str = Field(min_length=1)
    review_status: str = Field(min_length=1)
    dark_subtraction_enabled: bool
    dark_match_requirement: Literal["same_exposure_and_detector_settings"]
    negative_corrected_counts_policy: Literal["retain", "mask"]
    uncertainty_mode: Literal["unavailable", "provided"]


@dataclass(frozen=True)
class LoadedExperimentalPreprocessingConfig:
    config: ExperimentalPreprocessingConfig
    path: Path
    file_hash: str


class CountVarianceProvider(Protocol):
    """Plug-in boundary for a separately sourced and reviewed count-variance model."""

    provider_id: str

    def variance_counts2(
        self,
        observation: ExperimentalObservation,
        corrected_counts: FloatArray,
    ) -> ArrayLike: ...


PreprocessingBlockReason = Literal[
    "upstream_observation_blocked",
    "uncertainty_provider_missing",
    "unexpected_uncertainty_provider",
    "invalid_count_variance",
    "variance_provider_error",
    "no_usable_pixels_after_preprocessing",
]


@dataclass(frozen=True)
class PreparedExperimentalObservation:
    preprocessing_id: str
    preprocessing_config_file_sha256: str
    input_observation: ExperimentalObservation
    dark_subtraction_applied: bool
    ablation_override: dict[Literal["dark_subtraction_enabled"], Literal[False]]
    negative_corrected_counts_policy: Literal["retain", "mask"]
    corrected_counts: FloatArray
    negative_corrected_counts_mask: BoolArray
    usable_mask: BoolArray
    uncertainty_status: Literal["unavailable", "provided"]
    variance_provider_id: str | None
    variance_counts2: FloatArray | None

    @property
    def ready_for_weighted_inference(self) -> bool:
        return (
            self.input_observation.approved_for_scientific_use
            and self.variance_counts2 is not None
            and bool(np.any(self.usable_mask))
        )


@dataclass(frozen=True)
class PreprocessedObservationRecord:
    measurement_id: str
    condition_id: str
    replicate_id: str
    status: Literal["processed", "blocked"]
    reason_code: PreprocessingBlockReason | None
    error_message: str | None
    prepared: PreparedExperimentalObservation | None

    def __post_init__(self) -> None:
        has_error = self.reason_code is not None or self.error_message is not None
        if self.status == "processed":
            if self.prepared is None or has_error:
                raise ValueError("processed records cannot contain a blocking reason")
        elif self.prepared is not None or not has_error:
            raise ValueError("blocked preprocessing records require an error and no output")


@dataclass(frozen=True)
class ExperimentalPreprocessingAssembly:
    preprocessing_id: str
    preprocessing_config_file_sha256: str
    input_intake_id: str
    input_manifest_file_sha256: str
    input_intake_report_file_sha256: str
    records: tuple[PreprocessedObservationRecord, ...]

    @property
    def processed_count(self) -> int:
        return sum(record.status == "processed" for record in self.records)

    @property
    def blocked_count(self) -> int:
        return sum(record.status == "blocked" for record in self.records)

    @property
    def weighted_inference_ready_count(self) -> int:
        return sum(
            record.prepared is not None and record.prepared.ready_for_weighted_inference
            for record in self.records
        )


def preprocessed_channel_sample_labels(
    prepared: PreparedExperimentalObservation,
    *,
    channel_ids: tuple[str, ...] | None = None,
    sample_ids: tuple[str, ...] | None = None,
) -> tuple[tuple[str, str], ...]:
    """Expose the same channel/sample compatibility labels after preprocessing."""

    return pixel_channel_sample_labels(
        prepared.input_observation.pixel_index,
        channel_ids=channel_ids,
        sample_ids=sample_ids,
    )


class _PreprocessingError(ValueError):
    def __init__(self, reason_code: PreprocessingBlockReason, message: str) -> None:
        super().__init__(message)
        self.reason_code = reason_code


def load_experimental_preprocessing_config(
    path: str | Path,
) -> LoadedExperimentalPreprocessingConfig:
    """Load the preprocessing policy and retain its exact file identity."""

    config_path = Path(path).resolve()
    payload: Any = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("experimental preprocessing config must be a YAML mapping")
    return LoadedExperimentalPreprocessingConfig(
        config=ExperimentalPreprocessingConfig.model_validate(payload),
        path=config_path,
        file_hash=file_sha256(config_path),
    )


def _immutable_float(values: ArrayLike) -> FloatArray:
    result = np.asarray(values, dtype=np.float64).copy()
    result.flags.writeable = False
    return result


def _immutable_bool(values: ArrayLike) -> BoolArray:
    result = np.asarray(values, dtype=np.bool_).copy()
    result.flags.writeable = False
    return result


def _blocked(
    *,
    measurement_id: str,
    condition_id: str,
    replicate_id: str,
    reason_code: PreprocessingBlockReason,
    error_message: str,
) -> PreprocessedObservationRecord:
    return PreprocessedObservationRecord(
        measurement_id=measurement_id,
        condition_id=condition_id,
        replicate_id=replicate_id,
        status="blocked",
        reason_code=reason_code,
        error_message=error_message,
        prepared=None,
    )


def _provided_variance(
    provider: CountVarianceProvider,
    observation: ExperimentalObservation,
    corrected_counts: FloatArray,
    usable_mask: BoolArray,
) -> FloatArray:
    if not provider.provider_id:
        raise _PreprocessingError(
            "invalid_count_variance",
            "count-variance provider_id must be non-empty",
        )
    try:
        values = np.asarray(
            provider.variance_counts2(observation, corrected_counts),
            dtype=np.float64,
        )
    except Exception as error:
        raise _PreprocessingError(
            "variance_provider_error",
            f"count-variance provider failed: {type(error).__name__}: {error}",
        ) from error
    if values.shape != corrected_counts.shape:
        raise _PreprocessingError(
            "invalid_count_variance",
            "count variance must match the corrected-count shape",
        )
    if not np.all(np.isfinite(values)) or np.any(values < 0.0):
        raise _PreprocessingError(
            "invalid_count_variance",
            "count variance must be finite and non-negative",
        )
    if np.any(values[usable_mask] <= 0.0):
        raise _PreprocessingError(
            "invalid_count_variance",
            "count variance must be positive for every usable pixel",
        )
    return _immutable_float(values)


def _prepare_one(
    observation: ExperimentalObservation,
    *,
    config: ExperimentalPreprocessingConfig,
    config_file_sha256: str,
    variance_provider: CountVarianceProvider | None,
) -> PreparedExperimentalObservation:
    corrected = (
        observation.counts - observation.dark_counts
        if config.dark_subtraction_enabled
        else observation.counts.copy()
    )
    corrected = _immutable_float(corrected)
    negative = _immutable_bool(corrected < 0.0)
    usable = np.asarray(observation.usable_mask, dtype=np.bool_).copy()
    if config.negative_corrected_counts_policy == "mask":
        usable &= ~negative
    usable = _immutable_bool(usable)
    if not np.any(usable):
        raise _PreprocessingError(
            "no_usable_pixels_after_preprocessing",
            f"measurement {observation.measurement_id} has no usable pixels after preprocessing",
        )

    if config.uncertainty_mode == "provided":
        if variance_provider is None:
            raise _PreprocessingError(
                "uncertainty_provider_missing",
                "uncertainty_mode=provided requires a count-variance provider",
            )
        variance = _provided_variance(
            variance_provider,
            observation,
            corrected,
            usable,
        )
        provider_id: str | None = variance_provider.provider_id
    else:
        if variance_provider is not None:
            raise _PreprocessingError(
                "unexpected_uncertainty_provider",
                "uncertainty_mode=unavailable cannot silently ignore a variance provider",
            )
        variance = None
        provider_id = None

    return PreparedExperimentalObservation(
        preprocessing_id=config.preprocessing_id,
        preprocessing_config_file_sha256=config_file_sha256,
        input_observation=observation,
        dark_subtraction_applied=config.dark_subtraction_enabled,
        ablation_override={"dark_subtraction_enabled": False},
        negative_corrected_counts_policy=config.negative_corrected_counts_policy,
        corrected_counts=corrected,
        negative_corrected_counts_mask=negative,
        usable_mask=usable,
        uncertainty_status=config.uncertainty_mode,
        variance_provider_id=provider_id,
        variance_counts2=variance,
    )


def preprocess_experimental_observations(
    observations: ExperimentalObservationAssembly,
    *,
    config: ExperimentalPreprocessingConfig,
    config_file_sha256: str,
    variance_provider: CountVarianceProvider | None = None,
) -> ExperimentalPreprocessingAssembly:
    """Preprocess each loaded input while retaining every blocked or failed record."""

    if not config_file_sha256.startswith("sha256:") or len(config_file_sha256) != 71:
        raise ValueError("preprocessing config hash must use sha256:<64 lowercase hex>")
    records: list[PreprocessedObservationRecord] = []
    for record in observations.records:
        if record.status == "blocked":
            records.append(
                _blocked(
                    measurement_id=record.measurement_id,
                    condition_id=record.condition_id,
                    replicate_id=record.replicate_id,
                    reason_code="upstream_observation_blocked",
                    error_message=(
                        f"upstream reason={record.reason_code}: {record.error_message}"
                    ),
                )
            )
            continue
        assert record.observation is not None
        try:
            prepared = _prepare_one(
                record.observation,
                config=config,
                config_file_sha256=config_file_sha256,
                variance_provider=variance_provider,
            )
        except _PreprocessingError as error:
            records.append(
                _blocked(
                    measurement_id=record.measurement_id,
                    condition_id=record.condition_id,
                    replicate_id=record.replicate_id,
                    reason_code=error.reason_code,
                    error_message=str(error),
                )
            )
            continue
        records.append(
            PreprocessedObservationRecord(
                measurement_id=record.measurement_id,
                condition_id=record.condition_id,
                replicate_id=record.replicate_id,
                status="processed",
                reason_code=None,
                error_message=None,
                prepared=prepared,
            )
        )
    return ExperimentalPreprocessingAssembly(
        preprocessing_id=config.preprocessing_id,
        preprocessing_config_file_sha256=config_file_sha256,
        input_intake_id=observations.intake_id,
        input_manifest_file_sha256=observations.manifest_file_sha256,
        input_intake_report_file_sha256=observations.intake_report_file_sha256,
        records=tuple(records),
    )
