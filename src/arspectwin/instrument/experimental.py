"""Compile approved experimental calibration arrays into an instrument forward context."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, Protocol

import numpy as np
import yaml
from numpy.typing import ArrayLike, NDArray
from pydantic import Field, model_validator

from arspectwin.atomic.io import file_sha256
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.schemas import LicenseStatus, StrictModel, WavelengthMedium

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
BoolArray = NDArray[np.bool_]


class _ObservationCalibration(Protocol):
    """Aligned measured calibration, detector mask, and observation provenance."""

    @property
    def intake_id(self) -> str: ...

    @property
    def instrument_id(self) -> str: ...

    @property
    def measurement_id(self) -> str: ...

    @property
    def condition_id(self) -> str: ...

    @property
    def replicate_id(self) -> str: ...

    @property
    def calibration_id(self) -> str: ...

    @property
    def manifest_file_sha256(self) -> str: ...

    @property
    def intake_report_file_sha256(self) -> str: ...

    @property
    def intake_report_content_sha256(self) -> str: ...

    @property
    def file_sha256_by_role(self) -> Mapping[str, str]: ...

    @property
    def approved_for_scientific_use(self) -> bool: ...

    @property
    def wavelength_medium(self) -> WavelengthMedium: ...

    @property
    def exposure_s(self) -> float: ...

    @property
    def pixel_index(self) -> IntArray: ...

    @property
    def wavelength_m(self) -> FloatArray: ...

    @property
    def wavelength_standard_uncertainty_m(self) -> FloatArray: ...

    @property
    def ilsf_wavelength_m(self) -> FloatArray: ...

    @property
    def ilsf_fwhm_m(self) -> FloatArray: ...

    @property
    def ilsf_lorentz_fraction(self) -> FloatArray: ...

    @property
    def response_wavelength_m(self) -> FloatArray: ...

    @property
    def relative_response(self) -> FloatArray: ...

    @property
    def relative_response_standard_uncertainty(self) -> FloatArray: ...

    @property
    def bad_pixel_mask(self) -> BoolArray: ...


class PreparedCalibrationInput(Protocol):
    """Calibration view of a prepared observation, including the matched-dark policy."""

    @property
    def input_observation(self) -> _ObservationCalibration: ...

    @property
    def preprocessing_id(self) -> str: ...

    @property
    def preprocessing_config_file_sha256(self) -> str: ...

    @property
    def dark_subtraction_applied(self) -> bool: ...


class DetectorElectronicsSnapshot(StrictModel):
    """Externally sourced detector and absolute-count calibration values."""

    schema_version: Literal["1.0.0"]
    snapshot_id: str = Field(min_length=1)
    review_status: Literal["pending", "approved", "rejected"]
    reviewer: str | None = None
    reviewed_at: datetime | None = None
    source_name: str = Field(min_length=1)
    source_version: str = Field(min_length=1)
    access_date: date
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    license_status: LicenseStatus
    applicability_statement: str = Field(min_length=1)
    conversion_counts_m2_sr_per_joule: float = Field(gt=0.0)
    conversion_relative_standard_uncertainty: float = Field(ge=0.0)
    dark_rate_counts_s: float = Field(ge=0.0)
    read_noise_std_counts: float = Field(ge=0.0)
    full_well_counts: float = Field(gt=0.0)
    adc_bits: int = Field(ge=1, le=32)
    nonlinearity_curvature: float = Field(gt=-1.0, lt=1.0)

    @model_validator(mode="after")
    def review_identity(self) -> DetectorElectronicsSnapshot:
        decided = self.review_status in {"approved", "rejected"}
        if decided and (not self.reviewer or self.reviewed_at is None):
            raise ValueError("decided electronics review requires reviewer and reviewed_at")
        if self.reviewed_at is not None and (
            self.reviewed_at.tzinfo is None or self.reviewed_at.utcoffset() is None
        ):
            raise ValueError("electronics reviewed_at must include a timezone offset")
        if self.review_status == "pending" and (
            self.reviewer is not None or self.reviewed_at is not None
        ):
            raise ValueError("pending electronics review cannot claim reviewer identity")
        if self.review_status == "approved" and self.license_status is not LicenseStatus.REVIEWED:
            raise ValueError("approved electronics snapshot requires reviewed source rights")
        return self


@dataclass(frozen=True)
class LoadedDetectorElectronicsSnapshot:
    snapshot: DetectorElectronicsSnapshot
    path: Path
    file_hash: str


class CalibratedInstrumentCompileConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    compilation_id: str = Field(min_length=1)
    review_status: str = Field(min_length=1)
    electronics_snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    pixel_edge_method: Literal["center_midpoint_linear_endpoint"]
    require_scientific_approval: bool = True


@dataclass(frozen=True)
class LoadedCalibratedInstrumentCompileConfig:
    config: CalibratedInstrumentCompileConfig
    path: Path
    file_hash: str


@dataclass(frozen=True)
class CalibratedInstrumentContext:
    context_id: str
    input_intake_id: str
    input_instrument_id: str
    input_measurement_id: str
    input_condition_id: str
    input_replicate_id: str
    input_calibration_id: str
    input_manifest_file_sha256: str
    input_intake_report_file_sha256: str
    input_intake_report_content_sha256: str
    preprocessing_id: str
    preprocessing_config_file_sha256: str
    input_pixel_index: IntArray
    compilation_id: str
    compilation_config_file_sha256: str
    detector_electronics_snapshot_id: str
    detector_electronics_snapshot_file_sha256: str
    detector_electronics_source_sha256: str
    calibration_file_sha256_by_role: Mapping[str, str]
    model: GeneralSpectrometerModel
    measured_pixel_center_wavelength_m: FloatArray
    wavelength_standard_uncertainty_m: FloatArray
    relative_response_standard_uncertainty: FloatArray
    conversion_relative_standard_uncertainty: float
    detector_dark_rate_counts_s: float
    dark_current_enabled: bool
    ablation_override: dict[Literal["dark_current_enabled"], Literal[False]]
    approved_for_scientific_use: bool
    uncertainty_propagation_status: Literal["not_implemented"] = "not_implemented"


def load_detector_electronics_snapshot(
    path: str | Path,
) -> LoadedDetectorElectronicsSnapshot:
    """Load externally authored electronics values and retain exact file identity."""

    snapshot_path = Path(path).resolve()
    payload: Any = yaml.safe_load(snapshot_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("detector electronics snapshot must be a YAML mapping")
    return LoadedDetectorElectronicsSnapshot(
        snapshot=DetectorElectronicsSnapshot.model_validate(payload),
        path=snapshot_path,
        file_hash=file_sha256(snapshot_path),
    )


def load_calibrated_instrument_compile_config(
    path: str | Path,
) -> LoadedCalibratedInstrumentCompileConfig:
    """Load and hash one calibration-to-model compilation policy."""

    config_path = Path(path).resolve()
    payload: Any = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("calibrated instrument compile config must be a YAML mapping")
    return LoadedCalibratedInstrumentCompileConfig(
        config=CalibratedInstrumentCompileConfig.model_validate(payload),
        path=config_path,
        file_hash=file_sha256(config_path),
    )


def _immutable_float(values: ArrayLike) -> FloatArray:
    result = np.asarray(values, dtype=np.float64).copy()
    result.flags.writeable = False
    return result


def _immutable_int(values: ArrayLike) -> IntArray:
    result = np.asarray(values, dtype=np.int64).copy()
    result.flags.writeable = False
    return result


def _pixel_edges_from_centers(center_wavelength_m: ArrayLike) -> FloatArray:
    centers = np.asarray(center_wavelength_m, dtype=np.float64)
    if centers.ndim != 1 or centers.size < 2 or not np.all(np.isfinite(centers)):
        raise ValueError("pixel-center wavelengths must be a finite one-dimensional array")
    spacing = np.diff(centers)
    if np.any(spacing <= 0.0):
        raise ValueError("pixel-center wavelengths must be strictly increasing")
    edges = np.empty(centers.size + 1, dtype=np.float64)
    edges[1:-1] = 0.5 * (centers[:-1] + centers[1:])
    edges[0] = centers[0] - 0.5 * spacing[0]
    edges[-1] = centers[-1] + 0.5 * spacing[-1]
    if edges[0] <= 0.0:
        raise ValueError("linear endpoint construction produced a non-positive wavelength edge")
    return _immutable_float(edges)


def _require_curve_coverage(
    curve_wavelength_m: FloatArray,
    pixel_edges_m: FloatArray,
    *,
    label: str,
) -> None:
    scale = max(
        abs(float(curve_wavelength_m[0])),
        abs(float(curve_wavelength_m[-1])),
        abs(float(pixel_edges_m[0])),
        abs(float(pixel_edges_m[-1])),
    )
    tolerance = 32.0 * np.finfo(np.float64).eps * scale
    lower_gap = float(curve_wavelength_m[0] - pixel_edges_m[0])
    upper_gap = float(pixel_edges_m[-1] - curve_wavelength_m[-1])
    if lower_gap > tolerance or upper_gap > tolerance:
        raise ValueError(f"{label} calibration does not cover all constructed pixel edges")


def _validate_hash(value: str, *, label: str) -> None:
    if not value.startswith("sha256:") or len(value) != 71:
        raise ValueError(f"{label} must use sha256:<64 lowercase hex>")


def compile_calibrated_instrument_context(
    prepared: PreparedCalibrationInput,
    *,
    config: CalibratedInstrumentCompileConfig,
    config_file_sha256: str,
    electronics: LoadedDetectorElectronicsSnapshot,
    electronics_source_path: str | Path,
) -> CalibratedInstrumentContext:
    """Build a forward model without fitting or inventing any calibration value."""

    _validate_hash(config_file_sha256, label="compile config hash")
    expected_electronics_hash = f"sha256:{config.electronics_snapshot_sha256}"
    if electronics.file_hash != expected_electronics_hash:
        raise ValueError("detector electronics snapshot hash does not match compile config")
    source_hash = file_sha256(electronics_source_path)
    if source_hash != f"sha256:{electronics.snapshot.source_sha256}":
        raise ValueError("detector electronics source hash does not match snapshot")
    if electronics.snapshot.review_status == "rejected":
        raise ValueError("rejected detector electronics snapshot cannot be compiled")

    observation = prepared.input_observation
    if config.require_scientific_approval:
        if not observation.approved_for_scientific_use:
            raise ValueError("experimental observation is not approved for scientific use")
        if electronics.snapshot.review_status != "approved":
            raise ValueError("detector electronics snapshot is not approved")

    pixel_edges = _pixel_edges_from_centers(observation.wavelength_m)
    _require_curve_coverage(
        observation.ilsf_wavelength_m,
        pixel_edges,
        label="ILSF",
    )
    _require_curve_coverage(
        observation.response_wavelength_m,
        pixel_edges,
        label="relative-response",
    )
    snapped_edges = pixel_edges.copy()
    snapped_edges[0] = max(
        pixel_edges[0],
        observation.ilsf_wavelength_m[0],
        observation.response_wavelength_m[0],
    )
    snapped_edges[-1] = min(
        pixel_edges[-1],
        observation.ilsf_wavelength_m[-1],
        observation.response_wavelength_m[-1],
    )
    pixel_edges = _immutable_float(snapped_edges)
    dark_current_enabled = not prepared.dark_subtraction_applied
    dark_rate = electronics.snapshot.dark_rate_counts_s if dark_current_enabled else 0.0
    bad_pixel_indices = tuple(
        int(index) for index in np.flatnonzero(observation.bad_pixel_mask)
    )
    model = GeneralSpectrometerModel(
        model_id=(
            f"{observation.instrument_id}:{observation.calibration_id}:"
            f"{observation.measurement_id}:{electronics.snapshot.snapshot_id}"
        ),
        wavelength_medium=observation.wavelength_medium,
        pixel_edges_m=pixel_edges,
        ilsf_wavelength_m=_immutable_float(observation.ilsf_wavelength_m),
        ilsf_fwhm_m=_immutable_float(observation.ilsf_fwhm_m),
        ilsf_lorentz_fraction=_immutable_float(observation.ilsf_lorentz_fraction),
        response_wavelength_m=_immutable_float(observation.response_wavelength_m),
        response=_immutable_float(observation.relative_response),
        exposure_s=observation.exposure_s,
        conversion_counts_m2_sr_per_joule=(
            electronics.snapshot.conversion_counts_m2_sr_per_joule
        ),
        dark_rate_counts_s=dark_rate,
        read_noise_std_counts=electronics.snapshot.read_noise_std_counts,
        full_well_counts=electronics.snapshot.full_well_counts,
        adc_bits=electronics.snapshot.adc_bits,
        nonlinearity_curvature=electronics.snapshot.nonlinearity_curvature,
        bad_pixel_indices=bad_pixel_indices,
    )
    approved = (
        observation.approved_for_scientific_use
        and electronics.snapshot.review_status == "approved"
        and electronics.snapshot.license_status is LicenseStatus.REVIEWED
    )
    return CalibratedInstrumentContext(
        context_id=f"{config.compilation_id}:{observation.measurement_id}",
        input_intake_id=observation.intake_id,
        input_instrument_id=observation.instrument_id,
        input_measurement_id=observation.measurement_id,
        input_condition_id=observation.condition_id,
        input_replicate_id=observation.replicate_id,
        input_calibration_id=observation.calibration_id,
        input_manifest_file_sha256=observation.manifest_file_sha256,
        input_intake_report_file_sha256=observation.intake_report_file_sha256,
        input_intake_report_content_sha256=observation.intake_report_content_sha256,
        preprocessing_id=prepared.preprocessing_id,
        preprocessing_config_file_sha256=(
            prepared.preprocessing_config_file_sha256
        ),
        input_pixel_index=_immutable_int(observation.pixel_index),
        compilation_id=config.compilation_id,
        compilation_config_file_sha256=config_file_sha256,
        detector_electronics_snapshot_id=electronics.snapshot.snapshot_id,
        detector_electronics_snapshot_file_sha256=electronics.file_hash,
        detector_electronics_source_sha256=source_hash,
        calibration_file_sha256_by_role=MappingProxyType(
            dict(observation.file_sha256_by_role)
        ),
        model=model,
        measured_pixel_center_wavelength_m=_immutable_float(observation.wavelength_m),
        wavelength_standard_uncertainty_m=_immutable_float(
            observation.wavelength_standard_uncertainty_m
        ),
        relative_response_standard_uncertainty=_immutable_float(
            observation.relative_response_standard_uncertainty
        ),
        conversion_relative_standard_uncertainty=(
            electronics.snapshot.conversion_relative_standard_uncertainty
        ),
        detector_dark_rate_counts_s=electronics.snapshot.dark_rate_counts_s,
        dark_current_enabled=dark_current_enabled,
        ablation_override={"dark_current_enabled": False},
        approved_for_scientific_use=approved,
    )
