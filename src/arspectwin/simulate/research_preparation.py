"""Read-only research-preparation adapter for normalized raw spectra and calibration files.

This module composes existing wavelength-calibration and detector-response primitives
without altering the frozen ``EXP-AR-v1.0.0`` interface or introducing a parallel
experimental data system. Original raw files are hash-bound and never modified.
Missing calibration or authorization returns explicit blocked reasons and never
fabricates aligned data or scientific validation.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from math import isfinite
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import Field, field_validator, model_validator

from arspectwin.atomic.io import normalize_sha256, read_verified_bytes
from arspectwin.experiment.intake import HumanReviewStatus
from arspectwin.infer.validation_gate import (
    ExperimentalValidationGateError,
    load_experimental_approval_record,
)
from arspectwin.instrument.calibration import (
    PolynomialWavelengthCalibration,
    map_wavelength,
    wavelength_standard_uncertainty,
)
from arspectwin.instrument.detector import apply_response
from arspectwin.schemas import LicenseStatus, StrictModel, WavelengthMedium

FloatArray = NDArray[np.float64]
_DIGEST = r"^sha256:[0-9a-f]{64}$"
_REQUIRED_UNITS = {
    "pixel_index": "dimensionless",
    "raw_counts": "count",
    "wavelength_m": "m",
    "wavelength_standard_uncertainty_m": "m",
    "relative_response": "dimensionless",
    "relative_response_standard_uncertainty": "dimensionless",
    "ilsf_fwhm_m": "m",
    "ilsf_lorentz_fraction": "dimensionless",
    "exposure_s": "s",
    "time_s": "s",
}


class PreparationBasis(StrEnum):
    SYNTHETIC_INTERFACE_FIXTURE = "synthetic_interface_fixture"
    APPROVED_EXPERIMENTAL = "approved_experimental"


class PreparationFileRef(StrictModel):
    relative_path: str = Field(min_length=1)
    sha256: str = Field(pattern=_DIGEST)

    @field_validator("relative_path")
    @classmethod
    def _portable_relative(cls, value: str) -> str:
        if "\\" in value or "\x00" in value:
            raise ValueError("relative_path must be a clean POSIX path")
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or "." in path.parts:
            raise ValueError("relative_path must stay below the data root")
        return value


class ResearchPreparationManifest(StrictModel):
    schema_version: Literal["arspectwin-research-preparation/1"]
    preparation_id: str = Field(min_length=1)
    basis: PreparationBasis
    source_name: str = Field(min_length=1)
    source_version: str = Field(min_length=1)
    access_date: date
    license_status: LicenseStatus
    source_sha256: str = Field(pattern=_DIGEST)
    approval_record_id: str | None = None
    approval_record_relative_path: str | None = None
    approval_record_file_sha256: str | None = Field(default=None, pattern=_DIGEST)
    raw_spectrum: PreparationFileRef
    wavelength_calibration: PreparationFileRef | None = None
    wavelength_calibration_wavelength_medium: WavelengthMedium
    relative_response: PreparationFileRef | None = None
    relative_response_wavelength_medium: WavelengthMedium
    ilsf_calibration: PreparationFileRef | None = None
    ilsf_wavelength_medium: WavelengthMedium | None = None
    exposure_s: float = Field(gt=0.0, allow_inf_nan=False)
    integration_window_s: tuple[float, float]
    time_bin_edges_s: tuple[float, ...] | None = None
    wavelength_medium: WavelengthMedium
    units: dict[str, str]
    integration_window_definition: str = "exposure-window for one measured spectrum"

    @field_validator("approval_record_relative_path")
    @classmethod
    def _approval_relative_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if "\\" in value or "\x00" in value:
            raise ValueError("approval_record_relative_path must be a clean POSIX path")
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or "." in path.parts:
            raise ValueError("approval_record_relative_path must stay below the data root")
        return value

    @field_validator("approval_record_id")
    @classmethod
    def _approval_text(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("approval_record_id cannot be blank")
        return value

    @model_validator(mode="after")
    def _validate_manifest(self) -> ResearchPreparationManifest:
        start, end = self.integration_window_s
        if (
            isinstance(start, bool) or isinstance(end, bool)
            or not isfinite(start) or not isfinite(end)
            or start < 0.0 or end <= start
        ):
            raise ValueError("integration_window_s must satisfy 0 <= start < end")
        if self.time_bin_edges_s is not None:
            edges = np.asarray(self.time_bin_edges_s, dtype=np.float64)
            if (
                edges.ndim != 1 or edges.size < 2
                or not np.all(np.isfinite(edges))
                or np.any(edges < 0.0)
                or np.any(np.diff(edges) <= 0.0)
            ):
                raise ValueError("time_bin_edges_s must be finite, nonnegative and increasing")
        if self.units != _REQUIRED_UNITS:
            raise ValueError(
                f"units must declare canonical research-preparation units: {_REQUIRED_UNITS}"
            )
        if (
            self.wavelength_calibration_wavelength_medium is not self.wavelength_medium
            or self.relative_response_wavelength_medium is not self.wavelength_medium
        ):
            raise ValueError(
                "calibration wavelength media must match the observation wavelength medium; "
                "implicit medium conversion is not performed"
            )
        if self.ilsf_calibration is not None and self.ilsf_wavelength_medium is None:
            raise ValueError("ILSF calibration requires an explicit ilsf_wavelength_medium")
        if self.ilsf_calibration is None and self.ilsf_wavelength_medium is not None:
            raise ValueError("ilsf_wavelength_medium requires an ILSF calibration file")
        if (
            self.ilsf_wavelength_medium is not None
            and self.ilsf_wavelength_medium is not self.wavelength_medium
        ):
            raise ValueError(
                "ILSF calibration wavelength medium must match the observation wavelength medium"
            )
        if (self.approval_record_relative_path is None) != (
            self.approval_record_file_sha256 is None
        ):
            raise ValueError(
                "approval_record_relative_path and approval_record_file_sha256 must be paired"
            )
        return self


class PreparedResearchSpectrum(StrictModel):
    """Validated, immutable prepared spectrum retaining raw/processed separation."""

    preparation_id: str
    basis: PreparationBasis
    manifest_sha256: str
    source_name: str
    source_version: str
    access_date: date
    license_status: LicenseStatus
    source_sha256: str
    approval_record_id: str | None
    synthetic_test_only: bool
    wavelength_medium: WavelengthMedium
    observation_wavelength_range_m: tuple[float, float]
    wavelength_calibration_wavelength_medium: WavelengthMedium
    wavelength_calibration_pixel_range: tuple[int, int]
    pixel_index: tuple[int, ...]
    raw_counts: tuple[float, ...]
    corrected_counts: tuple[float, ...]
    wavelength_m: tuple[float, ...]
    wavelength_standard_uncertainty_m: tuple[float, ...] | None
    relative_response_wavelength_m: tuple[float, ...]
    relative_response_wavelength_medium: WavelengthMedium
    relative_response_applicability_m: tuple[float, float]
    relative_response: tuple[float, ...]
    relative_standard_uncertainty: tuple[float, ...]
    ilsf_wavelength_m: tuple[float, ...] | None
    ilsf_wavelength_medium: WavelengthMedium | None
    ilsf_applicability_m: tuple[float, float] | None
    ilsf_fwhm_m: tuple[float, ...] | None
    ilsf_lorentz_fraction: tuple[float, ...] | None
    exposure_s: float
    integration_window_s: tuple[float, float]
    time_bin_edges_s: tuple[float, ...] | None
    units: dict[str, str]
    source_file_sha256: dict[str, str]
    processing_history: tuple[dict[str, Any], ...]
    raw_read_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    scientific_validation: Literal["not_validated"] = "not_validated"

    @field_validator("pixel_index", mode="before")
    @classmethod
    def _tuple_pixels(cls, value: Any) -> tuple[int, ...]:
        return tuple(int(item) for item in value)


@dataclass(frozen=True)
class ResearchPreparationResult:
    report: ResearchPreparationReport
    spectrum: PreparedResearchSpectrum | None


class ResearchPreparationReport(StrictModel):
    preparation_id: str
    basis: PreparationBasis
    manifest_sha256: str
    status: Literal[
        "ready_synthetic_interface_only",
        "ready_experimental_interface_only",
        "blocked_missing_calibration",
        "blocked_missing_authorization",
    ]
    evidence_level: Literal["E0", "E3"]
    synthetic_test_only: bool
    experimental_validation: Literal[False] = False
    scientific_validation: Literal["not_validated"] = "not_validated"
    missing_reasons: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    source_name: str
    source_version: str
    access_date: date
    license_status: LicenseStatus
    approval_record_id: str | None
    source_file_sha256: dict[str, str]
    integration_window_s: tuple[float, float]
    time_bin_edges_s: tuple[float, ...] | None
    preparation_boundary_note: str = (
        "Interface preparation only; EXP-AR-v1.0.0 remains PAUSED/BLOCKED and no real "
        "kinetics data or scientific validation claim is granted."
    )


class ResearchComparisonReport(StrictModel):
    preparation_id: str
    status: Literal["compared", "blocked"]
    reason_code: str | None
    error_message: str | None
    pixel_count: int
    wavelength_medium: WavelengthMedium
    residual_definition: str
    max_abs_residual: float | None
    rms_residual: float | None
    mean_residual: float | None
    experimental_validation: Literal[False] = False
    scientific_validation: Literal["not_validated"] = "not_validated"


def _resolve_file(data_root: Path, ref: PreparationFileRef) -> Path:
    candidate = data_root.joinpath(*PurePosixPath(ref.relative_path).parts).resolve()
    if not candidate.is_relative_to(data_root.resolve()):
        raise ValueError("preparation file escapes the supplied data root")
    return candidate


def _read_csv_rows(
    data_root: Path, ref: PreparationFileRef, columns: tuple[str, ...],
) -> tuple[dict[str, FloatArray], str]:
    path = _resolve_file(data_root, ref)
    content, digest = read_verified_bytes(path, normalize_sha256(ref.sha256))
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""))
    if tuple(reader.fieldnames or ()) != columns:
        raise ValueError(f"CSV columns must be exactly {list(columns)}: {ref.relative_path}")
    values: dict[str, list[float]] = {name: [] for name in columns}
    rows = 0
    for row in reader:
        rows += 1
        try:
            for name in columns:
                values[name].append(float(row[name]))
        except (TypeError, ValueError) as error:
            raise ValueError(f"CSV contains non-numeric values: {ref.relative_path}") from error
    if rows == 0:
        raise ValueError(f"CSV contains no data rows: {ref.relative_path}")
    return {
        name: np.asarray(items, dtype=np.float64) for name, items in values.items()
    }, digest


def _read_optional_csv(
    data_root: Path, ref: PreparationFileRef | None,
    columns: tuple[str, ...],
) -> tuple[dict[str, FloatArray] | None, str | None]:
    if ref is None:
        return None, None
    values, digest = _read_csv_rows(data_root, ref, columns)
    return values, digest


def _read_wavelength_calibration(
    data_root: Path, ref: PreparationFileRef,
) -> tuple[PolynomialWavelengthCalibration, str]:
    path = _resolve_file(data_root, ref)
    content, digest = read_verified_bytes(path, normalize_sha256(ref.sha256))
    try:
        payload = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("wavelength calibration JSON is invalid") from error
    if not isinstance(payload, dict):
        raise ValueError("wavelength calibration must be a JSON object")
    coefficients = np.asarray(payload.get("coefficients_m"), dtype=np.float64)
    covariance = payload.get("covariance_m2")
    calibration = PolynomialWavelengthCalibration(
        coefficients_m=coefficients,
        pixel_origin=float(payload.get("pixel_origin", 0.0)),
        covariance_m2=None if covariance is None else np.asarray(covariance, dtype=np.float64),
    )
    return calibration, digest


def _preparation_report(
    manifest: ResearchPreparationManifest,
    manifest_sha: str,
    source_hashes: dict[str, str],
    *,
    status: Literal[
        "ready_synthetic_interface_only",
        "ready_experimental_interface_only",
        "blocked_missing_calibration",
        "blocked_missing_authorization",
    ],
    missing: list[str] | None = None,
    warnings: list[str] | None = None,
) -> ResearchPreparationReport:
    synthetic = manifest.basis is PreparationBasis.SYNTHETIC_INTERFACE_FIXTURE
    return ResearchPreparationReport(
        preparation_id=manifest.preparation_id,
        basis=manifest.basis,
        manifest_sha256=manifest_sha,
        status=status,
        evidence_level="E3" if synthetic else "E0",
        synthetic_test_only=synthetic,
        missing_reasons=tuple(missing or ()),
        warnings=tuple(warnings or ()),
        source_name=manifest.source_name,
        source_version=manifest.source_version,
        access_date=manifest.access_date,
        license_status=manifest.license_status,
        approval_record_id=manifest.approval_record_id,
        source_file_sha256=source_hashes,
        integration_window_s=manifest.integration_window_s,
        time_bin_edges_s=manifest.time_bin_edges_s,
    )


def load_research_preparation_package(
    manifest_path: str | Path,
    *,
    data_root: str | Path,
    expected_manifest_sha256: str | None = None,
) -> ResearchPreparationResult:
    """Load one normalized preparation package without mutating any raw file."""

    root = Path(data_root).resolve()
    manifest_file = Path(manifest_path).resolve()
    if not manifest_file.is_relative_to(root):
        raise ValueError("preparation manifest must live below the supplied data root")
    expected = (
        normalize_sha256(expected_manifest_sha256)
        if expected_manifest_sha256 is not None else None
    )
    manifest_bytes, manifest_sha = read_verified_bytes(manifest_file, expected)
    try:
        manifest = ResearchPreparationManifest.model_validate_json(manifest_bytes)
    except Exception as error:
        raise ValueError(f"invalid research-preparation manifest: {error}") from error

    raw_values, raw_sha = _read_csv_rows(
        root, manifest.raw_spectrum, ("pixel_index", "counts"),
    )
    pixel_index = raw_values["pixel_index"]
    raw_counts = raw_values["counts"]
    if (
        not np.all(np.isfinite(pixel_index))
        or np.any(pixel_index < 0.0)
        or np.any(pixel_index != np.floor(pixel_index))
        or (pixel_index.size > 1 and np.any(np.diff(pixel_index) <= 0.0))
    ):
        raise ValueError(
            "raw spectrum pixel_index must be strictly increasing nonnegative integers"
        )
    if not np.all(np.isfinite(raw_counts)) or np.any(raw_counts < 0.0):
        raise ValueError("raw spectrum counts must be finite and nonnegative")

    source_hashes = {"raw_spectrum": raw_sha}
    missing: list[str] = []
    warnings: list[str] = []
    if manifest.wavelength_calibration is None:
        missing.append("wavelength_calibration_missing")
    if manifest.relative_response is None:
        missing.append("relative_response_calibration_missing")
    if manifest.basis is PreparationBasis.APPROVED_EXPERIMENTAL:
        if not manifest.approval_record_id:
            missing.append("experimental_approval_record_missing")
        elif (
            manifest.approval_record_relative_path is None
            or manifest.approval_record_file_sha256 is None
        ):
            missing.append("experimental_approval_record_binding_missing")
        else:
            try:
                approval_path = _resolve_file(
                    root,
                    PreparationFileRef(
                        relative_path=manifest.approval_record_relative_path,
                        sha256=manifest.approval_record_file_sha256,
                    ),
                )
                record, approval_file_sha = load_experimental_approval_record(
                    approval_path, allowed_root=root,
                )
                if approval_file_sha != manifest.approval_record_file_sha256:
                    raise ExperimentalValidationGateError(
                        "approval_record_file_hash_mismatch",
                        "approval record file SHA-256 does not match manifest",
                    )
                if record.approval_record_id != manifest.approval_record_id:
                    raise ExperimentalValidationGateError(
                        "approval_record_id_mismatch",
                        "approval record ID does not match manifest",
                    )
                if record.human_review.status is not HumanReviewStatus.APPROVED:
                    raise ExperimentalValidationGateError(
                        "human_review_not_approved",
                        "approval record human review is not approved",
                    )
                if not record.evaluation_protocol_frozen_before_eval:
                    raise ExperimentalValidationGateError(
                        "evaluation_protocol_not_frozen",
                        "approval record evaluation protocol was not frozen before evaluation",
                    )
            except (ExperimentalValidationGateError, ValueError):
                missing.append("experimental_approval_record_invalid")
            else:
                source_hashes["approval_record"] = approval_file_sha
                warnings.append(
                    "approval_record_integrity_verified_interface_only_not_observation_binding"
                )
    if missing:
        report = _preparation_report(
            manifest,
            manifest_sha,
            source_hashes,
            status=(
                "blocked_missing_authorization"
                if any(
                    reason.startswith("experimental_approval_record")
                    for reason in missing
                )
                else "blocked_missing_calibration"
            ),
            missing=missing,
            warnings=warnings,
        )
        return ResearchPreparationResult(report=report, spectrum=None)

    assert manifest.wavelength_calibration is not None
    assert manifest.relative_response is not None
    calibration, calibration_sha = _read_wavelength_calibration(
        root, manifest.wavelength_calibration,
    )
    source_hashes["wavelength_calibration"] = calibration_sha
    wavelength = map_wavelength(pixel_index, calibration)
    if (
        wavelength.ndim != 1 or wavelength.size != pixel_index.size
        or not np.all(np.isfinite(wavelength)) or np.any(wavelength <= 0.0)
    ):
        raise ValueError("wavelength calibration produced invalid wavelengths")
    wavelength_std: FloatArray | None = None
    if calibration.covariance_m2 is not None:
        wavelength_std = wavelength_standard_uncertainty(pixel_index, calibration)
    else:
        warnings.append("wavelength_standard_uncertainty_missing")

    response_values, response_sha = _read_csv_rows(
        root, manifest.relative_response,
        ("wavelength_m", "relative_response", "relative_standard_uncertainty"),
    )
    source_hashes["relative_response"] = response_sha
    response_wavelength = response_values["wavelength_m"]
    response = response_values["relative_response"]
    response_std = response_values["relative_standard_uncertainty"]
    if (
        response_wavelength.size < 2
        or not np.all(np.isfinite(response_wavelength))
        or np.any(response_wavelength <= 0.0)
        or np.any(np.diff(response_wavelength) <= 0.0)
        or not np.all(np.isfinite(response))
        or np.any(response < 0.0)
        or not np.all(np.isfinite(response_std))
        or np.any(response_std < 0.0)
    ):
        raise ValueError("relative response calibration values are invalid")
    if wavelength[0] < response_wavelength[0] or wavelength[-1] > response_wavelength[-1]:
        report = _preparation_report(
            manifest,
            manifest_sha,
            source_hashes,
            status="blocked_missing_calibration",
            missing=["relative_response_wavelength_coverage_insufficient"],
            warnings=warnings,
        )
        return ResearchPreparationResult(report=report, spectrum=None)
    corrected = apply_response(wavelength, raw_counts, response_wavelength, response)

    ilsf_wavelength: FloatArray | None = None
    ilsf_fwhm: FloatArray | None = None
    ilsf_fraction: FloatArray | None = None
    if manifest.ilsf_calibration is not None:
        ilsf_values, ilsf_sha = _read_csv_rows(
            root, manifest.ilsf_calibration,
            ("wavelength_m", "ilsf_fwhm_m", "ilsf_lorentz_fraction"),
        )
        source_hashes["ilsf_calibration"] = ilsf_sha
        ilsf_wavelength = ilsf_values["wavelength_m"]
        ilsf_fwhm = ilsf_values["ilsf_fwhm_m"]
        ilsf_fraction = ilsf_values["ilsf_lorentz_fraction"]
        if (
            ilsf_wavelength.size < 2
            or not np.all(np.isfinite(ilsf_wavelength))
            or np.any(ilsf_wavelength <= 0.0)
            or np.any(np.diff(ilsf_wavelength) <= 0.0)
            or not np.all(np.isfinite(ilsf_fwhm)) or np.any(ilsf_fwhm <= 0.0)
            or not np.all(np.isfinite(ilsf_fraction))
            or np.any((ilsf_fraction < 0.0) | (ilsf_fraction > 1.0))
        ):
            raise ValueError("ILSF calibration values are invalid")
        if wavelength[0] < ilsf_wavelength[0] or wavelength[-1] > ilsf_wavelength[-1]:
            report = _preparation_report(
                manifest,
                manifest_sha,
                source_hashes,
                status="blocked_missing_calibration",
                missing=["ilsf_wavelength_coverage_insufficient"],
                warnings=warnings,
            )
            return ResearchPreparationResult(report=report, spectrum=None)
    else:
        warnings.append("ilsf_calibration_missing")

    synthetic = manifest.basis is PreparationBasis.SYNTHETIC_INTERFACE_FIXTURE
    processing_history = (
        {
            "step": "verify_manifest_and_hash_bound_sources",
            "manifest_sha256": manifest_sha,
            "source_hashes": dict(sorted(source_hashes.items())),
        },
        {
            "step": "map_pixel_to_wavelength_polynomial",
            "calibration_sha256": calibration_sha,
            "calibration_wavelength_medium": (
                manifest.wavelength_calibration_wavelength_medium.value
            ),
            "pixel_origin": calibration.pixel_origin,
            "coefficient_order": int(calibration.coefficients_m.size - 1),
            "pixel_range": [int(pixel_index[0]), int(pixel_index[-1])],
            "observation_wavelength_range_m": [
                float(wavelength[0]), float(wavelength[-1]),
            ],
        },
        {
            "step": "apply_relative_response_no_extrapolation",
            "response_sha256": response_sha,
            "response_wavelength_medium": manifest.relative_response_wavelength_medium.value,
            "response_wavelength_range_m": [
                float(response_wavelength[0]), float(response_wavelength[-1]),
            ],
            "interpolation": "linear_inside_declared_curve_only",
        },
    )
    spectrum = PreparedResearchSpectrum(
        preparation_id=manifest.preparation_id,
        basis=manifest.basis,
        manifest_sha256=manifest_sha,
        source_name=manifest.source_name,
        source_version=manifest.source_version,
        access_date=manifest.access_date,
        license_status=manifest.license_status,
        source_sha256=manifest.source_sha256,
        approval_record_id=manifest.approval_record_id,
        synthetic_test_only=synthetic,
        wavelength_medium=manifest.wavelength_medium,
        observation_wavelength_range_m=(float(wavelength[0]), float(wavelength[-1])),
        wavelength_calibration_wavelength_medium=(
            manifest.wavelength_calibration_wavelength_medium
        ),
        wavelength_calibration_pixel_range=(
            int(pixel_index[0]), int(pixel_index[-1]),
        ),
        pixel_index=tuple(int(item) for item in pixel_index),
        raw_counts=tuple(float(item) for item in raw_counts),
        corrected_counts=tuple(float(item) for item in corrected),
        wavelength_m=tuple(float(item) for item in wavelength),
        wavelength_standard_uncertainty_m=(
            None if wavelength_std is None
            else tuple(float(item) for item in wavelength_std)
        ),
        relative_response_wavelength_m=tuple(
            float(item) for item in response_wavelength
        ),
        relative_response_wavelength_medium=(
            manifest.relative_response_wavelength_medium
        ),
        relative_response_applicability_m=(
            float(response_wavelength[0]), float(response_wavelength[-1]),
        ),
        relative_response=tuple(float(item) for item in response),
        relative_standard_uncertainty=tuple(float(item) for item in response_std),
        ilsf_wavelength_m=(
            None if ilsf_wavelength is None
            else tuple(float(item) for item in ilsf_wavelength)
        ),
        ilsf_wavelength_medium=manifest.ilsf_wavelength_medium,
        ilsf_applicability_m=(
            None if ilsf_wavelength is None
            else (float(ilsf_wavelength[0]), float(ilsf_wavelength[-1]))
        ),
        ilsf_fwhm_m=None if ilsf_fwhm is None else tuple(float(item) for item in ilsf_fwhm),
        ilsf_lorentz_fraction=(
            None if ilsf_fraction is None else tuple(float(item) for item in ilsf_fraction)
        ),
        exposure_s=manifest.exposure_s,
        integration_window_s=manifest.integration_window_s,
        time_bin_edges_s=manifest.time_bin_edges_s,
        units=dict(manifest.units),
        source_file_sha256=source_hashes,
        processing_history=processing_history,
    )
    report = _preparation_report(
        manifest,
        manifest_sha,
        source_hashes,
        status=(
            "ready_synthetic_interface_only" if synthetic
            else "ready_experimental_interface_only"
        ),
        warnings=warnings,
    )
    return ResearchPreparationResult(report=report, spectrum=spectrum)


def compare_theory_with_prepared_spectrum(
    spectrum: PreparedResearchSpectrum,
    *,
    theoretical_wavelength_m: Any,
    theoretical_values: Any,
    wavelength_medium: WavelengthMedium | str,
) -> ResearchComparisonReport:
    """Compare a theoretical spectrum on the exact prepared grid without resampling."""

    theory_wavelength = np.asarray(theoretical_wavelength_m, dtype=np.float64)
    theory_values = np.asarray(theoretical_values, dtype=np.float64)
    observed_wavelength = np.asarray(spectrum.wavelength_m, dtype=np.float64)
    observed_values = np.asarray(spectrum.corrected_counts, dtype=np.float64)
    target_medium = WavelengthMedium(wavelength_medium)

    def blocked(reason: str, message: str) -> ResearchComparisonReport:
        return ResearchComparisonReport(
            preparation_id=spectrum.preparation_id,
            status="blocked",
            reason_code=reason,
            error_message=message,
            pixel_count=int(observed_values.size),
            wavelength_medium=target_medium,
            residual_definition="theoretical_corrected_counts_minus_observed_corrected_counts",
            max_abs_residual=None,
            rms_residual=None,
            mean_residual=None,
        )

    if target_medium is not spectrum.wavelength_medium:
        return blocked(
            "wavelength_medium_mismatch",
            "theoretical and prepared observation wavelength media differ",
        )
    if (
        theory_wavelength.ndim != 1 or theory_values.ndim != 1
        or theory_wavelength.size != theory_values.size
        or theory_values.size != observed_values.size
    ):
        return blocked(
            "array_shape_mismatch",
            "theoretical spectrum shape does not match the prepared observation",
        )
    if not np.all(np.isfinite(theory_values)) or not np.all(np.isfinite(theory_wavelength)):
        return blocked("nonfinite_theoretical_spectrum", "theoretical spectrum is non-finite")
    if not np.allclose(
        theory_wavelength, observed_wavelength, rtol=1e-12, atol=0.0,
    ):
        return blocked(
            "wavelength_grid_mismatch_no_resampling",
            "theoretical and observation grids differ; no implicit resampling is performed",
        )
    residual = theory_values - observed_values
    return ResearchComparisonReport(
        preparation_id=spectrum.preparation_id,
        status="compared",
        reason_code=None,
        error_message=None,
        pixel_count=int(observed_values.size),
        wavelength_medium=target_medium,
        residual_definition="theoretical_corrected_counts_minus_observed_corrected_counts",
        max_abs_residual=float(np.max(np.abs(residual))),
        rms_residual=float(np.sqrt(np.mean(residual * residual))),
        mean_residual=float(np.mean(residual)),
    )


__all__ = [
    "PreparationBasis",
    "PreparationFileRef",
    "PreparedResearchSpectrum",
    "ResearchComparisonReport",
    "ResearchPreparationManifest",
    "ResearchPreparationReport",
    "ResearchPreparationResult",
    "compare_theory_with_prepared_spectrum",
    "load_research_preparation_package",
]
