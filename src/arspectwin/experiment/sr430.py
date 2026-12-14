"""Offline wavelength-scan intake and raw-count comparison for SR430 exports."""

from __future__ import annotations

import csv
import hashlib
import math
import re
from datetime import datetime
from decimal import Decimal, DecimalException
from itertools import pairwise
from math import sqrt
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from arspectwin.atomic.io import read_verified_bytes
from arspectwin.schemas import StrictModel, WavelengthMedium

SINGLE_BIN_REGISTER_CEILING = 32767
QC_BIT_LOW_COUNTS = 1
QC_BIT_ISOLATED_SPIKE = 2
_ALLOWED_QC_BITS = frozenset({QC_BIT_LOW_COUNTS, QC_BIT_ISOLATED_SPIKE})
_QC_TOKEN_RE = re.compile(r"^([0-9]+(?:\.[0-9]+)?):([0-9]+)$")
_STRICT_INT = Annotated[int, Field(strict=True)]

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


class SR430QCFlagPoint(StrictModel):
    """Per-setpoint quality-control bitmask entry parsed from ``# qc_flags=...``."""

    setpoint_nm: _POSITIVE
    flag_bits: int = Field(strict=True, gt=0)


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
    qc_flag_points: tuple[SR430QCFlagPoint, ...] = ()
    points: tuple[SR430ScanPoint, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_qc_consistency(self) -> SR430Scan:
        if self.qc_flag_points and not self.qc_flags_reported:
            raise ValueError("qc_flags_reported cannot be False when qc_flag_points is non-empty")
        return self


class SR430QCReviewWaiver(StrictModel):
    """Human-reviewed sidecar waiving specific non-saturation QC bits for one exact scan."""

    schema_version: Literal["sr430-qc-review-waiver/1"] = "sr430-qc-review-waiver/1"
    observation_sha256: _SHA256
    reviewer: str = Field(min_length=1)
    reviewed_at: datetime
    allowed_flag_bits: tuple[_STRICT_INT, ...] = Field(min_length=1)
    rationale: str = Field(min_length=1)

    @field_validator("reviewed_at")
    @classmethod
    def _require_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("reviewed_at must include timezone offset")
        return value

    @field_validator("allowed_flag_bits")
    @classmethod
    def _validate_flag_bits(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        for bit in value:
            if isinstance(bit, bool) or bit not in _ALLOWED_QC_BITS:
                raise ValueError(
                    f"unsupported QC flag bit {bit!r}; allowed bits are {sorted(_ALLOWED_QC_BITS)}"
                )
        return tuple(sorted(set(value)))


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


class SR430RelativeShapePoint(SR430ScanPoint):
    """Point-wise dark-subtracted relative-shape comparison (uncalibrated etendue)."""

    dark_expected_counts: _COUNTS
    observed_net_counts: float = Field(allow_inf_nan=False)
    predicted_scaled_net_counts: float = Field(allow_inf_nan=False)
    predicted_total_counts: _COUNTS
    residual_counts: float = Field(allow_inf_nan=False)
    whitened_residual: float = Field(allow_inf_nan=False)


class SR430RelativeShapeComparison(StrictModel):
    """Explicit relative-shape comparison when absolute etendue/response is uncalibrated.

    Fits a single scalar amplitude scale against dark-subtracted counts using raw Poisson
    weights (floor 1.0) to inspect wavelength alignment, line shape, and normalized line
    ratios. Explicitly prohibits claiming absolute count calibration or E5 validation.
    """

    schema_version: Literal["sr430-relative-shape-comparison/1"] = (
        "sr430-relative-shape-comparison/1"
    )
    count_basis: Literal["relative_shape_uncalibrated_etendue"] = (
        "relative_shape_uncalibrated_etendue"
    )
    absolute_flux_calibrated: Literal[False] = False
    experimental_validation: Literal[False] = False
    scientific_review: Literal["not_evaluated"] = "not_evaluated"
    observed_uncertainty_basis: Literal["sqrt_of_raw_counts_floor_1"] = (
        "sqrt_of_raw_counts_floor_1"
    )
    observation_sha256: _SHA256
    qc_waiver_sha256: _SHA256 | None = None
    comparison_code_sha256: _SHA256
    grating: Literal[1, 2]
    wavelength_medium: WavelengthMedium
    model_id: str = Field(min_length=1)
    qc_flags_reported: bool
    qc_waiver_applied: bool
    scalar_scale_factor: _POSITIVE
    reduced_chi2: float = Field(ge=0.0, allow_inf_nan=False)
    normalized_l2_residual: float = Field(ge=0.0, allow_inf_nan=False)
    observed_peak_nm: _POSITIVE
    predicted_peak_nm: _POSITIVE
    peak_offset_nm: float = Field(allow_inf_nan=False)
    source_hashes: dict[str, _SHA256]
    points: tuple[SR430RelativeShapePoint, ...]


def _parse_qc_flag_points(comments: list[str]) -> tuple[bool, tuple[SR430QCFlagPoint, ...]]:
    """Parse ``# qc_flags=wl:bits,...`` lines into structured flag points."""
    qc_lines = [line for line in comments if line.startswith("qc_flags=")]
    if not qc_lines:
        return False, ()
    parsed: list[SR430QCFlagPoint] = []
    for line in qc_lines:
        payload = line.removeprefix("qc_flags=").strip()
        if not payload:
            continue
        for token in payload.split(","):
            entry = token.strip()
            if not entry:
                continue
            match = _QC_TOKEN_RE.match(entry)
            if match is None:
                # Preserve opaque legacy qc_flags lines as reported=True with empty points
                # so bitmask waivers cannot silently approve unparseable flags.
                return True, ()
            wl_nm = float(Decimal(match.group(1)))
            bits = int(match.group(2))
            if wl_nm <= 0.0 or bits <= 0:
                return True, ()
            parsed.append(SR430QCFlagPoint(setpoint_nm=wl_nm, flag_bits=bits))
    return True, tuple(parsed)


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
) -> tuple[SR430ScanPoint, int]:
    if len(row) != len(_SCAN_COLUMNS):
        raise ValueError("wrong number of fields")
    setpoint, exported_cps, _, counts, peak_bin_raw, _, repetitions, _, _ = row
    total_counts, acquired_windows, peak_bin = int(counts), int(repetitions), int(peak_bin_raw)
    if total_counts < 0 or acquired_windows <= 0 or peak_bin < 0:
        raise ValueError(
            "expected nonnegative counts/peak_bin and a positive effective window count"
        )
    cps = Decimal(exported_cps)
    live_time = acquired_windows * bin_count * bin_width
    # The CSV rounds cps to one decimal. Propagate header rounding into that check.
    time_rounding = acquired_windows * bin_count * bin_rounding
    lower_cps = total_counts / (live_time + time_rounding)
    upper_cps = total_counts / (live_time - time_rounding)
    if not cps.is_finite() or not lower_cps - Decimal("0.05") <= cps <= upper_cps + Decimal("0.05"):
        raise ValueError("raw cps disagrees with total_counts / live_time_s")
    return (
        SR430ScanPoint(
            setpoint_nm=float(_positive_decimal(setpoint)),
            acquired_windows=acquired_windows,
            live_time_s=float(live_time),
            total_counts=total_counts,
        ),
        peak_bin,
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
        points: list[SR430ScanPoint] = []
        peak_bin_saturated = False
        for row_number, row in enumerate(reader, start=1):
            try:
                pt, peak_bin = _scan_point(row, bin_count, bin_width, bin_rounding)
                points.append(pt)
                if peak_bin >= SINGLE_BIN_REGISTER_CEILING:
                    peak_bin_saturated = True
            except (ValueError, DecimalException) as error:
                raise ValueError(f"SR430 data row {row_number}: {error}") from error
        if int(footer["ok"]) != len(points):
            raise ValueError("scan footer point count disagrees with data rows")
        if any(left.setpoint_nm >= right.setpoint_nm for left, right in pairwise(points)):
            raise ValueError("SR430 setpoints must be strictly increasing")
        qc_flags_reported, qc_flag_points = _parse_qc_flag_points(comments)
        return SR430Scan.model_validate({
            "source_sha256": file_hash,
            "recorded_grating": recorded_grating,
            "grating_request": grating_request,
            "bin_count": bin_count,
            "bin_width_s": float(bin_width),
            "background_mode": timing["bg_mode"],
            "saturation_reported": (
                any(line.startswith("saturated=") for line in comments) or peak_bin_saturated
            ),
            "qc_flags_reported": qc_flags_reported,
            "qc_flag_points": qc_flag_points,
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


def load_sr430_qc_waiver(
    waiver_path: Path, *, expected_sha256: str | None = None
) -> tuple[SR430QCReviewWaiver, str]:
    """Read and validate a human-reviewed ``sr430-qc-review-waiver/1`` JSON sidecar."""
    raw_bytes, digest = read_verified_bytes(waiver_path, expected_sha256)
    waiver = SR430QCReviewWaiver.model_validate_json(raw_bytes)
    return waiver, digest


def validate_sr430_qc_waiver(scan: SR430Scan, waiver: SR430QCReviewWaiver) -> None:
    """Verify that a QC review waiver binds ``scan`` and covers every reported flag bit.

    Hardware saturation can never be waived by a QC review sidecar.
    """
    if scan.saturation_reported:
        raise ValueError("SR430 scan reports saturated counts; saturation cannot be waived")
    if waiver.observation_sha256 != scan.source_sha256:
        raise ValueError(
            f"SR430 QC waiver observation_sha256 {waiver.observation_sha256} "
            f"does not match scan {scan.source_sha256}"
        )
    if scan.qc_flags_reported:
        if not scan.qc_flag_points:
            raise ValueError(
                "SR430 scan has unparseable qc_flags line; cannot apply bitmask QC waiver"
            )
        allowed_mask = 0
        for bit in waiver.allowed_flag_bits:
            allowed_mask |= bit
        for flagged in scan.qc_flag_points:
            if flagged.flag_bits & ~allowed_mask:
                raise ValueError(
                    f"SR430 QC flag bits {flagged.flag_bits} at {flagged.setpoint_nm:.4f} nm "
                    f"are not covered by waiver allowed_flag_bits={waiver.allowed_flag_bits}"
                )


def compare_sr430_relative_shape(
    scan: SR430Scan,
    model_relative_rate: tuple[float, ...] | list[float],
    *,
    dark_cps_per_point: tuple[float, ...] | list[float],
    wavelength_medium: WavelengthMedium,
    model_id: str,
    source_hashes: dict[str, str],
    qc_waiver: SR430QCReviewWaiver | None = None,
    qc_waiver_sha256: str | None = None,
) -> SR430RelativeShapeComparison:
    """Compare an SR430 scan against an uncalibrated-etendue relative count-rate shape.

    Fits a single positive scalar scale factor ``alpha`` so that expected net counts at
    point ``i`` are ``alpha * model_relative_rate[i] * live_time_s[i]``, using raw
    Poisson weights ``1 / max(total_counts, 1)``. Saturation is always rejected;
    reported QC flags require a matching :class:`SR430QCReviewWaiver`.
    """
    if scan.saturation_reported:
        raise ValueError("SR430 scan reports saturated counts; relative-shape comparison blocked")
    resolved_waiver_sha256: str | None = qc_waiver_sha256
    if qc_waiver is not None:
        validate_sr430_qc_waiver(scan, qc_waiver)
        if resolved_waiver_sha256 is None:
            canonical = qc_waiver.model_dump_json().encode("utf-8")
            resolved_waiver_sha256 = "sha256:" + hashlib.sha256(canonical).hexdigest()
    else:
        if qc_waiver_sha256 is not None:
            raise ValueError("qc_waiver_sha256 cannot be supplied without qc_waiver")
        if scan.qc_flags_reported:
            raise ValueError(
                "SR430 scan reports qc_flags; explicit SR430QCReviewWaiver is required "
                "for relative-shape comparison"
            )

    n_pts = len(scan.points)
    if n_pts < 2:
        raise ValueError(
            "relative-shape comparison requires at least 2 scan points to leave residual dof"
        )
    if len(model_relative_rate) != n_pts:
        raise ValueError(
            f"model_relative_rate length ({len(model_relative_rate)}) != "
            f"scan points ({n_pts})"
        )
    if len(dark_cps_per_point) != n_pts:
        raise ValueError(
            f"dark_cps_per_point length ({len(dark_cps_per_point)}) != scan points ({n_pts})"
        )

    model_rates = [float(v) for v in model_relative_rate]
    dark_vals = [float(v) for v in dark_cps_per_point]
    if any(not math.isfinite(v) or v < 0.0 for v in model_rates):
        raise ValueError("model_relative_rate must contain finite nonnegative values")
    if max(model_rates) <= 0.0:
        raise ValueError("model_relative_rate must have at least one strictly positive value")
    if any(not math.isfinite(v) or v < 0.0 for v in dark_vals):
        raise ValueError("dark_cps_per_point must contain finite nonnegative values")

    obs_net: list[float] = []
    obs_net_cps: list[float] = []
    dark_counts: list[float] = []
    model_exposure_basis: list[float] = []
    weights: list[float] = []
    for pt, dark_cps, m_rate in zip(scan.points, dark_vals, model_rates, strict=True):
        d_cnt = dark_cps * pt.live_time_s
        y_net = float(pt.total_counts) - d_cnt
        dark_counts.append(d_cnt)
        obs_net.append(y_net)
        obs_net_cps.append(y_net / pt.live_time_s)
        model_exposure_basis.append(m_rate * pt.live_time_s)
        weights.append(1.0 / max(float(pt.total_counts), 1.0))

    denom = sum(w * m * m for w, m in zip(weights, model_exposure_basis, strict=True))
    numer = sum(w * y * m for w, y, m in zip(weights, obs_net, model_exposure_basis, strict=True))
    if denom <= 0.0 or not math.isfinite(numer / denom) or (numer / denom) <= 0.0:
        raise ValueError(
            "relative-shape fit yielded non-positive scale factor; "
            "dark-subtracted observation does not align with model profile"
        )
    alpha = numer / denom

    rel_points: list[SR430RelativeShapePoint] = []
    chi2_sum = 0.0
    diff_sq_sum = 0.0
    obs_net_sq_sum = 0.0
    for pt, d_cnt, y_net, m_basis, w in zip(
        scan.points, dark_counts, obs_net, model_exposure_basis, weights, strict=True
    ):
        pred_net = alpha * m_basis
        pred_tot = d_cnt + pred_net
        res = pred_tot - float(pt.total_counts)
        white = res * sqrt(w)
        chi2_sum += white * white
        diff_sq_sum += (pred_net - y_net) ** 2
        obs_net_sq_sum += y_net * y_net
        rel_points.append(
            SR430RelativeShapePoint(
                setpoint_nm=pt.setpoint_nm,
                acquired_windows=pt.acquired_windows,
                live_time_s=pt.live_time_s,
                total_counts=pt.total_counts,
                dark_expected_counts=d_cnt,
                observed_net_counts=y_net,
                predicted_scaled_net_counts=pred_net,
                predicted_total_counts=pred_tot,
                residual_counts=res,
                whitened_residual=white,
            )
        )

    dof = max(n_pts - 1, 1)
    reduced_chi2 = chi2_sum / float(dof)
    norm_l2 = sqrt(diff_sq_sum) / max(sqrt(obs_net_sq_sum), 1e-12)

    obs_peak_idx = max(range(n_pts), key=lambda i: obs_net_cps[i])
    pred_peak_idx = max(range(n_pts), key=lambda i: model_rates[i])
    obs_peak_nm = scan.points[obs_peak_idx].setpoint_nm
    pred_peak_nm = scan.points[pred_peak_idx].setpoint_nm

    _, code_hash = read_verified_bytes(Path(__file__), None)
    return SR430RelativeShapeComparison(
        observation_sha256=scan.source_sha256,
        qc_waiver_sha256=resolved_waiver_sha256,
        comparison_code_sha256=code_hash,
        grating=scan.recorded_grating,
        wavelength_medium=wavelength_medium,
        model_id=model_id,
        qc_flags_reported=scan.qc_flags_reported,
        qc_waiver_applied=qc_waiver is not None,
        scalar_scale_factor=alpha,
        reduced_chi2=reduced_chi2,
        normalized_l2_residual=norm_l2,
        observed_peak_nm=obs_peak_nm,
        predicted_peak_nm=pred_peak_nm,
        peak_offset_nm=obs_peak_nm - pred_peak_nm,
        source_hashes=dict(source_hashes),
        points=tuple(rel_points),
    )
