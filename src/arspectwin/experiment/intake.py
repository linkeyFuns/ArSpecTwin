"""Strict, non-destructive intake checks for real OES and calibration exports."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import yaml
from pydantic import Field, field_validator, model_validator

from arspectwin.schemas import DatasetRole, LicenseStatus, StrictModel, WavelengthMedium


class ExperimentFileRole(StrEnum):
    SAMPLE_SPECTRUM = "sample_spectrum"
    DARK_SPECTRUM = "dark_spectrum"
    DETECTOR_MASK = "detector_mask"
    WAVELENGTH_CALIBRATION = "wavelength_calibration"
    ILSF_CALIBRATION = "ilsf_calibration"
    RELATIVE_RESPONSE_CALIBRATION = "relative_response_calibration"


class HumanReviewStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


_REQUIRED_COLUMNS: dict[ExperimentFileRole, frozenset[str]] = {
    ExperimentFileRole.DETECTOR_MASK: frozenset(
        {"pixel_index", "saturated", "bad_pixel", "cosmic_ray"}
    ),
    ExperimentFileRole.WAVELENGTH_CALIBRATION: frozenset(
        {"pixel_index", "wavelength_m", "wavelength_standard_uncertainty_m"}
    ),
    ExperimentFileRole.ILSF_CALIBRATION: frozenset(
        {"wavelength_m", "ilsf_fwhm_m", "ilsf_lorentz_fraction"}
    ),
    ExperimentFileRole.RELATIVE_RESPONSE_CALIBRATION: frozenset(
        {"wavelength_m", "relative_response", "relative_standard_uncertainty"}
    ),
}

_CANONICAL_UNITS = {
    "pixel_index": "dimensionless",
    "counts": "count",
    "wavelength_m": "m",
    "wavelength_standard_uncertainty_m": "m",
    "ilsf_fwhm_m": "m",
    "ilsf_lorentz_fraction": "dimensionless",
    "relative_response": "dimensionless",
    "relative_standard_uncertainty": "dimensionless",
    "saturated": "dimensionless",
    "bad_pixel": "dimensionless",
    "cosmic_ray": "dimensionless",
}


class ExperimentFileRecord(StrictModel):
    file_id: str = Field(min_length=1)
    role: ExperimentFileRole
    relative_path: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    source_name: str = Field(min_length=1)
    source_version: str = Field(min_length=1)
    access_date: date
    license_status: LicenseStatus
    columns: tuple[str, ...] = Field(min_length=1)
    units: dict[str, str]

    @field_validator("relative_path")
    @classmethod
    def relative_path_is_portable_and_confined(cls, value: str) -> str:
        if "\\" in value:
            raise ValueError("relative_path must use forward slashes")
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or "." in path.parts:
            raise ValueError("relative_path must stay below the supplied data root")
        return value

    @model_validator(mode="after")
    def validate_columns_and_units(self) -> ExperimentFileRecord:
        if len(self.columns) != len(set(self.columns)):
            raise ValueError("file columns must be unique")
        if set(self.units) != set(self.columns) or any(not unit for unit in self.units.values()):
            raise ValueError("units must define every file column exactly once")
        if self.role in {
            ExperimentFileRole.SAMPLE_SPECTRUM,
            ExperimentFileRole.DARK_SPECTRUM,
        } and (
            "counts" not in self.columns
            or not {
                "pixel_index",
                "wavelength_m",
            }.intersection(self.columns)
        ):
            raise ValueError("spectrum files require counts and a pixel or wavelength axis")
        required = _REQUIRED_COLUMNS.get(self.role)
        if required is not None and not required.issubset(self.columns):
            raise ValueError(f"{self.role.value} is missing required columns")
        for column, expected_unit in _CANONICAL_UNITS.items():
            if column in self.units and self.units[column] != expected_unit:
                raise ValueError(f"{column} must use unit {expected_unit}")
        return self


class CalibrationBundleRecord(StrictModel):
    calibration_id: str = Field(min_length=1)
    wavelength_file_id: str = Field(min_length=1)
    ilsf_file_id: str = Field(min_length=1)
    relative_response_file_id: str = Field(min_length=1)
    wavelength_medium: WavelengthMedium | None = None


class MeasurementRecord(StrictModel):
    measurement_id: str = Field(min_length=1)
    condition_id: str = Field(min_length=1)
    replicate_id: str = Field(min_length=1)
    acquired_at: datetime
    dataset_role: DatasetRole
    spectrum_file_id: str = Field(min_length=1)
    dark_file_id: str = Field(min_length=1)
    detector_mask_file_id: str | None = None
    calibration_id: str = Field(min_length=1)
    pressure_Pa: float = Field(gt=0.0)
    exposure_s: float = Field(gt=0.0)
    quality_flags: tuple[str, ...] = ()

    @model_validator(mode="after")
    def require_acquisition_timezone(self) -> MeasurementRecord:
        if self.acquired_at.tzinfo is None or self.acquired_at.utcoffset() is None:
            raise ValueError("acquired_at must include a timezone offset")
        return self


class HumanReviewChecks(StrictModel):
    line_selection_reviewed: bool = False
    calibration_provenance_reviewed: bool = False
    experimental_conditions_reviewed: bool = False
    data_rights_reviewed: bool = False


class HumanReviewRecord(StrictModel):
    status: HumanReviewStatus = HumanReviewStatus.PENDING
    reviewer: str | None = None
    reviewed_at: datetime | None = None
    checks: HumanReviewChecks = HumanReviewChecks()
    notes: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_review_identity(self) -> HumanReviewRecord:
        decided = self.status in {HumanReviewStatus.APPROVED, HumanReviewStatus.REJECTED}
        if decided and (not self.reviewer or self.reviewed_at is None):
            raise ValueError("decided human review requires reviewer and reviewed_at")
        if decided and (
            self.reviewed_at is None
            or self.reviewed_at.tzinfo is None
            or self.reviewed_at.utcoffset() is None
        ):
            raise ValueError("reviewed_at must include a timezone offset")
        if self.status is HumanReviewStatus.PENDING and (
            self.reviewer is not None or self.reviewed_at is not None
        ):
            raise ValueError("pending human review cannot claim a reviewer or review time")
        if self.status is HumanReviewStatus.APPROVED and not all(
            bool(value) for value in self.checks.model_dump().values()
        ):
            raise ValueError("approved intake requires all human review checks")
        return self


class ExperimentIntakeManifest(StrictModel):
    schema_version: Literal["1.0.0"]
    intake_id: str = Field(min_length=1)
    experiment_protocol_id: str = Field(min_length=1)
    instrument_id: str = Field(min_length=1)
    files: tuple[ExperimentFileRecord, ...] = Field(min_length=1)
    calibration_bundles: tuple[CalibrationBundleRecord, ...] = Field(min_length=1)
    measurements: tuple[MeasurementRecord, ...] = Field(min_length=1)
    human_review: HumanReviewRecord

    @model_validator(mode="after")
    def validate_references_and_review_scope(self) -> ExperimentIntakeManifest:
        file_ids = [record.file_id for record in self.files]
        relative_paths = [record.relative_path for record in self.files]
        calibration_ids = [record.calibration_id for record in self.calibration_bundles]
        measurement_ids = [record.measurement_id for record in self.measurements]
        measurement_keys = [
            (record.condition_id, record.replicate_id) for record in self.measurements
        ]
        spectrum_file_ids = [record.spectrum_file_id for record in self.measurements]
        for label, values in (
            ("file ID", file_ids),
            ("relative file path", relative_paths),
            ("calibration ID", calibration_ids),
            ("measurement ID", measurement_ids),
            ("condition/replicate pair", measurement_keys),
            ("measurement spectrum assignment", spectrum_file_ids),
        ):
            if len(values) != len(set(values)):
                raise ValueError(f"duplicate {label}")

        files_by_id = {record.file_id: record for record in self.files}
        expected_calibration_roles = (
            ("wavelength_file_id", ExperimentFileRole.WAVELENGTH_CALIBRATION),
            ("ilsf_file_id", ExperimentFileRole.ILSF_CALIBRATION),
            (
                "relative_response_file_id",
                ExperimentFileRole.RELATIVE_RESPONSE_CALIBRATION,
            ),
        )
        for bundle in self.calibration_bundles:
            for field_name, expected_role in expected_calibration_roles:
                file_id = str(getattr(bundle, field_name))
                file_record = files_by_id.get(file_id)
                if file_record is None or file_record.role is not expected_role:
                    raise ValueError(
                        f"{field_name} must reference one {expected_role.value} file"
                    )

        known_calibrations = set(calibration_ids)
        expected_measurement_roles = (
            ("spectrum_file_id", ExperimentFileRole.SAMPLE_SPECTRUM, False),
            ("dark_file_id", ExperimentFileRole.DARK_SPECTRUM, False),
            ("detector_mask_file_id", ExperimentFileRole.DETECTOR_MASK, True),
        )
        for measurement in self.measurements:
            if measurement.calibration_id not in known_calibrations:
                raise ValueError("measurement references an unknown calibration ID")
            for field_name, expected_role, optional in expected_measurement_roles:
                file_id = getattr(measurement, field_name)
                if optional and file_id is None:
                    continue
                file_record = files_by_id.get(str(file_id))
                if file_record is None or file_record.role is not expected_role:
                    raise ValueError(
                        f"{field_name} must reference one {expected_role.value} file"
                    )

        if self.human_review.status is HumanReviewStatus.APPROVED and any(
            record.license_status is LicenseStatus.UNKNOWN for record in self.files
        ):
            raise ValueError("approved intake cannot contain unknown file rights")
        return self


@dataclass(frozen=True)
class LoadedExperimentIntakeManifest:
    manifest: ExperimentIntakeManifest
    path: Path
    file_hash: str


class IntakeFileInspection(StrictModel):
    file_id: str
    role: ExperimentFileRole
    relative_path: str
    status: Literal["verified", "failed"]
    expected_sha256: str
    actual_sha256: str | None = None
    row_count: int | None = Field(default=None, ge=0)
    error_type: str | None = None
    error_message: str | None = None


class IntakeMeasurementInspection(StrictModel):
    measurement_id: str
    condition_id: str
    replicate_id: str
    dataset_role: DatasetRole
    status: Literal["machine_valid", "blocked_by_file_failure"]
    blocking_file_ids: tuple[str, ...] = ()


IntakeStatus = Literal[
    "machine_validation_failed",
    "ready_for_human_review",
    "human_review_rejected",
    "approved",
]


class ExperimentIntakeReport(StrictModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    intake_id: str
    experiment_protocol_id: str
    instrument_id: str
    manifest_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    data_root: str
    status: IntakeStatus
    human_review_status: HumanReviewStatus
    file_count: int = Field(ge=1)
    verified_file_count: int = Field(ge=0)
    failed_file_count: int = Field(ge=0)
    files: tuple[IntakeFileInspection, ...]
    measurement_count: int = Field(ge=1)
    machine_valid_measurement_count: int = Field(ge=0)
    blocked_measurement_count: int = Field(ge=0)
    measurements: tuple[IntakeMeasurementInspection, ...]


@dataclass(frozen=True)
class LoadedExperimentIntakeReport:
    report: ExperimentIntakeReport
    path: Path
    file_hash: str
    content_sha256: str


class _CSVFormatError(ValueError):
    pass


class _NumericContentError(ValueError):
    pass


def _file_sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def load_experiment_intake_manifest(path: str | Path) -> LoadedExperimentIntakeManifest:
    """Load a strict YAML intake manifest without reading or modifying referenced data files."""

    resolved = Path(path).resolve()
    raw: Any = yaml.safe_load(resolved.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("experiment intake manifest must be a YAML mapping")
    return LoadedExperimentIntakeManifest(
        manifest=ExperimentIntakeManifest.model_validate(raw),
        path=resolved,
        file_hash=_file_sha256(resolved),
    )


def _resolved_data_file(data_root: Path, relative_path: str) -> Path:
    parts = PurePosixPath(relative_path).parts
    candidate = data_root.joinpath(*parts).resolve()
    if not candidate.is_relative_to(data_root):
        raise ValueError("resolved file path escapes the supplied data root")
    return candidate


def _read_numeric_csv(path: Path, record: ExperimentFileRecord) -> int:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        try:
            header = tuple(next(reader))
        except StopIteration as error:
            raise _CSVFormatError("CSV file is empty") from error
        if header != record.columns:
            raise _CSVFormatError("CSV header does not exactly match manifest columns")
        raw_rows = list(reader)
    if not raw_rows:
        raise _CSVFormatError("CSV file has no data rows")
    values_by_column: dict[str, list[float]] = {column: [] for column in header}
    for row_index, row in enumerate(raw_rows, start=2):
        if len(row) != len(header) or any(value.strip() == "" for value in row):
            raise _CSVFormatError(f"CSV row {row_index} is incomplete")
        for column, raw_value in zip(header, row, strict=True):
            try:
                value = float(raw_value)
            except ValueError as error:
                raise _NumericContentError(
                    f"CSV row {row_index} column {column} is not numeric"
                ) from error
            if not math.isfinite(value):
                raise _NumericContentError(
                    f"CSV row {row_index} column {column} is not finite"
                )
            values_by_column[column].append(value)

    def require_strictly_increasing(column: str) -> None:
        values = values_by_column[column]
        if any(right <= left for left, right in zip(values, values[1:], strict=False)):
            raise _NumericContentError(f"{column} must be strictly increasing")

    if "pixel_index" in values_by_column:
        pixels = values_by_column["pixel_index"]
        if any(value < 0.0 or not value.is_integer() for value in pixels):
            raise _NumericContentError("pixel_index must contain non-negative integers")
        require_strictly_increasing("pixel_index")
    if "wavelength_m" in values_by_column:
        if any(value <= 0.0 for value in values_by_column["wavelength_m"]):
            raise _NumericContentError("wavelength_m must be positive")
        require_strictly_increasing("wavelength_m")
    for column in ("counts", "wavelength_standard_uncertainty_m", "relative_response"):
        if column in values_by_column and any(value < 0.0 for value in values_by_column[column]):
            raise _NumericContentError(f"{column} must be non-negative")
    if "relative_standard_uncertainty" in values_by_column and any(
        value < 0.0 for value in values_by_column["relative_standard_uncertainty"]
    ):
        raise _NumericContentError("relative_standard_uncertainty must be non-negative")
    if "ilsf_fwhm_m" in values_by_column and any(
        value <= 0.0 for value in values_by_column["ilsf_fwhm_m"]
    ):
        raise _NumericContentError("ilsf_fwhm_m must be positive")
    if "ilsf_lorentz_fraction" in values_by_column and any(
        value < 0.0 or value > 1.0 for value in values_by_column["ilsf_lorentz_fraction"]
    ):
        raise _NumericContentError("ilsf_lorentz_fraction must lie in [0, 1]")
    for column in ("saturated", "bad_pixel", "cosmic_ray"):
        if column in values_by_column and any(
            value not in {0.0, 1.0} for value in values_by_column[column]
        ):
            raise _NumericContentError(f"{column} must use zero/one values")
    return len(raw_rows)


def _inspect_file(data_root: Path, record: ExperimentFileRecord) -> IntakeFileInspection:
    actual_hash: str | None = None
    try:
        path = _resolved_data_file(data_root, record.relative_path)
        if not path.is_file():
            raise FileNotFoundError(f"referenced data file does not exist: {record.relative_path}")
        actual_hash = _file_sha256(path)
        if actual_hash != record.sha256:
            return IntakeFileInspection(
                file_id=record.file_id,
                role=record.role,
                relative_path=record.relative_path,
                status="failed",
                expected_sha256=record.sha256,
                actual_sha256=actual_hash,
                error_type="FileHashMismatch",
                error_message="file SHA-256 does not match the intake manifest",
            )
        row_count = _read_numeric_csv(path, record)
        return IntakeFileInspection(
            file_id=record.file_id,
            role=record.role,
            relative_path=record.relative_path,
            status="verified",
            expected_sha256=record.sha256,
            actual_sha256=actual_hash,
            row_count=row_count,
        )
    except FileNotFoundError as error:
        error_type = "FileNotFound"
        error_message = str(error)
    except _CSVFormatError as error:
        error_type = "CSVFormatError"
        error_message = str(error)
    except _NumericContentError as error:
        error_type = "NumericContentError"
        error_message = str(error)
    except (OSError, ValueError) as error:
        error_type = type(error).__name__
        error_message = str(error)
    return IntakeFileInspection(
        file_id=record.file_id,
        role=record.role,
        relative_path=record.relative_path,
        status="failed",
        expected_sha256=record.sha256,
        actual_sha256=actual_hash,
        error_type=error_type,
        error_message=error_message,
    )


def inspect_experiment_intake(
    loaded: LoadedExperimentIntakeManifest,
    *,
    data_root: str | Path,
) -> ExperimentIntakeReport:
    """Inspect every declared file and retain an explicit result for every entry."""

    resolved_root = Path(data_root).resolve()
    files = tuple(_inspect_file(resolved_root, record) for record in loaded.manifest.files)
    failed_count = sum(record.status == "failed" for record in files)
    failed_file_ids = {record.file_id for record in files if record.status == "failed"}
    bundles_by_id = {
        bundle.calibration_id: bundle for bundle in loaded.manifest.calibration_bundles
    }
    measurements: list[IntakeMeasurementInspection] = []
    for measurement in loaded.manifest.measurements:
        bundle = bundles_by_id[measurement.calibration_id]
        dependencies = (
            measurement.spectrum_file_id,
            measurement.dark_file_id,
            *(
                (measurement.detector_mask_file_id,)
                if measurement.detector_mask_file_id is not None
                else ()
            ),
            bundle.wavelength_file_id,
            bundle.ilsf_file_id,
            bundle.relative_response_file_id,
        )
        blocking = tuple(file_id for file_id in dependencies if file_id in failed_file_ids)
        measurements.append(
            IntakeMeasurementInspection(
                measurement_id=measurement.measurement_id,
                condition_id=measurement.condition_id,
                replicate_id=measurement.replicate_id,
                dataset_role=measurement.dataset_role,
                status="blocked_by_file_failure" if blocking else "machine_valid",
                blocking_file_ids=blocking,
            )
        )
    blocked_measurement_count = sum(
        measurement.status == "blocked_by_file_failure" for measurement in measurements
    )
    if failed_count:
        status: IntakeStatus = "machine_validation_failed"
    elif loaded.manifest.human_review.status is HumanReviewStatus.APPROVED:
        status = "approved"
    elif loaded.manifest.human_review.status is HumanReviewStatus.REJECTED:
        status = "human_review_rejected"
    else:
        status = "ready_for_human_review"
    return ExperimentIntakeReport(
        intake_id=loaded.manifest.intake_id,
        experiment_protocol_id=loaded.manifest.experiment_protocol_id,
        instrument_id=loaded.manifest.instrument_id,
        manifest_file_sha256=loaded.file_hash,
        data_root=str(resolved_root),
        status=status,
        human_review_status=loaded.manifest.human_review.status,
        file_count=len(files),
        verified_file_count=len(files) - failed_count,
        failed_file_count=failed_count,
        files=files,
        measurement_count=len(measurements),
        machine_valid_measurement_count=len(measurements) - blocked_measurement_count,
        blocked_measurement_count=blocked_measurement_count,
        measurements=tuple(measurements),
    )


def write_experiment_intake_report(
    report: ExperimentIntakeReport,
    output_path: str | Path,
) -> Path:
    """Write a content-hashed audit report without modifying source files or overwriting output."""

    destination = Path(output_path).resolve()
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite existing intake report: {destination}")
    payload = report.model_dump(mode="json")
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    payload["content_sha256"] = hashlib.sha256(canonical).hexdigest()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return destination


def load_experiment_intake_report(path: str | Path) -> LoadedExperimentIntakeReport:
    """Load an intake audit report and independently verify its canonical content hash."""

    resolved = Path(path).resolve()
    raw: Any = json.loads(resolved.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("experiment intake report must be a JSON mapping")
    payload = dict(raw)
    expected_hash = payload.pop("content_sha256", None)
    if not isinstance(expected_hash, str) or len(expected_hash) != 64:
        raise ValueError("experiment intake report content hash is missing or invalid")
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    actual_hash = hashlib.sha256(canonical).hexdigest()
    if actual_hash != expected_hash:
        raise ValueError("experiment intake report content hash does not match")
    return LoadedExperimentIntakeReport(
        report=ExperimentIntakeReport.model_validate(payload),
        path=resolved,
        file_hash=_file_sha256(resolved),
        content_sha256=actual_hash,
    )
