"""Offline wavelength-scan intake and raw-count comparison for SR430 exports."""

from __future__ import annotations

import csv
import re
from decimal import Decimal, DecimalException
from itertools import pairwise
from math import sqrt
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from arspectwin.atomic.io import read_verified_bytes
from arspectwin.schemas import StrictModel, WavelengthMedium

_SCAN_COLUMNS = (
    "wavelength_nm", "cps", "cps_bg_sub", "total_counts", "peak_bin",
    "peak_bin_idx", "nrec", "elapsed_s", "cps_sigma",
)
_SHA256 = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
_POSITIVE = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]
_COUNTS = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]


class SR430ScanPoint(StrictModel):
    """Counts accumulated at one scan setpoint in nm, with live time in seconds."""

    setpoint_nm: _POSITIVE
    acquired_windows: int = Field(strict=True, gt=0)
    live_time_s: _POSITIVE
    total_counts: int = Field(strict=True, ge=0)


class SR430Scan(StrictModel):
    """Completed single-grating export. The setpoint axis retains the exported coordinates."""

    schema_version: Literal["sr430-wavelength-observation/1"] = "sr430-wavelength-observation/1"
    source_sha256: _SHA256
    recorded_grating: Literal[1, 2]
    grating_request: Literal["1", "2", "当前"]
    bin_count: int = Field(strict=True, gt=0)
    bin_width_s: _POSITIVE
    background_mode: str
    saturation_reported: bool
    qc_flags_reported: bool
    points: tuple[SR430ScanPoint, ...] = Field(min_length=1)


class SR430ReplayFile(StrictModel):
    """Path relative to the prediction JSON and digest of the exact source bytes."""

    path: str = Field(min_length=1)
    sha256: _SHA256


class SR430ReplaySources(StrictModel):
    """Provenance required for the full raw-count prediction."""

    model_input: SR430ReplayFile
    acquisition_configuration: SR430ReplayFile
    wavelength: SR430ReplayFile
    line_shape: SR430ReplayFile
    spectral_response: SR430ReplayFile
    count_chain: SR430ReplayFile
    dark: SR430ReplayFile
    calibration_review: SR430ReplayFile


class SR430PredictionPoint(StrictModel):
    setpoint_nm: _POSITIVE
    live_time_s: _POSITIVE
    expected_counts: _COUNTS


class SR430Prediction(StrictModel):
    """Expected total counts including dark counts, at each declared scan setpoint."""

    schema_version: Literal["sr430-raw-count-prediction/1"]
    observation_sha256: _SHA256
    model_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    grating: Literal[1, 2]
    wavelength_medium: WavelengthMedium
    count_basis: Literal["raw_total_including_dark"]
    sources: SR430ReplaySources
    points: tuple[SR430PredictionPoint, ...] = Field(min_length=1)


class SR430ResidualPoint(SR430ScanPoint):
    expected_counts: _COUNTS
    predicted_minus_observed_counts: float = Field(allow_inf_nan=False)
    observed_poisson_sigma_counts: _COUNTS


class SR430Comparison(StrictModel):
    schema_version: Literal["sr430-raw-count-comparison/1"] = "sr430-raw-count-comparison/1"
    scientific_review: Literal["not_evaluated"] = "not_evaluated"
    observed_uncertainty_basis: Literal["sqrt_of_raw_counts"] = "sqrt_of_raw_counts"
    observation_sha256: _SHA256
    prediction_sha256: _SHA256
    comparison_code_sha256: _SHA256
    declared_model_commit: str
    grating: Literal[1, 2]
    wavelength_medium: WavelengthMedium
    count_basis: Literal["raw_total_including_dark"]
    qc_flags_reported: bool
    source_hashes: dict[str, _SHA256]
    points: tuple[SR430ResidualPoint, ...]


def _fields(comments: list[str], prefix: str) -> dict[str, str]:
    matches = [line for line in comments if line.startswith(prefix)]
    if len(matches) != 1:
        raise ValueError(f"expected one SR430 metadata record starting with {prefix}")
    return dict(re.findall(r"(\w+)=([^\s]+)", matches[0]))


def _positive_decimal(text: str) -> Decimal:
    value = Decimal(text)
    if not value.is_finite() or value <= 0:
        raise ValueError("expected a finite positive decimal")
    return value


def _half_six_digit_unit(value: Decimal) -> Decimal:
    # sp_worker writes these two header fields with %.6g.
    return Decimal("0.5").scaleb(value.adjusted() - 5)


def _scan_point(
    row: list[str], bin_count: int, bin_width: Decimal, bin_rounding: Decimal,
) -> SR430ScanPoint:
    if len(row) != len(_SCAN_COLUMNS):
        raise ValueError("wrong number of fields")
    setpoint, exported_cps, _, counts, _, _, repetitions, _, _ = row
    total_counts, acquired_windows = int(counts), int(repetitions)
    if total_counts < 0 or acquired_windows <= 0:
        raise ValueError("expected nonnegative counts and a positive effective window count")
    cps = Decimal(exported_cps)
    live_time = acquired_windows * bin_count * bin_width
    # The CSV rounds cps to one decimal. Propagate header rounding into that check.
    time_rounding = acquired_windows * bin_count * bin_rounding
    lower_cps = total_counts / (live_time + time_rounding)
    upper_cps = total_counts / (live_time - time_rounding)
    if not cps.is_finite() or not lower_cps - Decimal("0.05") <= cps <= upper_cps + Decimal("0.05"):
        raise ValueError("raw cps disagrees with total_counts / live_time_s")
    return SR430ScanPoint(
        setpoint_nm=float(_positive_decimal(setpoint)),
        acquired_windows=acquired_windows,
        live_time_s=float(live_time),
        total_counts=total_counts,
    )


def load_sr430_wavelength_scan(csv_path: Path, *, expected_sha256: str | None = None) -> SR430Scan:
    """Read a completed SR430 spectrum export and verify its raw count arithmetic."""
    content, file_hash = read_verified_bytes(csv_path, expected_sha256)
    lines = content.decode("utf-8-sig").splitlines()
    comments = [line[1:].strip() for line in lines if line.startswith("#")]
    data = (line for line in lines if line.strip() and not line.startswith("#"))
    reader = csv.reader(data, strict=True)
    if tuple(next(reader, ())) != _SCAN_COLUMNS:
        raise ValueError("expected the SR430 wavelength-scan CSV columns with per-point nrec")
    if any(line.startswith(("segs=", "gr_switch=")) for line in comments):
        raise ValueError("comparison requires a single segment and a fixed grating")
    try:
        timing = _fields(comments, "T_BIN=")
        grating_request = timing["grating_req"]
        if grating_request not in ("1", "2", "当前"):
            raise ValueError("comparison requires a fixed grating setting")
        recorded_grating = int(_fields(comments, "波长扫描（光谱）")["grating"])
        if grating_request != "当前" and int(grating_request) != recorded_grating:
            raise ValueError("recorded grating differs from the requested grating")
        bin_count = int(timing["nbins"])
        if bin_count <= 0:
            raise ValueError("expected a positive bin count")
        bin_width = _positive_decimal(timing["T_BIN"].removesuffix("s"))
        window = _positive_decimal(timing["window"].removesuffix("s"))
        bin_rounding = _half_six_digit_unit(bin_width)
        if abs(bin_width * bin_count - window) > (
            bin_rounding * bin_count + _half_six_digit_unit(window)
        ):
            raise ValueError("reported window disagrees with T_BIN times nbins")
        footer = _fields(comments, "ok=")
        if any(int(footer[key]) != 0 for key in ("fail", "skip", "aborted", "terminated")):
            raise ValueError("scan footer reports an incomplete acquisition")
        points = []
        for row_number, row in enumerate(reader, start=1):
            try:
                points.append(_scan_point(row, bin_count, bin_width, bin_rounding))
            except (ValueError, DecimalException) as error:
                raise ValueError(f"SR430 data row {row_number}: {error}") from error
        if int(footer["ok"]) != len(points):
            raise ValueError("scan footer point count disagrees with data rows")
        if any(left.setpoint_nm >= right.setpoint_nm for left, right in pairwise(points)):
            raise ValueError("SR430 setpoints must be strictly increasing")
        return SR430Scan.model_validate({
            "source_sha256": file_hash,
            "recorded_grating": recorded_grating,
            "grating_request": grating_request,
            "bin_count": bin_count,
            "bin_width_s": float(bin_width),
            "background_mode": timing["bg_mode"],
            "saturation_reported": any(line.startswith("saturated=") for line in comments),
            "qc_flags_reported": any(line.startswith("qc_flags=") for line in comments),
            "points": points,
        })
    except (KeyError, csv.Error, DecimalException) as error:
        raise ValueError(f"invalid SR430 scan metadata or CSV: {error}") from error


def _verified_source_hash(root: Path, reference: SR430ReplayFile) -> str:
    relative_path = Path(reference.path)
    source_path = (root / relative_path).resolve()
    if relative_path.anchor or not source_path.is_relative_to(root):
        raise ValueError("SR430 prediction source must be relative to its bundle directory")
    _, actual = read_verified_bytes(source_path, reference.sha256)
    return actual


def compare_sr430_raw_counts(csv_path: Path, prediction_path: Path) -> SR430Comparison:
    """Compare source-bound predictions and observations without fitting or interpolating."""
    prediction_data, prediction_hash = read_verified_bytes(prediction_path, None)
    prediction = SR430Prediction.model_validate_json(prediction_data)
    scan = load_sr430_wavelength_scan(csv_path, expected_sha256=prediction.observation_sha256)
    if prediction.grating != scan.recorded_grating:
        raise ValueError("SR430 prediction grating differs from the observation")
    if scan.saturation_reported:
        raise ValueError("SR430 acquisition reports saturated counts")
    if len(prediction.points) != len(scan.points):
        raise ValueError("SR430 observation and prediction point counts differ")
    root = prediction_path.resolve().parent
    source_hashes = {
        role: _verified_source_hash(root, getattr(prediction.sources, role))
        for role in SR430ReplaySources.model_fields
    }
    points = []
    for index, (observed, expected) in enumerate(
        zip(scan.points, prediction.points, strict=True), start=1,
    ):
        if expected.setpoint_nm != observed.setpoint_nm:
            raise ValueError(f"SR430 row {index}: prediction setpoint differs from observation")
        if expected.live_time_s != observed.live_time_s:
            raise ValueError(f"SR430 row {index}: prediction live time differs from observation")
        points.append(SR430ResidualPoint(
            setpoint_nm=observed.setpoint_nm,
            acquired_windows=observed.acquired_windows,
            live_time_s=observed.live_time_s,
            total_counts=observed.total_counts,
            expected_counts=expected.expected_counts,
            predicted_minus_observed_counts=expected.expected_counts - observed.total_counts,
            observed_poisson_sigma_counts=sqrt(observed.total_counts),
        ))
    _, code_hash = read_verified_bytes(Path(__file__), None)
    return SR430Comparison(
        observation_sha256=scan.source_sha256,
        prediction_sha256=prediction_hash,
        comparison_code_sha256=code_hash,
        declared_model_commit=prediction.model_commit,
        grating=scan.recorded_grating,
        wavelength_medium=prediction.wavelength_medium,
        count_basis=prediction.count_basis,
        qc_flags_reported=scan.qc_flags_reported,
        source_hashes=source_hashes,
        points=tuple(points),
    )
