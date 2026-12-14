"""Read-only adapters for SpectroConsole ``spectro-meta/1``, dark baselines, and wlcal JSON.

Consumes offline files produced by the Shamrock SR-500i-B1-R + SR430 + Hamamatsu R928
acquisition station without modifying raw bytes or fabricating uncalibrated physical values
(such as exit-slit micron width when only a mechanical dial mark is recorded).
"""

from __future__ import annotations

import csv
import json
import math
import re
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import ConfigDict, Field, model_validator

from arspectwin.atomic.io import read_verified_bytes
from arspectwin.experiment.sr430 import SR430Scan
from arspectwin.schemas import StrictModel

_SHA256_RE = r"^sha256:[0-9a-f]{64}$"


class SpectroMetaSoftware(StrictModel):
    version: str = Field(min_length=1)
    read_mode: str = Field(min_length=1)
    bwth: int = Field(strict=True, ge=0)
    nbins: int = Field(strict=True, gt=0)
    rec_window_s: float = Field(gt=0.0, allow_inf_nan=False)


class SpectroMetaInstrument(StrictModel):
    serial: str = Field(min_length=1)
    n_gratings: int = Field(strict=True, ge=1)
    turret: int = Field(strict=True, ge=1)


class SpectroMetaConfig(StrictModel):
    wlcal_sha: str = Field(min_length=1)
    wlcal_updated: str = Field(min_length=1)
    baseline_sha: dict[str, str] = Field(default_factory=dict)


class SpectroMetaConditions(StrictModel):
    hv: float = Field(allow_inf_nan=False)
    grating: str = Field(min_length=1)
    filter: str = Field(min_length=1)
    flipper2: str = Field(min_length=1)
    slit_um: str = Field(min_length=1)
    exit_slit: str = Field(min_length=1)
    bwth: str = Field(min_length=1)
    dclv: str = Field(min_length=1)
    dcsl: str = Field(min_length=1)
    trlv: str = Field(min_length=1)
    trsl: str = Field(min_length=1)
    wl_cal: str = Field(min_length=1)
    trig_mode: str = Field(min_length=1)
    hv_mode: str = Field(min_length=1)

    @property
    def entrance_slit_m(self) -> float:
        val = float(self.slit_um)
        if not math.isfinite(val) or val <= 0.0:
            raise ValueError(f"invalid entrance slit_um: {self.slit_um!r}")
        return val * 1e-6

    @property
    def grating_index(self) -> Literal[1, 2]:
        val = int(self.grating)
        if val not in (1, 2):
            raise ValueError(f"unsupported grating index: {val}")
        return val  # type: ignore[return-value]


class SpectroMetaParams(StrictModel):
    start: float = Field(gt=0.0, allow_inf_nan=False)
    stop: float = Field(gt=0.0, allow_inf_nan=False)
    step: float = Field(gt=0.0, allow_inf_nan=False)
    nrec: int = Field(strict=True, gt=0)
    grating_req: str = Field(min_length=1)
    gr_switch: float = Field(ge=0.0, allow_inf_nan=False)
    bg_mode: str = Field(min_length=1)
    segs: tuple[Any, ...] = ()


class SpectroMetaV1(StrictModel):
    """Exact read-only contract for SpectroConsole ``spectro-meta/1`` sidecar JSON."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    schema_id: Literal["spectro-meta/1"] = Field(alias="schema")
    written_at: str = Field(min_length=1)
    title: str = Field(min_length=1)
    data_file: str = Field(min_length=1)
    software: SpectroMetaSoftware
    instrument: SpectroMetaInstrument
    config: SpectroMetaConfig
    operator: str = Field(min_length=1)
    conditions: SpectroMetaConditions
    params: SpectroMetaParams
    source_sha256: str = Field(pattern=_SHA256_RE)


class SR430DarkBaseline(StrictModel):
    """Read-only wavelength-dependent dark count-rate baseline (``wavelength_nm,cps``)."""

    schema_version: Literal["sr430-dark-baseline/1"] = "sr430-dark-baseline/1"
    source_sha256: str = Field(pattern=_SHA256_RE)
    tag: str | None = None
    recorded_grating: Literal[1, 2] | None = None
    merged_multi_grating: bool = False
    hv_V: float | None = Field(default=None, allow_inf_nan=False)
    hv_ok: bool | None = None
    bwth: int | None = None
    window_s: float | None = Field(default=None, gt=0.0, allow_inf_nan=False)
    wavelength_nm: tuple[float, ...] = Field(min_length=2)
    dark_cps: tuple[float, ...] = Field(min_length=2)
    mean_cps: float = Field(ge=0.0, allow_inf_nan=False)
    min_cps: float = Field(ge=0.0, allow_inf_nan=False)
    max_cps: float = Field(ge=0.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _validate_arrays(self) -> SR430DarkBaseline:
        if len(self.wavelength_nm) != len(self.dark_cps):
            raise ValueError("wavelength_nm and dark_cps must have equal length")
        if any(not math.isfinite(w) or w <= 0.0 for w in self.wavelength_nm):
            raise ValueError("dark baseline wavelength_nm must be finite and positive")
        if any(left >= right for left, right in pairwise(self.wavelength_nm)):
            raise ValueError("dark baseline wavelength_nm must be strictly increasing")
        if any(not math.isfinite(c) or c < 0.0 for c in self.dark_cps):
            raise ValueError("dark_cps must be finite and nonnegative")
        return self

    def interpolate_cps(self, setpoints_nm: tuple[float, ...] | list[float]) -> tuple[float, ...]:
        """Linearly interpolate dark cps inside baseline coverage (forbids extrapolation)."""
        wl_lo, wl_hi = self.wavelength_nm[0], self.wavelength_nm[-1]
        pts = np.asarray(setpoints_nm, dtype=np.float64)
        if pts.ndim != 1 or pts.size == 0 or not np.all(np.isfinite(pts)):
            raise ValueError("setpoints_nm must be finite 1-D non-empty")
        if float(np.min(pts)) < wl_lo or float(np.max(pts)) > wl_hi:
            raise ValueError(
                f"requested setpoints [{float(np.min(pts)):.3f}, {float(np.max(pts)):.3f}] nm "
                f"exceed dark baseline coverage [{wl_lo:.3f}, {wl_hi:.3f}] nm"
            )
        interp = np.interp(pts, self.wavelength_nm, self.dark_cps)
        return tuple(float(v) for v in interp.tolist())


class SR430WavelengthCalTable(StrictModel):
    """Read-only parser for ``波长标定.json`` piecewise grating offset tables."""

    schema_version: Literal["sr430-wlcal-table/1"] = "sr430-wlcal-table/1"
    source_sha256: str = Field(pattern=_SHA256_RE)
    enabled: bool
    auto_update: bool
    updated: str = Field(min_length=1)
    note_slit: str | None = None
    grating1: tuple[tuple[float, float], ...] = Field(min_length=1)
    grating2: tuple[tuple[float, float], ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_anchors(self) -> SR430WavelengthCalTable:
        for label, anchors in (("grating1", self.grating1), ("grating2", self.grating2)):
            wls = [pair[0] for pair in anchors]
            if any(not math.isfinite(w) or w <= 0.0 for w in wls):
                raise ValueError(f"{label} anchor wavelengths must be finite positive")
            if any(left >= right for left, right in pairwise(wls)):
                raise ValueError(f"{label} anchor wavelengths must be strictly increasing")
            if any(not math.isfinite(pair[1]) for pair in anchors):
                raise ValueError(f"{label} correction values must be finite")
        return self

    def correction_nm(self, grating: Literal[1, 2], nominal_nm: float) -> tuple[float, bool]:
        """Return ``(offset_nm, is_extrapolated)`` using piecewise linear clamped lookup."""
        if grating not in (1, 2):
            raise ValueError(f"unsupported grating={grating!r}; expected 1 or 2")
        if not math.isfinite(nominal_nm) or nominal_nm <= 0.0:
            raise ValueError("nominal_nm must be finite and positive")
        anchors = self.grating1 if grating == 1 else self.grating2
        wls = np.asarray([p[0] for p in anchors], dtype=np.float64)
        offs = np.asarray([p[1] for p in anchors], dtype=np.float64)
        extrapolated = bool(nominal_nm < float(wls[0]) or nominal_nm > float(wls[-1]))
        val = float(np.interp(nominal_nm, wls, offs))
        return val, extrapolated


@dataclass(frozen=True)
class ScanMetaAuditResult:
    """Cross-consistency audit between an SR430 scan CSV and its ``spectro-meta/1`` sidecar."""

    consistent: bool
    mismatches: tuple[str, ...]
    provenance_warnings: tuple[str, ...]
    exit_slit_dial_mark: str
    exit_slit_um_calibrated: bool


def load_spectro_meta(meta_path: Path, *, expected_sha256: str | None = None) -> SpectroMetaV1:
    """Read and validate a SpectroConsole ``spectro-meta/1`` JSON sidecar."""
    raw_bytes, digest = read_verified_bytes(meta_path, expected_sha256)
    payload: Any = json.loads(raw_bytes.decode("utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError("spectro-meta file must be a JSON object")
    payload_with_sha = dict(payload)
    payload_with_sha["source_sha256"] = digest
    return SpectroMetaV1.model_validate(payload_with_sha)


def load_sr430_dark_baseline(
    csv_path: Path, *, expected_sha256: str | None = None
) -> SR430DarkBaseline:
    """Read a wavelength-dependent dark baseline CSV (``wavelength_nm,cps``)."""
    raw_bytes, digest = read_verified_bytes(csv_path, expected_sha256)
    lines = raw_bytes.decode("utf-8-sig").splitlines()
    comments = [line[1:].strip() for line in lines if line.startswith("#")]
    data_lines = [line for line in lines if line.strip() and not line.startswith("#")]
    reader = csv.reader(data_lines, strict=True)
    header = tuple(next(reader, ()))
    if header != ("wavelength_nm", "cps"):
        raise ValueError(f"expected dark baseline columns ('wavelength_nm', 'cps'), got {header!r}")

    wls: list[float] = []
    cps_vals: list[float] = []
    for row_num, row in enumerate(reader, start=1):
        if len(row) != 2:
            raise ValueError(f"dark baseline row {row_num}: expected 2 fields")
        wl_v = float(row[0])
        cps_v = float(row[1])
        if not (math.isfinite(wl_v) and wl_v > 0.0 and math.isfinite(cps_v) and cps_v >= 0.0):
            raise ValueError(f"dark baseline row {row_num}: invalid wavelength or cps")
        wls.append(wl_v)
        cps_vals.append(cps_v)
    if len(wls) < 2:
        raise ValueError("dark baseline must contain at least 2 wavelength rows")

    kv: dict[str, str] = {}
    for line in comments:
        for key, val in re.findall(r"(\w+)=([^\s]+)", line):
            if key not in kv:
                kv[key] = val

    grating_val: Literal[1, 2] | None = None
    if "grating" in kv:
        if kv["grating"] not in ("1", "2"):
            raise ValueError(f"unsupported dark baseline grating={kv['grating']!r}")
        grating_val = int(kv["grating"])  # type: ignore[assignment]
    tag = kv.get("tag")
    merged = bool((tag and "merged" in tag.lower()) or grating_val is None)
    hv_val = float(kv["hv"]) if "hv" in kv else None
    hv_ok = (kv["hv_ok"] == "1") if "hv_ok" in kv else None
    bwth = int(kv["BWTH"]) if "BWTH" in kv and kv["BWTH"].isdigit() else None
    win_raw = kv.get("window", "")
    win_s = float(win_raw.removesuffix("s")) if win_raw else None

    arr_c = np.asarray(cps_vals, dtype=np.float64)
    return SR430DarkBaseline(
        source_sha256=digest,
        tag=tag,
        recorded_grating=grating_val,
        merged_multi_grating=merged,
        hv_V=hv_val,
        hv_ok=hv_ok,
        bwth=bwth,
        window_s=win_s,
        wavelength_nm=tuple(wls),
        dark_cps=tuple(cps_vals),
        mean_cps=float(np.mean(arr_c)),
        min_cps=float(np.min(arr_c)),
        max_cps=float(np.max(arr_c)),
    )


def load_sr430_wavelength_cal_table(
    json_path: Path, *, expected_sha256: str | None = None
) -> SR430WavelengthCalTable:
    """Read and validate a ``波长标定.json`` grating wavelength offset table."""
    raw_bytes, digest = read_verified_bytes(json_path, expected_sha256)
    payload: Any = json.loads(raw_bytes.decode("utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError("wavelength calibration JSON must be an object")
    try:
        enabled = payload["enabled"]
        auto_update = payload["auto_update"]
        if not isinstance(enabled, bool) or not isinstance(auto_update, bool):
            raise ValueError("wavelength calibration 'enabled' and 'auto_update' must be booleans")
        g1_raw = payload["grating1"]
        g2_raw = payload["grating2"]
        if not isinstance(g1_raw, list) or not isinstance(g2_raw, list):
            raise ValueError("grating1 and grating2 must be lists of [wavelength_nm, offset_nm]")
        g1: list[tuple[float, float]] = []
        g2: list[tuple[float, float]] = []
        for label, src, dst in (("grating1", g1_raw, g1), ("grating2", g2_raw, g2)):
            for pair in src:
                if not isinstance(pair, list) or len(pair) != 2:
                    raise ValueError(f"{label} anchor entries must be 2-element lists")
                dst.append((float(pair[0]), float(pair[1])))
        return SR430WavelengthCalTable(
            source_sha256=digest,
            enabled=enabled,
            auto_update=auto_update,
            updated=str(payload["updated"]),
            note_slit=None if payload.get("note_slit") is None else str(payload["note_slit"]),
            grating1=tuple(g1),
            grating2=tuple(g2),
        )
    except (KeyError, TypeError) as exc:
        raise ValueError(f"invalid wavelength calibration JSON schema: {exc}") from exc


def cross_check_scan_and_meta(
    scan: SR430Scan,
    meta: SpectroMetaV1,
    *,
    csv_filename: str | None = None,
) -> ScanMetaAuditResult:
    """Verify consistency between an SR430 scan CSV and its paired ``spectro-meta/1`` sidecar."""
    mismatches: list[str] = []
    warnings: list[str] = []

    if csv_filename is not None and meta.data_file != csv_filename:
        mismatches.append(f"meta.data_file={meta.data_file!r} != {csv_filename!r}")
    if meta.conditions.grating_index != scan.recorded_grating:
        mismatches.append(
            f"grating mismatch: meta={meta.conditions.grating_index}, scan={scan.recorded_grating}"
        )
    if meta.software.nbins != scan.bin_count:
        mismatches.append(
            f"nbins mismatch: meta={meta.software.nbins}, scan={scan.bin_count}"
        )
    expected_window = scan.bin_count * scan.bin_width_s
    if not math.isclose(meta.software.rec_window_s, expected_window, rel_tol=1e-4, abs_tol=1e-6):
        mismatches.append(
            f"rec_window_s mismatch: meta={meta.software.rec_window_s}, "
            f"scan={expected_window:.6f}"
        )
    if meta.params.bg_mode != scan.background_mode:
        mismatches.append(
            f"bg_mode mismatch: meta={meta.params.bg_mode!r}, scan={scan.background_mode!r}"
        )
    if meta.params.grating_req != scan.grating_request:
        mismatches.append(
            f"grating_req mismatch: meta={meta.params.grating_req!r}, scan={scan.grating_request!r}"
        )
    if meta.params.segs or meta.params.gr_switch != 0.0:
        mismatches.append("meta reports multi-segment or grating-switching scan")
    if str(meta.software.bwth) != meta.conditions.bwth.strip():
        mismatches.append(
            f"meta internal bwth mismatch: software={meta.software.bwth}, "
            f"conditions={meta.conditions.bwth!r}"
        )
    first_nm = scan.points[0].setpoint_nm
    last_nm = scan.points[-1].setpoint_nm
    if abs(first_nm - meta.params.start) > 1e-3:
        mismatches.append(
            f"start wavelength mismatch: scan={first_nm:.4f} nm, meta={meta.params.start:.4f} nm"
        )
    if last_nm > meta.params.stop + 1e-3 or (meta.params.stop - last_nm) > meta.params.step + 1e-3:
        mismatches.append(
            f"stop wavelength mismatch: scan={last_nm:.4f} nm, meta={meta.params.stop:.4f} nm "
            f"(step={meta.params.step:.4f} nm)"
        )
    max_nrec = max(pt.acquired_windows for pt in scan.points)
    if max_nrec > meta.params.nrec:
        mismatches.append(
            f"acquired_windows exceeds meta.params.nrec: max_scan={max_nrec}, "
            f"meta={meta.params.nrec}"
        )

    # Non-fatal hardware provenance warnings (inform E4/E5 readiness).
    warnings.append(
        f"exit_slit_dial_mark_uncalibrated_um: dial_mark={meta.conditions.exit_slit!r} "
        "(micron width not readable via SDK; blocks absolute etendue)"
    )
    if meta.conditions.hv_mode.lower() == "local":
        warnings.append(
            f"hv_mode_local_manual_registration: hv={meta.conditions.hv} V "
            "(recorded manually from Local panel, not read online)"
        )
    if meta.conditions.trig_mode.upper() == "B":
        warnings.append(
            "trig_mode_B_no_physical_t0: Mode B lacks physical zero time for lifetime claims"
        )
    elif meta.conditions.trig_mode.upper() == "A":
        warnings.append(
            "trig_mode_A_jitter_uncalibrated: external TTL t=0 requires trigger delay/jitter cal"
        )
    warnings.append("chamber_pressure_Pa_absent_in_spectro_meta: must be bound separately")

    return ScanMetaAuditResult(
        consistent=len(mismatches) == 0,
        mismatches=tuple(mismatches),
        provenance_warnings=tuple(warnings),
        exit_slit_dial_mark=meta.conditions.exit_slit,
        exit_slit_um_calibrated=False,
    )


__all__ = [
    "SR430DarkBaseline",
    "SR430WavelengthCalTable",
    "ScanMetaAuditResult",
    "SpectroMetaConditions",
    "SpectroMetaConfig",
    "SpectroMetaInstrument",
    "SpectroMetaParams",
    "SpectroMetaSoftware",
    "SpectroMetaV1",
    "cross_check_scan_and_meta",
    "load_spectro_meta",
    "load_sr430_dark_baseline",
    "load_sr430_wavelength_cal_table",
]
