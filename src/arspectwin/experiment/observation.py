"""Read-only adapter from an audited intake to aligned experimental OES arrays."""

from __future__ import annotations

import csv
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic.io import file_sha256
from arspectwin.experiment.intake import (
    ExperimentFileRecord,
    ExperimentFileRole,
    HumanReviewStatus,
    LoadedExperimentIntakeManifest,
    LoadedExperimentIntakeReport,
    MeasurementRecord,
)
from arspectwin.schemas import WavelengthMedium

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
BoolArray = NDArray[np.bool_]


class ObservationReviewPolicy(StrEnum):
    APPROVED_ONLY = "approved_only"
    MACHINE_VALID = "machine_valid"


ObservationBlockReason = Literal[
    "human_review_not_approved",
    "human_review_rejected",
    "intake_file_failure",
    "missing_detector_mask",
    "missing_wavelength_medium",
    "source_file_changed",
    "csv_contract_error",
    "pixel_alignment_error",
    "calibration_coverage_error",
    "no_usable_pixels",
]


@dataclass(frozen=True)
class ExperimentalObservation:
    """Unmodified measured arrays plus their exact calibration and review identities."""

    intake_id: str
    instrument_id: str
    measurement_id: str
    condition_id: str
    replicate_id: str
    calibration_id: str
    wavelength_medium: WavelengthMedium
    exposure_s: float
    manifest_file_sha256: str
    intake_report_file_sha256: str
    intake_report_content_sha256: str
    file_sha256_by_role: Mapping[str, str]
    source_files: tuple[ExperimentFileRecord, ...]
    approved_for_scientific_use: bool
    pixel_index: IntArray
    counts: FloatArray
    dark_counts: FloatArray
    wavelength_m: FloatArray
    wavelength_standard_uncertainty_m: FloatArray
    ilsf_wavelength_m: FloatArray
    ilsf_fwhm_m: FloatArray
    ilsf_lorentz_fraction: FloatArray
    response_wavelength_m: FloatArray
    relative_response: FloatArray
    relative_response_standard_uncertainty: FloatArray
    saturated_mask: BoolArray
    bad_pixel_mask: BoolArray
    cosmic_ray_mask: BoolArray
    usable_mask: BoolArray


@dataclass(frozen=True)
class ExperimentalObservationRecord:
    measurement_id: str
    condition_id: str
    replicate_id: str
    status: Literal["loaded", "blocked"]
    reason_code: ObservationBlockReason | None
    error_message: str | None
    observation: ExperimentalObservation | None

    def __post_init__(self) -> None:
        if self.status == "loaded":
            has_block = self.reason_code is not None or self.error_message is not None
            if self.observation is None or has_block:
                raise ValueError("loaded observation records cannot contain a blocking reason")
        elif self.observation is not None or self.reason_code is None or self.error_message is None:
            raise ValueError("blocked observation records require a reason and no observation")


@dataclass(frozen=True)
class ExperimentalObservationAssembly:
    intake_id: str
    manifest_file_sha256: str
    intake_report_file_sha256: str
    review_policy: ObservationReviewPolicy
    records: tuple[ExperimentalObservationRecord, ...]

    @property
    def loaded_count(self) -> int:
        return sum(record.status == "loaded" for record in self.records)

    @property
    def blocked_count(self) -> int:
        return sum(record.status == "blocked" for record in self.records)

    @property
    def approved_for_scientific_use_count(self) -> int:
        return sum(
            record.observation is not None
            and record.observation.approved_for_scientific_use
            for record in self.records
        )


def pixel_channel_sample_labels(
    pixel_index: IntArray,
    *,
    channel_ids: Sequence[str] | None = None,
    sample_ids: Sequence[str] | None = None,
) -> tuple[tuple[str, str], ...]:
    """Attach explicit channel/sample labels without changing legacy pixel arrays."""

    pixels = np.asarray(pixel_index, dtype=np.int64)
    if pixels.ndim != 1:
        raise ValueError("pixel_index must be one-dimensional")
    channels = tuple(channel_ids) if channel_ids is not None else tuple(
        f"pixel-{int(pixel)}" for pixel in pixels
    )
    samples = tuple(sample_ids) if sample_ids is not None else ("sample",) * pixels.size
    if len(channels) != pixels.size or len(samples) != pixels.size:
        raise ValueError("channel and sample labels must match the pixel count")
    if any(not label.strip() for label in (*channels, *samples)):
        raise ValueError("channel and sample labels must be non-empty")
    return tuple(zip(channels, samples, strict=True))


class _ObservationAdapterError(ValueError):
    def __init__(self, reason_code: ObservationBlockReason, message: str) -> None:
        super().__init__(message)
        self.reason_code = reason_code


def _resolve_data_file(data_root: Path, record: ExperimentFileRecord) -> Path:
    candidate = data_root.joinpath(*PurePosixPath(record.relative_path).parts).resolve()
    if not candidate.is_relative_to(data_root):
        raise _ObservationAdapterError(
            "csv_contract_error",
            f"resolved path escapes data root: {record.file_id}",
        )
    return candidate


def _read_numeric_csv(data_root: Path, record: ExperimentFileRecord) -> dict[str, FloatArray]:
    path = _resolve_data_file(data_root, record)
    if file_sha256(path) != record.sha256:
        raise _ObservationAdapterError(
            "source_file_changed",
            f"source file hash changed after intake: {record.file_id}",
        )
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != record.columns:
            raise _ObservationAdapterError(
                "csv_contract_error",
                f"CSV header changed after intake: {record.file_id}",
            )
        values: dict[str, list[float]] = {column: [] for column in record.columns}
        try:
            for row in reader:
                for column in record.columns:
                    values[column].append(float(row[column]))
        except (KeyError, TypeError, ValueError) as error:
            raise _ObservationAdapterError(
                "csv_contract_error",
                f"CSV numeric content changed after intake: {record.file_id}",
            ) from error
    if not values or not next(iter(values.values())):
        raise _ObservationAdapterError(
            "csv_contract_error",
            f"CSV contains no measurement rows: {record.file_id}",
        )
    return {
        column: np.asarray(column_values, dtype=np.float64)
        for column, column_values in values.items()
    }


def _immutable_array(
    values: NDArray[np.generic], dtype: np.dtype[np.generic]
) -> NDArray[np.generic]:
    result = np.asarray(values, dtype=dtype).copy()
    result.flags.writeable = False
    return result


def _pixel_index(table: dict[str, FloatArray], *, file_id: str) -> IntArray:
    values = table.get("pixel_index")
    if values is None or np.any(values < 0.0) or np.any(values != np.floor(values)):
        raise _ObservationAdapterError(
            "csv_contract_error",
            f"pixel_index is missing or invalid: {file_id}",
        )
    return np.asarray(_immutable_array(values, np.dtype(np.int64)), dtype=np.int64)


def _assert_same_pixels(reference: IntArray, candidate: IntArray, *, label: str) -> None:
    if not np.array_equal(reference, candidate):
        raise _ObservationAdapterError(
            "pixel_alignment_error",
            f"{label} pixel_index does not match the sample spectrum",
        )


def _validate_report_binding(
    manifest: LoadedExperimentIntakeManifest,
    report: LoadedExperimentIntakeReport,
    data_root: Path,
) -> None:
    if report.report.manifest_file_sha256 != manifest.file_hash:
        raise ValueError("intake report manifest hash does not match the supplied manifest")
    identity_pairs = (
        (report.report.intake_id, manifest.manifest.intake_id, "intake ID"),
        (report.report.instrument_id, manifest.manifest.instrument_id, "instrument ID"),
        (
            report.report.experiment_protocol_id,
            manifest.manifest.experiment_protocol_id,
            "experiment protocol ID",
        ),
    )
    for actual, expected, label in identity_pairs:
        if actual != expected:
            raise ValueError(f"intake report {label} does not match the supplied manifest")
    if Path(report.report.data_root).resolve() != data_root:
        raise ValueError("intake report data root does not match the supplied data root")
    report_files = {record.file_id: record for record in report.report.files}
    manifest_files = {record.file_id: record for record in manifest.manifest.files}
    if set(report_files) != set(manifest_files):
        raise ValueError("intake report file set does not match the supplied manifest")
    for file_id, file_record in manifest_files.items():
        inspection = report_files[file_id]
        if inspection.role is not file_record.role:
            raise ValueError(f"intake report role does not match for file {file_id}")
        if inspection.expected_sha256 != file_record.sha256:
            raise ValueError(f"intake report hash identity does not match for file {file_id}")


def _blocked(
    measurement: MeasurementRecord,
    reason_code: ObservationBlockReason,
    message: str,
) -> ExperimentalObservationRecord:
    return ExperimentalObservationRecord(
        measurement_id=measurement.measurement_id,
        condition_id=measurement.condition_id,
        replicate_id=measurement.replicate_id,
        status="blocked",
        reason_code=reason_code,
        error_message=message,
        observation=None,
    )


def _load_measurement(
    *,
    manifest: LoadedExperimentIntakeManifest,
    report: LoadedExperimentIntakeReport,
    data_root: Path,
    measurement: MeasurementRecord,
) -> ExperimentalObservation:
    files = {record.file_id: record for record in manifest.manifest.files}
    bundles = {
        record.calibration_id: record for record in manifest.manifest.calibration_bundles
    }
    calibration = bundles[measurement.calibration_id]
    if calibration.wavelength_medium is None:
        raise _ObservationAdapterError(
            "missing_wavelength_medium",
            f"calibration {calibration.calibration_id} has no wavelength_medium",
        )
    if measurement.detector_mask_file_id is None:
        raise _ObservationAdapterError(
            "missing_detector_mask",
            f"measurement {measurement.measurement_id} has no detector mask",
        )

    role_files = {
        ExperimentFileRole.SAMPLE_SPECTRUM: files[measurement.spectrum_file_id],
        ExperimentFileRole.DARK_SPECTRUM: files[measurement.dark_file_id],
        ExperimentFileRole.DETECTOR_MASK: files[measurement.detector_mask_file_id],
        ExperimentFileRole.WAVELENGTH_CALIBRATION: files[calibration.wavelength_file_id],
        ExperimentFileRole.ILSF_CALIBRATION: files[calibration.ilsf_file_id],
        ExperimentFileRole.RELATIVE_RESPONSE_CALIBRATION: files[
            calibration.relative_response_file_id
        ],
    }
    tables = {
        role: _read_numeric_csv(data_root, file_record)
        for role, file_record in role_files.items()
    }
    sample_pixels = _pixel_index(
        tables[ExperimentFileRole.SAMPLE_SPECTRUM],
        file_id=measurement.spectrum_file_id,
    )
    for role in (
        ExperimentFileRole.DARK_SPECTRUM,
        ExperimentFileRole.DETECTOR_MASK,
        ExperimentFileRole.WAVELENGTH_CALIBRATION,
    ):
        _assert_same_pixels(
            sample_pixels,
            _pixel_index(tables[role], file_id=role_files[role].file_id),
            label=role.value,
        )

    wavelength = tables[ExperimentFileRole.WAVELENGTH_CALIBRATION]["wavelength_m"]
    ilsf = tables[ExperimentFileRole.ILSF_CALIBRATION]
    response = tables[ExperimentFileRole.RELATIVE_RESPONSE_CALIBRATION]
    for grid, label in (
        (ilsf["wavelength_m"], "ILSF"),
        (response["wavelength_m"], "relative-response"),
    ):
        if grid[0] > wavelength[0] or grid[-1] < wavelength[-1]:
            raise _ObservationAdapterError(
                "calibration_coverage_error",
                f"{label} wavelength grid does not cover the measured spectrum",
            )

    mask = tables[ExperimentFileRole.DETECTOR_MASK]
    saturated = np.asarray(mask["saturated"], dtype=np.bool_)
    bad_pixel = np.asarray(mask["bad_pixel"], dtype=np.bool_)
    cosmic_ray = np.asarray(mask["cosmic_ray"], dtype=np.bool_)
    usable = ~(saturated | bad_pixel | cosmic_ray)
    if not np.any(usable):
        raise _ObservationAdapterError(
            "no_usable_pixels",
            f"measurement {measurement.measurement_id} has no usable detector pixels",
        )

    return ExperimentalObservation(
        intake_id=manifest.manifest.intake_id,
        instrument_id=manifest.manifest.instrument_id,
        measurement_id=measurement.measurement_id,
        condition_id=measurement.condition_id,
        replicate_id=measurement.replicate_id,
        calibration_id=measurement.calibration_id,
        wavelength_medium=calibration.wavelength_medium,
        exposure_s=measurement.exposure_s,
        manifest_file_sha256=manifest.file_hash,
        intake_report_file_sha256=report.file_hash,
        intake_report_content_sha256=f"sha256:{report.content_sha256}",
        file_sha256_by_role=MappingProxyType(
            {role.value: record.sha256 for role, record in role_files.items()}
        ),
        source_files=tuple(role_files.values()),
        approved_for_scientific_use=report.report.status == "approved",
        pixel_index=np.asarray(_immutable_array(sample_pixels, np.dtype(np.int64)), dtype=np.int64),
        counts=np.asarray(
            _immutable_array(
                tables[ExperimentFileRole.SAMPLE_SPECTRUM]["counts"],
                np.dtype(np.float64),
            ),
            dtype=np.float64,
        ),
        dark_counts=np.asarray(
            _immutable_array(
                tables[ExperimentFileRole.DARK_SPECTRUM]["counts"],
                np.dtype(np.float64),
            ),
            dtype=np.float64,
        ),
        wavelength_m=np.asarray(
            _immutable_array(wavelength, np.dtype(np.float64)), dtype=np.float64
        ),
        wavelength_standard_uncertainty_m=np.asarray(
            _immutable_array(
                tables[ExperimentFileRole.WAVELENGTH_CALIBRATION][
                    "wavelength_standard_uncertainty_m"
                ],
                np.dtype(np.float64),
            ),
            dtype=np.float64,
        ),
        ilsf_wavelength_m=np.asarray(
            _immutable_array(ilsf["wavelength_m"], np.dtype(np.float64)), dtype=np.float64
        ),
        ilsf_fwhm_m=np.asarray(
            _immutable_array(ilsf["ilsf_fwhm_m"], np.dtype(np.float64)), dtype=np.float64
        ),
        ilsf_lorentz_fraction=np.asarray(
            _immutable_array(ilsf["ilsf_lorentz_fraction"], np.dtype(np.float64)),
            dtype=np.float64,
        ),
        response_wavelength_m=np.asarray(
            _immutable_array(response["wavelength_m"], np.dtype(np.float64)),
            dtype=np.float64,
        ),
        relative_response=np.asarray(
            _immutable_array(response["relative_response"], np.dtype(np.float64)),
            dtype=np.float64,
        ),
        relative_response_standard_uncertainty=np.asarray(
            _immutable_array(
                response["relative_standard_uncertainty"], np.dtype(np.float64)
            ),
            dtype=np.float64,
        ),
        saturated_mask=np.asarray(
            _immutable_array(saturated, np.dtype(np.bool_)), dtype=np.bool_
        ),
        bad_pixel_mask=np.asarray(
            _immutable_array(bad_pixel, np.dtype(np.bool_)), dtype=np.bool_
        ),
        cosmic_ray_mask=np.asarray(
            _immutable_array(cosmic_ray, np.dtype(np.bool_)), dtype=np.bool_
        ),
        usable_mask=np.asarray(_immutable_array(usable, np.dtype(np.bool_)), dtype=np.bool_),
    )


def assemble_experimental_observations(
    manifest: LoadedExperimentIntakeManifest,
    report: LoadedExperimentIntakeReport,
    *,
    data_root: str | Path,
    review_policy: ObservationReviewPolicy | str = ObservationReviewPolicy.APPROVED_ONLY,
) -> ExperimentalObservationAssembly:
    """Load every measurement or retain an explicit blocked record for it."""

    policy = ObservationReviewPolicy(review_policy)
    resolved_root = Path(data_root).resolve()
    _validate_report_binding(manifest, report, resolved_root)
    report_measurements = {
        record.measurement_id: record for record in report.report.measurements
    }
    manifest_measurement_ids = {
        measurement.measurement_id for measurement in manifest.manifest.measurements
    }
    if set(report_measurements) != manifest_measurement_ids:
        raise ValueError("intake report measurement set does not match the supplied manifest")

    records: list[ExperimentalObservationRecord] = []
    for measurement in manifest.manifest.measurements:
        if report.report.human_review_status is HumanReviewStatus.REJECTED:
            records.append(
                _blocked(
                    measurement,
                    "human_review_rejected",
                    "the intake human review was rejected",
                )
            )
            continue
        if (
            policy is ObservationReviewPolicy.APPROVED_ONLY
            and report.report.status != "approved"
        ):
            records.append(
                _blocked(
                    measurement,
                    "human_review_not_approved",
                    "approved_only policy requires an approved intake report",
                )
            )
            continue
        inspection = report_measurements[measurement.measurement_id]
        if inspection.status != "machine_valid":
            records.append(
                _blocked(
                    measurement,
                    "intake_file_failure",
                    "intake report blocks files: " + ", ".join(inspection.blocking_file_ids),
                )
            )
            continue
        try:
            observation = _load_measurement(
                manifest=manifest,
                report=report,
                data_root=resolved_root,
                measurement=measurement,
            )
        except _ObservationAdapterError as error:
            records.append(_blocked(measurement, error.reason_code, str(error)))
            continue
        records.append(
            ExperimentalObservationRecord(
                measurement_id=measurement.measurement_id,
                condition_id=measurement.condition_id,
                replicate_id=measurement.replicate_id,
                status="loaded",
                reason_code=None,
                error_message=None,
                observation=observation,
            )
        )
    return ExperimentalObservationAssembly(
        intake_id=manifest.manifest.intake_id,
        manifest_file_sha256=manifest.file_hash,
        intake_report_file_sha256=report.file_hash,
        review_policy=policy,
        records=tuple(records),
    )
