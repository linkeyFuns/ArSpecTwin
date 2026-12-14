"""Stationary synthetic SR430 count prediction in the linear counting regime."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError, ScanAxis, TimeBinSpec
from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.coordinates import (
    convert_wavelength_medium,
    energy_radiance_to_photon_radiance,
)

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
_MAX_PREVIEW_PANELS = 20_000_000


class RectangularPreviewBudgetExceeded(ValueError):
    """The full preview would exceed the spectral integration budget."""


@dataclass(frozen=True, kw_only=True)
class SR430Configuration:
    """Device chain and optical settings of the synthetic scan."""

    instrument_id: str
    grating: Literal[1, 2]
    entrance_slit_m: float
    exit_slit_m: float
    counting_settings_id: str

    def __post_init__(self) -> None:
        if not self.instrument_id.strip() or not self.counting_settings_id.strip():
            raise ValueError("SR430 instrument and counting settings IDs are required")
        if self.grating not in (1, 2) or any(
            not isfinite(width) or width <= 0.0
            for width in (self.entrance_slit_m, self.exit_slit_m)
        ):
            raise ValueError("SR430 grating and positive slit widths are required")


@dataclass(frozen=True, kw_only=True)
class SR430SyntheticCalibration:
    """Synthetic top-hat passband, PMT response, accepted count rate and dark rate.

    Collection étendue has units m² sr. Transmission and PMT response are
    dimensionless. The max incident count rate includes dark counts.
    """

    configuration: SR430Configuration
    response_axis: ScanAxis
    quantum_efficiency: tuple[float, ...]
    collection_etendue_m2_sr: float
    monochromator_passband_m: float
    monochromator_transmission: float
    wavelength_offset_m: float
    dark_rate_counts_s: float
    maximum_linear_rate_counts_s: float

    def __post_init__(self) -> None:
        axis = ScanAxis(
            self.response_axis.center_wavelengths_m.copy(), self.response_axis.wavelength_medium
        )
        axis.center_wavelengths_m.setflags(write=False)
        efficiency = tuple(self.quantum_efficiency)
        if axis.center_wavelengths_m.size < 2 or len(efficiency) != (
            axis.center_wavelengths_m.size
        ):
            raise ValueError("SR430 PMT response must align with at least two wavelengths")
        if any(not 0.0 <= value <= 1.0 for value in (
            *efficiency, self.monochromator_transmission,
        )):
            raise ValueError("SR430 transmission and quantum efficiency must lie in [0, 1]")
        if any(not isfinite(value) or value <= 0 for value in (
            self.collection_etendue_m2_sr, self.monochromator_passband_m,
            self.maximum_linear_rate_counts_s,
        )):
            raise ValueError("SR430 étendue, passband and linear rate limit must be positive")
        if not isfinite(self.wavelength_offset_m):
            raise ValueError("SR430 wavelength offset must be finite")
        if not isfinite(self.dark_rate_counts_s) or self.dark_rate_counts_s < 0:
            raise ValueError("SR430 dark rate must be finite and nonnegative")
        object.__setattr__(self, "response_axis", axis)
        object.__setattr__(self, "quantum_efficiency", efficiency)


@dataclass(frozen=True)
class SR430CountExpectation:
    """Stationary linear count model, with separate expectation and sample."""

    live_time_s: FloatArray
    signal_rate_counts_s: FloatArray
    expected_counts_per_bin: FloatArray
    expected_raw_counts: FloatArray
    sampled_raw_counts: IntArray | None
    evidence: Literal["synthetic_test_only"] = "synthetic_test_only"

    @property
    def conditional_poisson_variance_counts2(self) -> FloatArray:
        """Shot variance conditional on fixed, linear model rates and timing."""
        return self.expected_raw_counts


def integrate_rectangular_passbands(
    source: FloatArray,
    radiance: FloatArray,
    centers: FloatArray,
    width_m: float,
    *,
    medium: WavelengthMedium,
    response: FloatArray,
    efficiency: tuple[float, ...],
    photon_weighted: bool,
    clip_coordinate_roundoff: bool,
    preview_zero_outside_source: bool = False,
) -> FloatArray:
    """Integrate linear tabulated radiance and response over full rectangular windows.

    Coordinates are metres in ``medium``. A photon-weighted result has units
    photons/(s m² sr). Otherwise the result is energy radiance in W/(m² sr).
    Inputs are increasing axes, and the response is dimensionless on its axis.
    The unweighted preview may show partial windows at the stored source edges.
    """
    half_width = width_m / 2.0
    lower, upper = centers - half_width, centers + half_width
    coverage_lo = max(source[0], response[0])
    coverage_hi = min(source[-1], response[-1])
    tolerance = (
        32 * np.finfo(np.float64).eps * max(coverage_lo, coverage_hi)
        if clip_coordinate_roundoff else 0.0
    )
    if preview_zero_outside_source:
        if photon_weighted or not np.all(np.asarray(efficiency) == 1.0):
            raise ValueError("truncated passband preview requires a flat unit response")
    elif lower[0] < coverage_lo - tolerance or upper[-1] > coverage_hi + tolerance:
        raise ValueError("SR430 passband lies outside the source or calibration domain")
    if clip_coordinate_roundoff or preview_zero_outside_source:
        lower = np.maximum(lower, coverage_lo)
        upper = np.minimum(upper, coverage_hi)

    integrals = np.empty(centers.size, dtype=np.float64)
    source_start = np.searchsorted(source, lower, side="right")
    source_end = np.searchsorted(source, upper, side="left")
    response_start = np.searchsorted(response, lower, side="right")
    response_end = np.searchsorted(response, upper, side="left")
    if preview_zero_outside_source and int(np.sum(source_end - source_start + 1)) > (
        _MAX_PREVIEW_PANELS
    ):
        raise RectangularPreviewBudgetExceeded(
            "rectangular passband preview exceeds its integration workload budget"
        )
    for index, (lo, hi) in enumerate(zip(lower, upper, strict=True)):
        if lo >= hi:
            raise ValueError("SR430 passband is below coordinate precision")
        grid = np.unique(np.concatenate((
            [lo, hi], source[source_start[index]:source_end[index]],
            response[response_start[index]:response_end[index]],
        )))
        half_steps = np.diff(grid) / 2.0
        middle = grid[:-1] + half_steps
        offset = half_steps / np.sqrt(3.0)
        nodes = np.concatenate((middle - offset, middle + offset))
        values = np.interp(nodes, source, radiance)
        if photon_weighted:
            vacuum = convert_wavelength_medium(nodes, source=medium, target=WavelengthMedium.VACUUM)
            values = energy_radiance_to_photon_radiance(vacuum, values)
        weights = np.interp(nodes, response, efficiency)
        integrals[index] = np.dot(np.tile(half_steps, 2), values * weights)
    return integrals


def predict_synthetic_sr430_counts(
    *,
    source_axis: ScanAxis,
    spectral_radiance_W_m2_sr_m: ArrayLike,
    setpoints: ScanAxis,
    time_bins: TimeBinSpec,
    acquired_windows: tuple[int, ...],
    configuration: SR430Configuration,
    calibration: SR430SyntheticCalibration | None,
    synthetic_test_only: bool,
    rng: np.random.Generator | None = None,
    clip_coordinate_roundoff: bool = False,
) -> SR430CountExpectation:
    """Integrate passed photon radiance and predict raw gate counts.

    Input radiance is per metre of its stated wavelength axis. The stationary
    model integrates the response inside a rectangular passband. It refuses
    a rate outside the declared linear domain instead of modeling dead time.
    A caller supplying an RNG obtains independent Poisson totals in that domain.
    With coordinate roundoff clipping enabled, endpoints within numerical precision
    of the valid domain are snapped inward before interpolation.
    """
    if not synthetic_test_only or calibration is None:
        raise ScanAcquisitionBlockedError(
            "sr430_calibration_required",
            "the synthetic SR430 path requires a synthetic request and calibration",
        )
    if configuration != calibration.configuration:
        raise ValueError("SR430 acquisition and calibration configuration differ")
    medium = setpoints.wavelength_medium
    if medium not in (WavelengthMedium.AIR, WavelengthMedium.VACUUM) or (
        source_axis.wavelength_medium != medium
        or calibration.response_axis.wavelength_medium != medium
    ):
        raise ValueError("SR430 source, scan and calibration wavelength media differ")
    if len(acquired_windows) != setpoints.center_wavelengths_m.size or any(
        type(value) is not int or value <= 0 for value in acquired_windows
    ):
        raise ValueError("SR430 requires one positive integer window count per setpoint")
    if type(time_bins.bin_count) is not int:
        raise ValueError("SR430 bin count must be an integer")
    source = source_axis.center_wavelengths_m
    radiance = np.asarray(spectral_radiance_W_m2_sr_m, dtype=np.float64)
    if radiance.shape != source.shape or not np.all(np.isfinite(radiance)) or np.any(radiance < 0):
        raise ValueError("SR430 spectral radiance must align with its axis, finite and nonnegative")
    centers = setpoints.center_wavelengths_m + calibration.wavelength_offset_m
    scale = calibration.collection_etendue_m2_sr * calibration.monochromator_transmission
    rates = scale * integrate_rectangular_passbands(
        source, radiance, centers, calibration.monochromator_passband_m,
        medium=medium, response=calibration.response_axis.center_wavelengths_m,
        efficiency=calibration.quantum_efficiency, photon_weighted=True,
        clip_coordinate_roundoff=clip_coordinate_roundoff,
    )
    total_rates = rates + calibration.dark_rate_counts_s
    if not np.all(np.isfinite(total_rates)) or np.any(
        total_rates > calibration.maximum_linear_rate_counts_s
    ):
        raise ValueError("SR430 counting rate exceeds the declared linear domain")
    live_time_s = np.asarray(acquired_windows, dtype=np.float64) * (
        time_bins.bin_count * time_bins.bin_width_s
    )
    expected = live_time_s * total_rates
    if not np.all(np.isfinite(live_time_s)) or not np.all(np.isfinite(expected)):
        raise ValueError("SR430 live time and expected counts must be finite")
    sampled = None if rng is None else np.asarray(rng.poisson(expected), dtype=np.int64)
    return SR430CountExpectation(
        live_time_s=live_time_s,
        signal_rate_counts_s=rates,
        expected_counts_per_bin=total_rates * time_bins.bin_width_s,
        expected_raw_counts=expected,
        sampled_raw_counts=sampled,
    )
