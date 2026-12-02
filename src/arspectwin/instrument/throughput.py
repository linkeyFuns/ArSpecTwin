"""Deterministic stage audit for the general spectrometer forward model."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike


def _nonnegative_finite(value: float, *, name: str) -> float:
    result = float(value)
    if not np.isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must be non-negative and finite")
    return result


def _ratio(numerator: float, denominator: float) -> float | None:
    if denominator == 0.0:
        return None
    return float(numerator / denominator)


@dataclass(frozen=True)
class SpectralThroughputAudit:
    """Integrated deterministic quantities at each spectrometer forward stage.

    Spectral integrals are in W m^-2 sr^-1. Counts are pre-saturation expectations. Ratios expose
    finite-grid, kernel-support, and detector-band effects but do not assign a physical cause.
    """

    source_spectral_integral_W_m2_sr: float
    response_weighted_spectral_integral_W_m2_sr: float
    broadened_spectral_integral_W_m2_sr: float
    detector_band_spectral_integral_W_m2_sr: float
    response_weighted_to_source_ratio: float | None
    ilsf_retained_fraction: float | None
    detector_band_retained_fraction: float | None
    expected_signal_counts_sum: float
    expected_dark_counts_sum: float
    expected_total_counts_sum: float

    def __post_init__(self) -> None:
        values = (
            self.source_spectral_integral_W_m2_sr,
            self.response_weighted_spectral_integral_W_m2_sr,
            self.broadened_spectral_integral_W_m2_sr,
            self.detector_band_spectral_integral_W_m2_sr,
            self.expected_signal_counts_sum,
            self.expected_dark_counts_sum,
            self.expected_total_counts_sum,
        )
        if any(not np.isfinite(value) or value < 0.0 for value in values):
            raise ValueError("spectral-throughput audit values must be non-negative and finite")
        ratios = (
            self.response_weighted_to_source_ratio,
            self.ilsf_retained_fraction,
            self.detector_band_retained_fraction,
        )
        if any(value is not None and (not np.isfinite(value) or value < 0.0) for value in ratios):
            raise ValueError("spectral-throughput audit ratios must be non-negative and finite")

    def manifest_record(self) -> dict[str, float | None]:
        return {
            "source_spectral_integral_W_m2_sr": self.source_spectral_integral_W_m2_sr,
            "response_weighted_spectral_integral_W_m2_sr": (
                self.response_weighted_spectral_integral_W_m2_sr
            ),
            "broadened_spectral_integral_W_m2_sr": self.broadened_spectral_integral_W_m2_sr,
            "detector_band_spectral_integral_W_m2_sr": (
                self.detector_band_spectral_integral_W_m2_sr
            ),
            "response_weighted_to_source_ratio": self.response_weighted_to_source_ratio,
            "ilsf_retained_fraction": self.ilsf_retained_fraction,
            "detector_band_retained_fraction": self.detector_band_retained_fraction,
            "expected_signal_counts_sum": self.expected_signal_counts_sum,
            "expected_dark_counts_sum": self.expected_dark_counts_sum,
            "expected_total_counts_sum": self.expected_total_counts_sum,
        }


def build_spectral_throughput_audit(
    wavelength_m: ArrayLike,
    source_spectral_density: ArrayLike,
    response_weighted_spectral_density: ArrayLike,
    broadened_spectral_density: ArrayLike,
    pixel_integrals: ArrayLike,
    *,
    exposure_s: float,
    conversion_counts_m2_sr_per_joule: float,
    dark_rate_counts_s: float,
) -> SpectralThroughputAudit:
    """Integrate deterministic stages without renormalizing or hiding lost spectral mass."""

    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    source = np.asarray(source_spectral_density, dtype=np.float64)
    weighted = np.asarray(response_weighted_spectral_density, dtype=np.float64)
    broadened = np.asarray(broadened_spectral_density, dtype=np.float64)
    pixels = np.asarray(pixel_integrals, dtype=np.float64)
    if (
        wavelength.ndim != 1
        or wavelength.size < 2
        or source.shape != wavelength.shape
        or weighted.shape != wavelength.shape
        or broadened.shape != wavelength.shape
        or pixels.ndim != 1
        or pixels.size < 1
    ):
        raise ValueError("spectral-throughput audit arrays have incompatible shapes")
    arrays = (wavelength, source, weighted, broadened, pixels)
    if any(not np.all(np.isfinite(value)) for value in arrays):
        raise ValueError("spectral-throughput audit arrays must be finite")
    if np.any(np.diff(wavelength) <= 0.0) or any(
        np.any(value < 0.0) for value in (source, weighted, broadened, pixels)
    ):
        raise ValueError("spectral-throughput coordinates and densities are invalid")
    exposure = _nonnegative_finite(exposure_s, name="exposure_s")
    conversion = _nonnegative_finite(
        conversion_counts_m2_sr_per_joule,
        name="conversion_counts_m2_sr_per_joule",
    )
    dark_rate = _nonnegative_finite(dark_rate_counts_s, name="dark_rate_counts_s")
    source_integral = float(np.trapezoid(source, wavelength))
    weighted_integral = float(np.trapezoid(weighted, wavelength))
    broadened_integral = float(np.trapezoid(broadened, wavelength))
    detector_integral = float(np.sum(pixels))
    signal_counts = detector_integral * exposure * conversion
    dark_counts = dark_rate * exposure * pixels.size
    return SpectralThroughputAudit(
        source_spectral_integral_W_m2_sr=source_integral,
        response_weighted_spectral_integral_W_m2_sr=weighted_integral,
        broadened_spectral_integral_W_m2_sr=broadened_integral,
        detector_band_spectral_integral_W_m2_sr=detector_integral,
        response_weighted_to_source_ratio=_ratio(weighted_integral, source_integral),
        ilsf_retained_fraction=_ratio(broadened_integral, weighted_integral),
        detector_band_retained_fraction=_ratio(detector_integral, broadened_integral),
        expected_signal_counts_sum=signal_counts,
        expected_dark_counts_sum=dark_counts,
        expected_total_counts_sum=signal_counts + dark_counts,
    )
