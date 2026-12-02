"""Reference-bound, file-backed full calibration covariance for experimental trials.

The matrix must come from an external calibration analysis. This adapter never
constructs or extrapolates covariance from missing uncertainty components. It
supports exactly one frozen predicted-count vector, not parameter optimization.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Literal

import numpy as np
import yaml
from numpy.typing import ArrayLike, NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.infer.experimental import (
    ExperimentalLikelihoodContext,
    _validated_calibration_covariance,
)
from arspectwin.schemas import LicenseStatus, SourceRecord, StrictModel

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
_FULL_COVERAGE = (
    "wavelength_axis", "ilsf", "relative_response",
    "absolute_conversion", "detector_electronics",
)


class FullCalibrationCovarianceSnapshotSpec(StrictModel):
    """Source, reference prediction, method and identified review file contract."""

    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    snapshot_id: str = Field(min_length=1)
    provider_version: str = Field(min_length=1)
    measurement_id: str = Field(min_length=1)
    instrument_context_id: str = Field(min_length=1)
    calibration_id: str = Field(min_length=1)
    input_manifest_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    input_intake_report_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    input_intake_report_content_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    preprocessing_config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    instrument_compilation_config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    detector_electronics_snapshot_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    calibration_file_sha256_by_role: dict[str, str] = Field(min_length=1)
    source: SourceRecord
    npz_relative_path: str = Field(min_length=1)
    npz_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    method_document_relative_path: str = Field(min_length=1)
    method_document_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    coverage_categories: tuple[str, ...] = Field(min_length=5, max_length=5)
    review_status: Literal["pending_human_review", "approved", "rejected"]
    reviewer: str | None = None
    reviewed_at: datetime | None = None

    @model_validator(mode="after")
    def review_and_coverage(self) -> FullCalibrationCovarianceSnapshotSpec:
        if self.coverage_categories != _FULL_COVERAGE:
            raise ValueError("covariance snapshot requires ordered full five-category coverage")
        if self.source.source_hash != self.npz_file_sha256:
            raise ValueError("covariance source hash must identify the exact NPZ file")
        if any(
            not role or not digest.startswith("sha256:") or len(digest) != 71
            or any(character not in "0123456789abcdef" for character in digest[7:])
            for role, digest in self.calibration_file_sha256_by_role.items()
        ):
            raise ValueError("covariance calibration file hashes must be complete SHA-256 values")
        if self.review_status == "approved":
            if not self.reviewer or self.reviewed_at is None:
                raise ValueError("approved covariance requires an identified reviewer and date")
            if self.reviewed_at.tzinfo is None or self.reviewed_at.utcoffset() is None:
                raise ValueError("approved covariance review date needs a timezone offset")
            if self.source.license_status is not LicenseStatus.REVIEWED:
                raise ValueError("approved covariance requires reviewed source rights")
        elif self.reviewer is not None or self.reviewed_at is not None:
            raise ValueError("pending/rejected covariance must not carry approval metadata")
        return self


def _confined_file(data_root: Path, relative_path: str) -> Path:
    if "\\" in relative_path:
        raise ValueError("covariance paths must use relative POSIX separators")
    relative = PurePosixPath(relative_path)
    if relative.is_absolute() or not relative.parts or any(
        part in (".", "..") for part in relative.parts
    ):
        raise ValueError("covariance source path must remain inside the data root")
    candidate = data_root.joinpath(*relative.parts).resolve()
    if not candidate.is_relative_to(data_root):
        raise ValueError("covariance source path escapes the data root")
    return candidate


def _immutable_float(values: ArrayLike) -> FloatArray:
    copied = np.asarray(values, dtype=np.float64).copy()
    copied.flags.writeable = False
    return copied


def _immutable_int(values: ArrayLike) -> IntArray:
    copied = np.asarray(values, dtype=np.int64).copy()
    copied.flags.writeable = False
    return copied


@dataclass(frozen=True)
class StaticFullCalibrationCovarianceProvider:
    """One frozen prediction only; every call rechecks exact source-file identities."""

    provider_id: str
    provider_version: str
    implementation_sha256: str
    coverage_declaration: Literal["full_instrument_calibration"]
    approved_for_scientific_use: bool
    review_status: Literal["pending_human_review", "approved", "rejected"]
    reviewer: str | None
    reviewed_at: datetime | None
    snapshot_id: str
    source: SourceRecord
    measurement_id: str
    instrument_context_id: str
    calibration_id: str
    input_manifest_file_sha256: str
    input_intake_report_file_sha256: str
    input_intake_report_content_sha256: str
    preprocessing_config_file_sha256: str
    instrument_compilation_config_file_sha256: str
    detector_electronics_snapshot_file_sha256: str
    calibration_file_sha256_by_role: Mapping[str, str]
    metadata_path: Path
    metadata_file_sha256: str
    npz_path: Path
    npz_file_sha256: str
    method_document_path: Path
    method_document_sha256: str
    pixel_index: IntArray
    reference_predicted_counts: FloatArray
    covariance_matrix_counts2: FloatArray
    scope: Literal["static_reference_prediction_only"] = "static_reference_prediction_only"

    def covariance_counts2(
        self,
        predicted_counts: FloatArray,
        context: ExperimentalLikelihoodContext,
    ) -> FloatArray:
        for path, expected in (
            (self.metadata_path, self.metadata_file_sha256),
            (self.npz_path, self.npz_file_sha256),
            (self.method_document_path, self.method_document_sha256),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"static calibration covariance source changed: {path.name}")
        if (
            context.measurement_id != self.measurement_id
            or context.instrument_context_id != self.instrument_context_id
            or context.instrument_context.input_calibration_id != self.calibration_id
        ):
            raise ValueError("static calibration covariance context identity differs")
        instrument = context.instrument_context
        if (
            instrument.input_manifest_file_sha256 != self.input_manifest_file_sha256
            or instrument.input_intake_report_file_sha256
            != self.input_intake_report_file_sha256
            or instrument.input_intake_report_content_sha256
            != self.input_intake_report_content_sha256
            or context.preprocessing_config_file_sha256
            != self.preprocessing_config_file_sha256
            or instrument.compilation_config_file_sha256
            != self.instrument_compilation_config_file_sha256
            or instrument.detector_electronics_snapshot_file_sha256
            != self.detector_electronics_snapshot_file_sha256
            or dict(instrument.calibration_file_sha256_by_role)
            != self.calibration_file_sha256_by_role
        ):
            raise ValueError(
                "static calibration covariance intake/calibration file identity differs"
            )
        if not np.array_equal(context.pixel_index, self.pixel_index):
            raise ValueError("static calibration covariance pixel axis differs")
        if not np.array_equal(predicted_counts, self.reference_predicted_counts):
            raise ValueError(
                "static calibration covariance is valid only for its frozen reference prediction"
            )
        return self.covariance_matrix_counts2


def load_full_calibration_covariance_snapshot(
    metadata_path: str | Path,
    *,
    data_root: str | Path,
) -> StaticFullCalibrationCovarianceProvider:
    """Load externally supplied count² covariance without inventing missing coverage."""

    root = Path(data_root).resolve()
    metadata = Path(metadata_path).resolve()
    if not metadata.is_relative_to(root):
        raise ValueError("covariance metadata must be inside the declared data root")
    initial_metadata_hash = file_sha256(metadata)
    with metadata.open("r", encoding="utf-8") as stream:
        payload = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("calibration covariance metadata must be a YAML mapping")
    spec = FullCalibrationCovarianceSnapshotSpec.model_validate(payload)
    matrix_path = _confined_file(root, spec.npz_relative_path)
    method_path = _confined_file(root, spec.method_document_relative_path)
    if file_sha256(matrix_path) != spec.npz_file_sha256:
        raise ValueError("covariance NPZ file hash does not match metadata")
    if file_sha256(method_path) != spec.method_document_sha256:
        raise ValueError("covariance method document hash does not match metadata")
    with np.load(matrix_path, allow_pickle=False) as archive:
        if set(archive.files) != {
            "pixel_index", "reference_predicted_counts", "covariance_counts2"
        }:
            raise ValueError("covariance NPZ needs the exact three named arrays")
        pixel_raw = archive["pixel_index"]
        reference_raw = archive["reference_predicted_counts"]
        matrix_raw = archive["covariance_counts2"]
    if pixel_raw.dtype != np.dtype("int64") or pixel_raw.ndim != 1:
        raise ValueError("covariance pixel_index must be a one-dimensional int64 array")
    if pixel_raw.size == 0 or np.any(np.diff(pixel_raw) <= 0):
        raise ValueError("covariance pixel_index must be nonempty and strictly increasing")
    if reference_raw.dtype != np.dtype("float64") or reference_raw.shape != pixel_raw.shape:
        raise ValueError("reference_predicted_counts must be float64 and pixel-aligned")
    if not np.all(np.isfinite(reference_raw)) or np.any(reference_raw < 0.0):
        raise ValueError("reference_predicted_counts must be finite and nonnegative")
    if matrix_raw.dtype != np.dtype("float64"):
        raise ValueError("covariance_counts2 must be a float64 matrix")
    covariance = _validated_calibration_covariance(
        matrix_raw, pixel_count=int(pixel_raw.size)
    )
    metadata_hash = file_sha256(metadata)
    if (
        metadata_hash != initial_metadata_hash
        or
        file_sha256(matrix_path) != spec.npz_file_sha256
        or file_sha256(method_path) != spec.method_document_sha256
    ):
        raise ValueError("calibration covariance source changed during load")
    approved = spec.review_status == "approved"
    return StaticFullCalibrationCovarianceProvider(
        provider_id=spec.snapshot_id,
        provider_version=spec.provider_version,
        implementation_sha256=file_sha256(Path(__file__)),
        coverage_declaration="full_instrument_calibration",
        approved_for_scientific_use=approved,
        review_status=spec.review_status,
        reviewer=spec.reviewer,
        reviewed_at=spec.reviewed_at,
        snapshot_id=spec.snapshot_id,
        source=spec.source,
        measurement_id=spec.measurement_id,
        instrument_context_id=spec.instrument_context_id,
        calibration_id=spec.calibration_id,
        input_manifest_file_sha256=spec.input_manifest_file_sha256,
        input_intake_report_file_sha256=spec.input_intake_report_file_sha256,
        input_intake_report_content_sha256=spec.input_intake_report_content_sha256,
        preprocessing_config_file_sha256=spec.preprocessing_config_file_sha256,
        instrument_compilation_config_file_sha256=(
            spec.instrument_compilation_config_file_sha256
        ),
        detector_electronics_snapshot_file_sha256=(
            spec.detector_electronics_snapshot_file_sha256
        ),
        calibration_file_sha256_by_role=MappingProxyType(
            dict(spec.calibration_file_sha256_by_role)
        ),
        metadata_path=metadata,
        metadata_file_sha256=metadata_hash,
        npz_path=matrix_path,
        npz_file_sha256=spec.npz_file_sha256,
        method_document_path=method_path,
        method_document_sha256=spec.method_document_sha256,
        pixel_index=_immutable_int(pixel_raw),
        reference_predicted_counts=_immutable_float(reference_raw),
        covariance_matrix_counts2=_immutable_float(covariance),
    )
