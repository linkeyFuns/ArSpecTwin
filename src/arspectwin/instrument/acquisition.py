"""Generic scan-acquisition contracts and synthetic replay.

The replay is a software model: a sampled source spectrum is probed at each scan centre,
passed through the existing general spectrometer simulator, and distributed over trigger,
time-bin and repeat axes. It is not a monochromator, PMT or counter calibration.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    simulate_general_spectrometer,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.contract_v2 import SpectrumV2
from arspectwin.spectra.coordinates import SpectralDensityUnit, convert_spectral_density

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


class ScanAcquisitionBlockedError(RuntimeError):
    def __init__(self, reason_code: str, message: str) -> None:
        self.reason_code = reason_code
        super().__init__(f"{reason_code}: {message}")


@dataclass(frozen=True)
class ScanAxis:
    center_wavelengths_m: FloatArray
    wavelength_medium: WavelengthMedium

    def __post_init__(self) -> None:
        centers = np.asarray(self.center_wavelengths_m, dtype=np.float64)
        if centers.ndim != 1 or centers.size < 1:
            raise ValueError("scan centers must be a non-empty 1-D array")
        if not np.all(np.isfinite(centers)) or np.any(centers <= 0.0):
            raise ValueError("scan centers must be finite and positive")
        if np.any(np.diff(centers) <= 0.0):
            raise ValueError("scan centers must be strictly increasing")
        object.__setattr__(self, "center_wavelengths_m", centers)
        object.__setattr__(self, "wavelength_medium", WavelengthMedium(self.wavelength_medium))


@dataclass(frozen=True)
class TimeBinSpec:
    bin_width_s: float
    bin_count: int
    time_zero_s: float = 0.0

    def __post_init__(self) -> None:
        if not np.isfinite(self.bin_width_s) or self.bin_width_s <= 0.0:
            raise ValueError("time-bin width must be positive and finite")
        if self.bin_count < 1:
            raise ValueError("time-bin count must be at least one")
        if not np.isfinite(self.time_zero_s):
            raise ValueError("time zero must be finite")


@dataclass(frozen=True)
class RepeatAccumulation:
    repeat_count: int
    mode: Literal["sum", "mean"] = "sum"

    def __post_init__(self) -> None:
        if self.repeat_count < 1:
            raise ValueError("repeat count must be at least one")
        if self.mode not in {"sum", "mean"}:
            raise ValueError("repeat accumulation mode must be sum or mean")


@dataclass(frozen=True)
class ScanCalibrationIdentity:
    monochromator_id: str
    pmt_id: str
    counter_id: str
    calibration_file_sha256: str

    def __post_init__(self) -> None:
        if not all(
            value.strip()
            for value in (self.monochromator_id, self.pmt_id, self.counter_id)
        ):
            raise ValueError("monochromator, PMT and counter identities are required")
        if not self.calibration_file_sha256.startswith("sha256:") or len(
            self.calibration_file_sha256
        ) != 71:
            raise ValueError("calibration_file_sha256 must use sha256:<64 lowercase hex>")


@dataclass(frozen=True)
class ScanAcquisitionSpec:
    scan_id: str
    axis: ScanAxis
    time_bins: TimeBinSpec
    trigger_count: int
    trigger_interval_s: float
    repeats: RepeatAccumulation
    synthetic_test_only: bool = False

    def __post_init__(self) -> None:
        if not self.scan_id.strip():
            raise ValueError("scan_id is required")
        if not isinstance(self.axis, ScanAxis) or not isinstance(self.time_bins, TimeBinSpec):
            raise TypeError("axis and time_bins must be explicit scan contracts")
        if not isinstance(self.repeats, RepeatAccumulation):
            raise TypeError("repeats must be an explicit RepeatAccumulation")
        if self.trigger_count < 1:
            raise ValueError("trigger count must be at least one")
        if not np.isfinite(self.trigger_interval_s) or self.trigger_interval_s <= 0.0:
            raise ValueError("trigger interval must be positive and finite")


@dataclass(frozen=True)
class ScanAcquisition:
    spec: ScanAcquisitionSpec
    counts: IntArray
    expected_counts: FloatArray
    accumulated_counts: FloatArray

    def __post_init__(self) -> None:
        expected_shape = (
            self.spec.repeats.repeat_count,
            self.spec.trigger_count,
            self.spec.time_bins.bin_count,
            self.spec.axis.center_wavelengths_m.size,
        )
        if self.counts.shape != expected_shape or self.expected_counts.shape != expected_shape:
            raise ValueError("scan counts and expectations do not match the acquisition spec")
        if not np.all(np.isfinite(self.counts)):
            raise ValueError("scan counts must be finite")
        if not np.issubdtype(self.counts.dtype, np.integer):
            raise ValueError("raw scan counts must have an integer dtype")
        if np.any(self.counts < 0):
            raise ValueError("scan counts must be non-negative")
        if not np.all(np.isfinite(self.expected_counts)) or np.any(self.expected_counts < 0.0):
            raise ValueError("scan expectations must be finite and non-negative")
        if self.accumulated_counts.shape != expected_shape[1:]:
            raise ValueError("accumulated scan counts have an invalid shape")
        if not np.all(np.isfinite(self.accumulated_counts)):
            raise ValueError("accumulated scan counts must be finite")
        expected_accumulated = (
            np.sum(self.counts, axis=0, dtype=np.float64)
            if self.spec.repeats.mode == "sum"
            else np.mean(self.counts, axis=0, dtype=np.float64)
        )
        if not np.array_equal(self.accumulated_counts, expected_accumulated):
            raise ValueError(
                f"accumulated scan counts do not match declared {self.spec.repeats.mode}"
            )

    @property
    def center_wavelengths_m(self) -> FloatArray:
        return self.spec.axis.center_wavelengths_m

    @property
    def wavelength_medium(self) -> WavelengthMedium:
        return self.spec.axis.wavelength_medium

    @property
    def time_bins_s(self) -> FloatArray:
        return self.spec.time_bins.time_zero_s + (
            np.arange(self.spec.time_bins.bin_count, dtype=np.float64) + 0.5
        ) * self.spec.time_bins.bin_width_s

    @property
    def trigger_times_s(self) -> FloatArray:
        return self.spec.time_bins.time_zero_s + np.arange(
            self.spec.trigger_count, dtype=np.float64
        ) * self.spec.trigger_interval_s

    @property
    def synthetic_test_only(self) -> bool:
        return self.spec.synthetic_test_only


def validate_scan_request(
    spec: ScanAcquisitionSpec,
    calibration: ScanCalibrationIdentity | None = None,
) -> str:
    """Allow synthetic replay only; real hardware requires separate authorization."""

    if spec.synthetic_test_only:
        return "synthetic_test_only"
    if calibration is None:
        raise ScanAcquisitionBlockedError(
            "scan_calibration_missing",
            "real scans require monochromator, PMT, counter and calibration identities",
        )
    raise ScanAcquisitionBlockedError(
        "scan_real_hardware_not_authorized",
        "this software-only release does not authorize real hardware acquisition",
    )


def synthesize_scan_acquisition(
    spectrum: SpectrumV2,
    model: GeneralSpectrometerModel,
    spec: ScanAcquisitionSpec,
    *,
    rng: np.random.Generator | None = None,
) -> ScanAcquisition:
    """Replay a synthetic scan through the existing general spectrometer simulator."""

    validate_scan_request(spec)
    if spectrum.grid.wavelength_medium is not spec.axis.wavelength_medium:
        raise ValueError("spectrum and scan wavelength media differ")
    if model.wavelength_medium is not spec.axis.wavelength_medium:
        raise ValueError("instrument and scan wavelength media differ")
    centers = spec.axis.center_wavelengths_m
    if centers[0] < spectrum.wavelength_m[0] or centers[-1] > spectrum.wavelength_m[-1]:
        raise ValueError("scan centers must lie inside the source spectrum grid")
    _, density_per_m = convert_spectral_density(
        spectrum.wavelength_m,
        spectrum.spectral_density,
        wavelength_medium=spectrum.grid.wavelength_medium,
        source=spectrum.grid.spectral_density_unit,
        target=SpectralDensityUnit.PER_METRE,
    )
    generator = np.random.default_rng(0) if rng is None else rng
    grid_spacing = float(spectrum.wavelength_m[1] - spectrum.wavelength_m[0])
    center_step = float(np.min(np.diff(centers))) if centers.size > 1 else 0.2e-9
    probe_sigma = min(0.05e-9, max(0.25 * center_step, 2.0 * grid_spacing))

    expected_by_center = np.empty(centers.size, dtype=np.float64)
    for index, center in enumerate(centers):
        amplitude = float(np.interp(center, spectrum.wavelength_m, density_per_m))
        probe = amplitude * np.exp(
            -0.5 * ((spectrum.wavelength_m - center) / probe_sigma) ** 2
        ) / (probe_sigma * np.sqrt(2.0 * np.pi))
        observation = simulate_general_spectrometer(
            spectrum.wavelength_m,
            probe,
            model,
            rng=generator,
            wavelength_medium=model.wavelength_medium,
        )
        expected_by_center[index] = observation.spectral_throughput_audit.expected_signal_counts_sum

    per_bin = expected_by_center / spec.time_bins.bin_count
    expected = np.broadcast_to(
        per_bin,
        (
            spec.repeats.repeat_count,
            spec.trigger_count,
            spec.time_bins.bin_count,
            centers.size,
        ),
    ).copy()
    counts = np.asarray(generator.poisson(expected), dtype=np.int64)
    if spec.repeats.mode == "sum":
        accumulated = np.sum(counts, axis=0, dtype=np.float64)
    else:
        accumulated = np.mean(counts, axis=0, dtype=np.float64)
    return ScanAcquisition(
        spec=spec,
        counts=counts,
        expected_counts=expected,
        accumulated_counts=accumulated,
    )
