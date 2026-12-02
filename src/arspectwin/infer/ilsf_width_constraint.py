"""Provenance and admissibility gate for a future independently constrained ILSF fit.

This module does not estimate or supply calibration values. It rejects a free two-width
Gaussian fit unless a separately sourced, reviewed width measurement is available.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import ArrayLike
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.instrument import GeneralSpectrometerModel
from arspectwin.schemas import LicenseStatus, StrictModel, WavelengthMedium


class IlsfWidthNotIdentifiableError(ValueError):
    """A proposed two-width inversion lacks an independent usable ILSF constraint."""


class IlsfWidthCalibrationSnapshot(StrictModel):
    """Metadata and SI measurement from an independently authored calibration source."""

    schema_version: Literal["1.0.0"]
    snapshot_id: str = Field(min_length=1)
    source_name: str = Field(min_length=1)
    source_version: str = Field(min_length=1)
    access_date: date
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    license_status: LicenseStatus
    review_status: Literal["pending", "approved", "rejected"]
    reviewer: str | None = None
    reviewed_at: datetime | None = None
    instrument_model_id: str = Field(min_length=1)
    wavelength_medium: WavelengthMedium
    wavelength_min_m: float = Field(gt=0.0)
    wavelength_max_m: float = Field(gt=0.0)
    ilsf_fwhm_m: float = Field(gt=0.0)
    standard_uncertainty_m: float = Field(gt=0.0)
    measurement_method: str = Field(min_length=1)
    independent_of_oes_fit: Literal[True]
    applicability_statement: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_review_and_widths(self) -> IlsfWidthCalibrationSnapshot:
        if not all(
            np.isfinite(value)
            for value in (
                self.wavelength_min_m,
                self.wavelength_max_m,
                self.ilsf_fwhm_m,
                self.standard_uncertainty_m,
            )
        ):
            raise ValueError("ILSF calibration widths and wavelength bounds must be finite")
        if self.wavelength_max_m <= self.wavelength_min_m:
            raise ValueError("ILSF calibration wavelength bounds must be ordered")
        decided = self.review_status in {"approved", "rejected"}
        if decided and (not self.reviewer or self.reviewed_at is None):
            raise ValueError("decided ILSF review requires reviewer and reviewed_at")
        if self.reviewed_at is not None and (
            self.reviewed_at.tzinfo is None or self.reviewed_at.utcoffset() is None
        ):
            raise ValueError("ILSF reviewed_at must include a timezone offset")
        if self.review_status == "pending" and (
            self.reviewer is not None or self.reviewed_at is not None
        ):
            raise ValueError("pending ILSF review cannot claim reviewer identity")
        if self.review_status == "approved" and self.license_status is not LicenseStatus.REVIEWED:
            raise ValueError("approved ILSF snapshot requires reviewed source rights")
        return self


@dataclass(frozen=True)
class LoadedIlsfWidthConstraint:
    snapshot: IlsfWidthCalibrationSnapshot
    snapshot_path: Path
    snapshot_file_sha256: str
    source_path: Path
    source_file_sha256: str


def require_independent_ilsf_width_constraint(
    snapshot_path: str | Path | None,
    source_path: str | Path | None,
    instrument: GeneralSpectrometerModel,
    line_centers_m: ArrayLike,
) -> LoadedIlsfWidthConstraint:
    """Fail closed before a two-width fit when external width information is absent."""
    if snapshot_path is None or source_path is None:
        raise IlsfWidthNotIdentifiableError(
            "independent ILSF width source and snapshot are required for a two-width fit"
        )
    resolved_snapshot = Path(snapshot_path).resolve()
    resolved_source = Path(source_path).resolve()
    payload: Any = yaml.safe_load(resolved_snapshot.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("ILSF calibration snapshot must be a YAML mapping")
    snapshot = IlsfWidthCalibrationSnapshot.model_validate(payload)
    source_hash = file_sha256(resolved_source)
    if source_hash != f"sha256:{snapshot.source_sha256}":
        raise ValueError("ILSF calibration source hash mismatch")
    if snapshot.review_status != "approved":
        raise IlsfWidthNotIdentifiableError(
            "independent ILSF calibration must be approved before a two-width fit"
        )
    if snapshot.instrument_model_id != instrument.model_id:
        raise IlsfWidthNotIdentifiableError("ILSF calibration instrument model does not match")
    if snapshot.wavelength_medium is not instrument.wavelength_medium:
        raise IlsfWidthNotIdentifiableError("ILSF calibration wavelength medium does not match")
    centers = np.asarray(line_centers_m, dtype=np.float64)
    if centers.ndim != 1 or centers.size == 0 or not np.all(np.isfinite(centers)):
        raise ValueError("line centers must be a non-empty finite SI wavelength array")
    if np.any(
        (centers < snapshot.wavelength_min_m) | (centers > snapshot.wavelength_max_m)
    ):
        raise IlsfWidthNotIdentifiableError(
            "ILSF calibration wavelength coverage does not include all fit lines"
        )
    if (
        np.any(instrument.ilsf_lorentz_fraction != 0.0)
        or not np.allclose(
            instrument.ilsf_fwhm_m,
            instrument.ilsf_fwhm_m[0],
            rtol=1e-12,
            atol=0.0,
        )
    ):
        raise IlsfWidthNotIdentifiableError(
            "ILSF calibration contract currently supports only constant Gaussian ILSF"
        )
    return LoadedIlsfWidthConstraint(
        snapshot=snapshot,
        snapshot_path=resolved_snapshot,
        snapshot_file_sha256=file_sha256(resolved_snapshot),
        source_path=resolved_source,
        source_file_sha256=source_hash,
    )
