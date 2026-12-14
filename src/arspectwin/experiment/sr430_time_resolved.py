"""Read-only intake, saturation, Fano-factor, and gate-rebinning contract for 1024-bin SR430 data.

Supports both single-wavelength waveform exports and 2-D ``(setpoints x n_bins)`` matrix
exports from the Shamrock SR-500i + SR430 + Hamamatsu R928 acquisition station. Enforces:

- SR430 hardware single-bin register saturation ceiling (``>= 32767`` counts/bin);
- Empirical Fano factor (``var / mean``) overdispersion audit to detect steady-lamp PMT
  afterpulsing or pulsed trigger jitter before assuming Poisson bin independence;
- Trusted temporal gate rebinning (default floor ``>= 100 us``) into non-overlapping
  ``(setpoints x n_gates)`` arrays compatible with ``TransientSR430Observation``;
- Explicit refusal of physical ``t = 0`` lifetime claims in Mode B (``trig_mode='B'``) or
  uncalibrated external TTL Mode A (``trigger_jitter_calibrated=False``).
"""

from __future__ import annotations

import csv
import math
import re
from itertools import pairwise
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from pydantic import Field, model_validator

from arspectwin.atomic.io import read_verified_bytes
from arspectwin.schemas import StrictModel

SINGLE_BIN_REGISTER_CEILING = 32767
TRUSTED_MIN_GATE_WIDTH_S = 100e-6
FANO_OVERDISPERSION_THRESHOLD = 1.25

_SHA256 = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
_POSITIVE = Annotated[float, Field(strict=True, gt=0.0, allow_inf_nan=False)]
_STRICT_INT = Annotated[int, Field(strict=True)]


class SR430BinFanoPoint(StrictModel):
    """Empirical per-setpoint bin-count dispersion metrics (Fano factor = var / mean)."""

    setpoint_nm: _POSITIVE
    bin_start: int = Field(strict=True, ge=0)
    bin_stop: int = Field(strict=True, gt=0)
    mean_counts_per_bin: float = Field(ge=0.0, allow_inf_nan=False)
    var_counts_per_bin: float = Field(ge=0.0, allow_inf_nan=False)
    fano_factor: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    overdispersed_flag: bool


class SR430TimeResolvedFanoAudit(StrictModel):
    """Collection of per-setpoint Fano-factor diagnostics for one time-resolved SR430 file."""

    schema_version: Literal["sr430-time-resolved-fano-audit/1"] = (
        "sr430-time-resolved-fano-audit/1"
    )
    observation_sha256: _SHA256
    overdispersion_threshold: float = Field(gt=0.0, allow_inf_nan=False)
    any_overdispersed: bool
    max_fano_factor: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    points: tuple[SR430BinFanoPoint, ...] = Field(min_length=1)


class SR430TimeResolvedMatrix(StrictModel):
    """Read-only 2-D ``(n_setpoints x n_bins)`` raw SR430 time-resolved observation."""

    schema_version: Literal["sr430-time-resolved-observation/1"] = (
        "sr430-time-resolved-observation/1"
    )
    experimental_validation: Literal[False] = False
    source_sha256: _SHA256
    layout: Literal["single_wavelength_waveform", "wavelength_bin_matrix"]
    recorded_grating: Literal[1, 2]
    trig_mode: Literal["A", "B"]
    trigger_jitter_calibrated: bool = False
    trigger_delay_s: float | None = Field(default=None, allow_inf_nan=False)
    trigger_jitter_sigma_s: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    physical_t0_valid: bool
    t0_refusal_reason: str | None = None
    bin_count: int = Field(strict=True, gt=0)
    bin_width_s: _POSITIVE
    setpoints_nm: tuple[float, ...] = Field(min_length=1)
    acquired_windows: tuple[_STRICT_INT, ...] = Field(min_length=1)
    bin_counts: tuple[tuple[_STRICT_INT, ...], ...] = Field(min_length=1)
    single_bin_ceiling: int = Field(
        strict=True,
        default=SINGLE_BIN_REGISTER_CEILING,
        ge=1,
        le=SINGLE_BIN_REGISTER_CEILING,
    )
    max_bin_counts: int = Field(strict=True, ge=0)
    saturated_bin_count: int = Field(strict=True, ge=0)
    bin_saturation_reported: bool

    @model_validator(mode="after")
    def _validate_consistency(self) -> SR430TimeResolvedMatrix:
        n_sp = len(self.setpoints_nm)
        if len(self.acquired_windows) != n_sp or len(self.bin_counts) != n_sp:
            raise ValueError(
                "setpoints_nm, acquired_windows, and bin_counts must have identical row counts"
            )
        if any(not math.isfinite(w) or w <= 0.0 for w in self.setpoints_nm):
            raise ValueError("setpoints_nm must be finite positive values")
        if any(left >= right for left, right in pairwise(self.setpoints_nm)):
            raise ValueError("setpoints_nm must be strictly increasing")
        if any(w <= 0 for w in self.acquired_windows):
            raise ValueError("acquired_windows must be strictly positive integers")
        actual_max = 0
        actual_sat = 0
        for row_idx, row in enumerate(self.bin_counts):
            if len(row) != self.bin_count:
                raise ValueError(
                    f"row {row_idx} has {len(row)} bins; expected bin_count={self.bin_count}"
                )
            for c in row:
                if c < 0:
                    raise ValueError(f"row {row_idx} contains negative bin counts")
                if c > actual_max:
                    actual_max = c
                if c >= self.single_bin_ceiling:
                    actual_sat += 1
        if self.max_bin_counts != actual_max:
            raise ValueError(
                f"max_bin_counts ({self.max_bin_counts}) disagrees with bin_counts max "
                f"({actual_max})"
            )
        if self.saturated_bin_count != actual_sat:
            raise ValueError(
                f"saturated_bin_count ({self.saturated_bin_count}) disagrees with bin_counts "
                f"entries >= {self.single_bin_ceiling} ({actual_sat})"
            )
        if actual_sat > 0 and not self.bin_saturation_reported:
            raise ValueError(
                "bin_saturation_reported cannot be False when bins reach single_bin_ceiling"
            )
        if self.physical_t0_valid:
            if self.trig_mode != "A":
                raise ValueError("physical_t0_valid cannot be True when trig_mode != 'A'")
            if not self.trigger_jitter_calibrated:
                raise ValueError(
                    "physical_t0_valid cannot be True when trigger_jitter_calibrated is False"
                )
            if self.trigger_delay_s is None or self.trigger_jitter_sigma_s is None:
                raise ValueError(
                    "physical_t0_valid requires finite trigger_delay_s and trigger_jitter_sigma_s"
                )
        return self

    @property
    def bin_edges_s(self) -> tuple[float, ...]:
        """Nominal bin edges ``[0, T_BIN, 2*T_BIN, ..., nbins*T_BIN]`` in seconds."""
        return tuple(float(i * self.bin_width_s) for i in range(self.bin_count + 1))


class SR430RebinnedTimeObservation(StrictModel):
    """Gate-rebinned ``(n_setpoints x n_gates)`` counts aligned with TransientSR430Observation."""

    schema_version: Literal["sr430-rebinned-time-observation/1"] = (
        "sr430-rebinned-time-observation/1"
    )
    experimental_validation: Literal[False] = False
    source_sha256: _SHA256
    recorded_grating: Literal[1, 2]
    trig_mode: Literal["A", "B"]
    physical_t0_valid: bool
    t0_refusal_reason: str | None = None
    raw_bin_width_s: _POSITIVE
    bins_per_gate: int = Field(strict=True, gt=0)
    gate_width_s: _POSITIVE
    below_trusted_gate_floor: bool
    bin_saturation_reported: Literal[False] = False
    saturated_bin_count: Literal[0] = 0
    gate_edges_s: tuple[float, ...] = Field(min_length=2)
    setpoints_nm: tuple[float, ...] = Field(min_length=1)
    acquired_windows: tuple[_STRICT_INT, ...] = Field(min_length=1)
    gate_counts: tuple[tuple[_STRICT_INT, ...], ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_rebinned(self) -> SR430RebinnedTimeObservation:
        if self.physical_t0_valid and self.trig_mode != "A":
            raise ValueError("physical_t0_valid cannot be True when trig_mode != 'A'")
        if not self.physical_t0_valid and not self.t0_refusal_reason:
            raise ValueError("t0_refusal_reason is required when physical_t0_valid is False")
        expected_below = self.gate_width_s < TRUSTED_MIN_GATE_WIDTH_S - 1e-12
        if self.below_trusted_gate_floor != expected_below:
            raise ValueError(
                f"below_trusted_gate_floor ({self.below_trusted_gate_floor}) disagrees with "
                f"gate_width_s={self.gate_width_s} s vs floor {TRUSTED_MIN_GATE_WIDTH_S} s"
            )
        if not math.isclose(
            self.gate_width_s,
            float(self.bins_per_gate * self.raw_bin_width_s),
            rel_tol=1e-9,
            abs_tol=0.0,
        ):
            raise ValueError("gate_width_s must equal bins_per_gate * raw_bin_width_s")
        if any(not math.isfinite(e) or e < 0.0 for e in self.gate_edges_s):
            raise ValueError("gate_edges_s must be finite and nonnegative")
        if any(left >= right for left, right in pairwise(self.gate_edges_s)):
            raise ValueError("gate_edges_s must be strictly increasing")
        n_gates = len(self.gate_edges_s) - 1
        n_sp = len(self.setpoints_nm)
        if len(self.acquired_windows) != n_sp or len(self.gate_counts) != n_sp:
            raise ValueError(
                "setpoints_nm, acquired_windows, and gate_counts must have identical row counts"
            )
        if any(not math.isfinite(w) or w <= 0.0 for w in self.setpoints_nm):
            raise ValueError("setpoints_nm must be finite positive values")
        if any(left >= right for left, right in pairwise(self.setpoints_nm)):
            raise ValueError("setpoints_nm must be strictly increasing")
        if any(w <= 0 for w in self.acquired_windows):
            raise ValueError("acquired_windows must be strictly positive integers")
        for row_idx, row in enumerate(self.gate_counts):
            if len(row) != n_gates:
                raise ValueError(
                    f"row {row_idx} has {len(row)} gates; expected {n_gates} from gate_edges_s"
                )
            if any(c < 0 for c in row):
                raise ValueError(f"row {row_idx} contains negative gate counts")
        return self


def _evaluate_t0_validity(
    trig_mode: Literal["A", "B"],
    trigger_jitter_calibrated: bool,
    trigger_delay_s: float | None,
    trigger_jitter_sigma_s: float | None,
) -> tuple[bool, str | None]:
    if trig_mode == "B":
        return False, "trig_mode_B_lacks_physical_t0"
    if not trigger_jitter_calibrated:
        return False, "trig_mode_A_trigger_delay_and_jitter_uncalibrated"
    if (
        trigger_delay_s is None
        or trigger_jitter_sigma_s is None
        or not math.isfinite(trigger_delay_s)
        or not math.isfinite(trigger_jitter_sigma_s)
        or trigger_jitter_sigma_s < 0.0
    ):
        return False, "trig_mode_A_missing_or_invalid_delay_jitter_parameters"
    return True, None


def _parse_kv_comments(comments: list[str]) -> dict[str, str]:
    kv: dict[str, str] = {}
    for line in comments:
        for key, val in re.findall(r"(\w+)=([^\s]+)", line):
            if key not in kv:
                kv[key] = val
    return kv


def load_sr430_time_resolved_csv(
    csv_path: Path,
    *,
    expected_sha256: str | None = None,
    trigger_jitter_calibrated: bool = False,
    trigger_delay_s: float | None = None,
    trigger_jitter_sigma_s: float | None = None,
) -> SR430TimeResolvedMatrix:
    """Read a 1024-bin single-wavelength or 2-D matrix SR430 time-resolved CSV."""
    raw_bytes, digest = read_verified_bytes(csv_path, expected_sha256)
    lines = raw_bytes.decode("utf-8-sig").splitlines()
    comments = [line[1:].strip() for line in lines if line.startswith("#")]
    data_lines = [line for line in lines if line.strip() and not line.startswith("#")]
    reader = csv.reader(data_lines, strict=True)
    header = tuple(next(reader, ()))
    if not header:
        raise ValueError("SR430 time-resolved CSV is missing header row")

    kv = _parse_kv_comments(comments)
    try:
        grating_raw = int(kv["grating"])
        if grating_raw not in (1, 2):
            raise ValueError(f"unsupported grating={grating_raw}")
        grating: Literal[1, 2] = grating_raw  # type: ignore[assignment]
        bin_count = int(kv["nbins"])
        if bin_count <= 0:
            raise ValueError("nbins must be positive")
        bin_width_s = float(kv["T_BIN"].removesuffix("s"))
        if not math.isfinite(bin_width_s) or bin_width_s <= 0.0:
            raise ValueError("T_BIN must be finite and positive")
        trig_raw = kv["trig_mode"].upper()
        if trig_raw not in ("A", "B"):
            raise ValueError(f"unsupported trig_mode={trig_raw!r}; expected 'A' or 'B'")
        trig_mode: Literal["A", "B"] = trig_raw  # type: ignore[assignment]
    except KeyError as exc:
        raise ValueError(f"SR430 time-resolved metadata missing required key: {exc}") from exc

    layout: Literal["single_wavelength_waveform", "wavelength_bin_matrix"]
    setpoints: list[float] = []
    windows: list[int] = []
    matrix: list[tuple[int, ...]] = []

    if header in (("bin_index", "counts"), ("bin_index", "time_s", "counts")):
        layout = "single_wavelength_waveform"
        try:
            wl_nm = float(kv["wavelength_nm"])
            nrec = int(kv["nrec"])
        except KeyError as exc:
            raise ValueError(
                f"single-wavelength time-resolved CSV requires {exc} in header comments"
            ) from exc
        counts_col = len(header) - 1
        time_col = 1 if len(header) == 3 else None
        bins: list[int] = []
        for idx, row in enumerate(reader):
            if len(row) != len(header):
                raise ValueError(f"waveform row {idx + 1}: wrong column count")
            bin_idx = int(row[0])
            if bin_idx != idx:
                raise ValueError(f"waveform row {idx + 1}: expected bin_index={idx}, got {bin_idx}")
            if time_col is not None:
                t_val = float(row[time_col])
                expected_t = idx * bin_width_s
                if not math.isclose(t_val, expected_t, rel_tol=1e-4, abs_tol=1e-12):
                    raise ValueError(
                        f"waveform row {idx + 1}: time_s={t_val} disagrees with {expected_t}"
                    )
            cnt = int(row[counts_col])
            if cnt < 0:
                raise ValueError(f"waveform row {idx + 1}: negative counts")
            bins.append(cnt)
        if len(bins) != bin_count:
            raise ValueError(f"waveform has {len(bins)} bins; expected nbins={bin_count}")
        setpoints.append(wl_nm)
        windows.append(nrec)
        matrix.append(tuple(bins))
    elif header[0] == "wavelength_nm" and len(header) >= 3:
        layout = "wavelength_bin_matrix"
        has_nrec_col = header[1] == "nrec"
        bin_start_col = 2 if has_nrec_col else 1
        expected_bin_headers = tuple(f"bin_{i}" for i in range(bin_count))
        if header[bin_start_col:] != expected_bin_headers:
            raise ValueError(
                f"matrix CSV bin columns must match bin_0..bin_{bin_count - 1}"
            )
        default_nrec: int | None = None
        if not has_nrec_col:
            if "nrec" not in kv:
                raise ValueError("matrix CSV without nrec column requires nrec in header comments")
            default_nrec = int(kv["nrec"])
        for row_num, row in enumerate(reader, start=1):
            if len(row) != len(header):
                raise ValueError(f"matrix row {row_num}: wrong column count")
            wl_nm = float(row[0])
            nrec_val = int(row[1]) if has_nrec_col else int(default_nrec)  # type: ignore[arg-type]
            bins_row = tuple(int(v) for v in row[bin_start_col:])
            setpoints.append(wl_nm)
            windows.append(nrec_val)
            matrix.append(bins_row)
        if not setpoints:
            raise ValueError("SR430 time-resolved matrix CSV has no data rows")
    else:
        raise ValueError(f"unrecognized SR430 time-resolved CSV header: {header!r}")

    arr = np.asarray(matrix, dtype=np.int64)
    max_bin = int(np.max(arr))
    sat_count = int(np.sum(arr >= SINGLE_BIN_REGISTER_CEILING))
    comment_sat = any(line.startswith("saturated=") for line in comments)
    t0_valid, t0_reason = _evaluate_t0_validity(
        trig_mode, trigger_jitter_calibrated, trigger_delay_s, trigger_jitter_sigma_s
    )

    return SR430TimeResolvedMatrix(
        source_sha256=digest,
        layout=layout,
        recorded_grating=grating,
        trig_mode=trig_mode,
        trigger_jitter_calibrated=trigger_jitter_calibrated,
        trigger_delay_s=trigger_delay_s,
        trigger_jitter_sigma_s=trigger_jitter_sigma_s,
        physical_t0_valid=t0_valid,
        t0_refusal_reason=t0_reason,
        bin_count=bin_count,
        bin_width_s=bin_width_s,
        setpoints_nm=tuple(setpoints),
        acquired_windows=tuple(windows),
        bin_counts=tuple(matrix),
        single_bin_ceiling=SINGLE_BIN_REGISTER_CEILING,
        max_bin_counts=max_bin,
        saturated_bin_count=sat_count,
        bin_saturation_reported=(sat_count > 0) or comment_sat,
    )


def compute_bin_fano_diagnostics(
    observation: SR430TimeResolvedMatrix,
    *,
    bin_start: int = 0,
    bin_stop: int | None = None,
    overdispersion_threshold: float = FANO_OVERDISPERSION_THRESHOLD,
) -> SR430TimeResolvedFanoAudit:
    """Compute empirical Fano factor ``var / mean`` across bins for each setpoint.

    Used on steady-lamp or flat-top windows to diagnose PMT afterpulsing (e.g., observed
    ``1.48 - 2.23`` on R928 + SR430) or pulse-to-pulse trigger jitter before invoking
    independent-Poisson assumptions.
    """
    stop = observation.bin_count if bin_stop is None else bin_stop
    if bin_start < 0 or stop > observation.bin_count or stop - bin_start < 2:
        raise ValueError(
            f"invalid bin slice [{bin_start}, {stop}) for bin_count={observation.bin_count} "
            "(requires at least 2 bins)"
        )
    if not math.isfinite(overdispersion_threshold) or overdispersion_threshold <= 0.0:
        raise ValueError("overdispersion_threshold must be finite and positive")

    points: list[SR430BinFanoPoint] = []
    max_fano: float | None = None
    any_over = False
    for wl_nm, row in zip(observation.setpoints_nm, observation.bin_counts, strict=True):
        seg = np.asarray(row[bin_start:stop], dtype=np.float64)
        mean_v = float(np.mean(seg))
        var_v = float(np.var(seg, ddof=1))
        fano: float | None = None
        over = False
        if mean_v > 0.0:
            fano = var_v / mean_v
            over = fano > overdispersion_threshold
            if max_fano is None or fano > max_fano:
                max_fano = fano
        any_over = any_over or over
        points.append(
            SR430BinFanoPoint(
                setpoint_nm=wl_nm,
                bin_start=bin_start,
                bin_stop=stop,
                mean_counts_per_bin=mean_v,
                var_counts_per_bin=var_v,
                fano_factor=fano,
                overdispersed_flag=over,
            )
        )

    return SR430TimeResolvedFanoAudit(
        observation_sha256=observation.source_sha256,
        overdispersion_threshold=overdispersion_threshold,
        any_overdispersed=any_over,
        max_fano_factor=max_fano,
        points=tuple(points),
    )


def require_physical_t0_for_lifetime(
    observation: SR430TimeResolvedMatrix | SR430RebinnedTimeObservation,
) -> None:
    """Guard refusing physical ``t = 0`` lifetime / decay claims unless Mode A is calibrated."""
    if not observation.physical_t0_valid:
        raise ValueError(
            f"physical t=0 lifetime analysis refused: {observation.t0_refusal_reason}"
        )


def rebin_time_resolved_sr430(
    observation: SR430TimeResolvedMatrix,
    *,
    target_gate_width_s: float,
    allow_untrusted_sub_100us_gate: bool = False,
) -> SR430RebinnedTimeObservation:
    """Rebin raw SR430 bins into non-overlapping temporal gates preserving exact counts.

    Unconditionally refuses saturated observations (``bin_saturation_reported`` or any bin
    ``>= single_bin_ceiling``) so clipped hardware registers are never summed into gate
    counts. Refuses gates finer than the ``100 us`` trusted temporal floor unless
    ``allow_untrusted_sub_100us_gate=True``.
    """
    if observation.bin_saturation_reported or observation.saturated_bin_count > 0:
        raise ValueError(
            f"SR430 time-resolved observation reports hardware saturation "
            f"({observation.saturated_bin_count} bin(s) >= {observation.single_bin_ceiling}); "
            "quantitative rebinning refused"
        )
    if not math.isfinite(target_gate_width_s) or target_gate_width_s <= 0.0:
        raise ValueError("target_gate_width_s must be finite and positive")

    ratio = target_gate_width_s / observation.bin_width_s
    bins_per_gate = round(ratio)
    if bins_per_gate < 1 or not math.isclose(
        ratio, float(bins_per_gate), rel_tol=1e-9, abs_tol=0.0
    ):
        raise ValueError(
            f"target_gate_width_s={target_gate_width_s} s must be a positive integer multiple "
            f"of bin_width_s={observation.bin_width_s} s"
        )
    if observation.bin_count % bins_per_gate != 0:
        raise ValueError(
            f"bin_count={observation.bin_count} is not evenly divisible by "
            f"bins_per_gate={bins_per_gate}"
        )

    gate_width_s = float(bins_per_gate * observation.bin_width_s)
    below_floor = gate_width_s < TRUSTED_MIN_GATE_WIDTH_S - 1e-12
    if below_floor and not allow_untrusted_sub_100us_gate:
        raise ValueError(
            f"requested gate_width_s={gate_width_s:.6g} s is below trusted temporal floor "
            f"{TRUSTED_MIN_GATE_WIDTH_S:.6g} s (pass allow_untrusted_sub_100us_gate=True "
            "only for exploratory diagnostic checks)"
        )

    n_gates = observation.bin_count // bins_per_gate
    arr = np.asarray(observation.bin_counts, dtype=np.int64)
    rebinned = arr.reshape(len(observation.setpoints_nm), n_gates, bins_per_gate).sum(axis=2)
    gate_edges = tuple(float(i * gate_width_s) for i in range(n_gates + 1))

    return SR430RebinnedTimeObservation(
        source_sha256=observation.source_sha256,
        recorded_grating=observation.recorded_grating,
        trig_mode=observation.trig_mode,
        physical_t0_valid=observation.physical_t0_valid,
        t0_refusal_reason=observation.t0_refusal_reason,
        raw_bin_width_s=observation.bin_width_s,
        bins_per_gate=bins_per_gate,
        gate_width_s=gate_width_s,
        below_trusted_gate_floor=below_floor,
        gate_edges_s=gate_edges,
        setpoints_nm=observation.setpoints_nm,
        acquired_windows=observation.acquired_windows,
        gate_counts=tuple(tuple(int(v) for v in row.tolist()) for row in rebinned),
    )


__all__ = [
    "FANO_OVERDISPERSION_THRESHOLD",
    "SINGLE_BIN_REGISTER_CEILING",
    "TRUSTED_MIN_GATE_WIDTH_S",
    "SR430BinFanoPoint",
    "SR430RebinnedTimeObservation",
    "SR430TimeResolvedFanoAudit",
    "SR430TimeResolvedMatrix",
    "compute_bin_fano_diagnostics",
    "load_sr430_time_resolved_csv",
    "rebin_time_resolved_sr430",
    "require_physical_t0_for_lifetime",
]
