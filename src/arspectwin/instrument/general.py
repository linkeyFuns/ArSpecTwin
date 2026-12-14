"""Configurable array-spectrometer digital twin for broad OES studies.

The convenience builder defines geometry, not a measured calibration. Every parameter that affects
counts or resolution remains explicit and must be replaced by a calibration for experimental use.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.instrument.detector import DetectorObservation, apply_saturation, sample_detector
from arspectwin.instrument.ilsf_accuracy import support_for_pseudo_voigt_mass_limit
from arspectwin.instrument.throughput import (
    SpectralThroughputAudit,
    build_spectral_throughput_audit,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra import integrate_pixels

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
CurveOutOfBoundsPolicy = Literal["error", "constant_endpoint"]


def _finite_1d(value: ArrayLike, *, name: str) -> FloatArray:
    result = np.asarray(value, dtype=np.float64)
    if result.ndim != 1 or not np.all(np.isfinite(result)):
        raise ValueError(f"{name} must be a finite one-dimensional array")
    return result


def _trapezoid_weights(coordinate: FloatArray) -> FloatArray:
    weights = np.empty_like(coordinate)
    weights[0] = 0.5 * (coordinate[1] - coordinate[0])
    weights[-1] = 0.5 * (coordinate[-1] - coordinate[-2])
    weights[1:-1] = 0.5 * (coordinate[2:] - coordinate[:-2])
    return weights


def _interpolate_instrument_curve(
    wavelength_m: FloatArray,
    curve_wavelength_m: FloatArray,
    curve_value: FloatArray,
    *,
    curve_name: str,
    policy: CurveOutOfBoundsPolicy,
) -> FloatArray:
    scale = max(
        abs(float(wavelength_m[0])),
        abs(float(wavelength_m[-1])),
        abs(float(curve_wavelength_m[0])),
        abs(float(curve_wavelength_m[-1])),
    )
    coordinate_roundoff_m = 32.0 * np.finfo(np.float64).eps * scale
    outside = (
        wavelength_m[0] < curve_wavelength_m[0] - coordinate_roundoff_m
        or wavelength_m[-1] > curve_wavelength_m[-1] + coordinate_roundoff_m
    )
    if outside and policy == "error":
        raise ValueError(f"{curve_name} curve does not cover the source grid")
    return np.asarray(np.interp(wavelength_m, curve_wavelength_m, curve_value))


def variable_pseudo_voigt_ilsf(
    wavelength_m: ArrayLike,
    spectral_density: ArrayLike,
    fwhm_m: ArrayLike | float,
    lorentz_fraction: ArrayLike | float = 0.0,
    *,
    support_fwhm: float = 12.0,
    max_truncated_mass_fraction: float | None = None,
) -> FloatArray:
    """Apply a wavelength-dependent normalized pseudo-Voigt line-spread function.

    The LSF width and Lorentz fraction are defined at each source wavelength. Energy outside the
    supplied wavelength grid is intentionally lost rather than silently renormalized at an edge.
    An optional analytic mass limit expands the symmetric support without renormalizing tails;
    ``None`` preserves the fixed-support numerical ablation.
    """

    wavelength = _finite_1d(wavelength_m, name="wavelength_m")
    spectrum = _finite_1d(spectral_density, name="spectral_density")
    if wavelength.size < 3 or spectrum.shape != wavelength.shape:
        raise ValueError("spectrum must match a wavelength grid with at least three points")
    if np.any(np.diff(wavelength) <= 0.0):
        raise ValueError("wavelength grid must be strictly increasing")
    if np.any(spectrum < 0.0):
        raise ValueError("spectral density must be non-negative")
    try:
        widths = np.broadcast_to(np.asarray(fwhm_m, dtype=np.float64), wavelength.shape)
        fractions = np.broadcast_to(
            np.asarray(lorentz_fraction, dtype=np.float64), wavelength.shape
        )
    except ValueError as error:
        raise ValueError("ILSF parameters are not broadcast-compatible with wavelength") from error
    if not np.all(np.isfinite(widths)) or np.any(widths <= 0.0):
        raise ValueError("ILSF FWHM values must be positive and finite")
    if not np.all(np.isfinite(fractions)) or np.any((fractions < 0.0) | (fractions > 1.0)):
        raise ValueError("Lorentz fractions must lie between zero and one")
    if not np.isfinite(support_fwhm) or support_fwhm <= 0.0:
        raise ValueError("support_fwhm must be positive and finite")
    if max_truncated_mass_fraction is not None:
        if (
            not np.isfinite(max_truncated_mass_fraction)
            or not 0.0 < max_truncated_mass_fraction < 1.0
        ):
            raise ValueError("max truncated mass fraction must lie strictly between zero and one")
        support_fwhm = support_for_pseudo_voigt_mass_limit(
            support_fwhm,
            float(np.max(fractions)),
            max_truncated_mass_fraction,
        )

    weights = _trapezoid_weights(wavelength)
    result = np.zeros_like(spectrum)
    gaussian_factor = 2.0 * np.sqrt(2.0 * np.log(2.0))
    for source_index, source_density in enumerate(spectrum):
        if source_density == 0.0:
            continue
        width = widths[source_index]
        support = support_fwhm * width
        left = int(np.searchsorted(wavelength, wavelength[source_index] - support, side="left"))
        right = int(np.searchsorted(wavelength, wavelength[source_index] + support, side="right"))
        offset = wavelength[left:right] - wavelength[source_index]
        sigma = width / gaussian_factor
        gaussian = np.exp(-0.5 * (offset / sigma) ** 2) / (
            sigma * np.sqrt(2.0 * np.pi)
        )
        hwhm = 0.5 * width
        lorentzian = hwhm / (np.pi * (offset * offset + hwhm * hwhm))
        fraction = fractions[source_index]
        kernel = (1.0 - fraction) * gaussian + fraction * lorentzian
        result[left:right] += source_density * weights[source_index] * kernel
    return np.asarray(result, dtype=np.float64)


@dataclass(frozen=True)
class GeneralSpectrometerModel:
    """Configuration for a generic, one-dimensional array spectrometer."""

    model_id: str
    wavelength_medium: WavelengthMedium
    pixel_edges_m: FloatArray
    ilsf_wavelength_m: FloatArray
    ilsf_fwhm_m: FloatArray
    ilsf_lorentz_fraction: FloatArray
    response_wavelength_m: FloatArray
    response: FloatArray
    exposure_s: float
    conversion_counts_m2_sr_per_joule: float
    dark_rate_counts_s: float
    read_noise_std_counts: float
    full_well_counts: float
    adc_bits: int
    nonlinearity_curvature: float = 0.0
    bad_pixel_indices: tuple[int, ...] = ()
    curve_out_of_bounds_policy: CurveOutOfBoundsPolicy = "error"

    def __post_init__(self) -> None:
        edges = _finite_1d(self.pixel_edges_m, name="pixel_edges_m")
        ilsf_wavelength = _finite_1d(self.ilsf_wavelength_m, name="ilsf_wavelength_m")
        ilsf_fwhm = _finite_1d(self.ilsf_fwhm_m, name="ilsf_fwhm_m")
        ilsf_fraction = _finite_1d(
            self.ilsf_lorentz_fraction, name="ilsf_lorentz_fraction"
        )
        response_wavelength = _finite_1d(
            self.response_wavelength_m, name="response_wavelength_m"
        )
        response = _finite_1d(self.response, name="response")
        if not self.model_id:
            raise ValueError("model_id is required")
        object.__setattr__(self, "wavelength_medium", WavelengthMedium(self.wavelength_medium))
        if edges.size < 2 or np.any(np.diff(edges) <= 0.0):
            raise ValueError("pixel edges must be strictly increasing")
        if (
            ilsf_wavelength.size < 2
            or np.any(np.diff(ilsf_wavelength) <= 0.0)
            or ilsf_fwhm.shape != ilsf_wavelength.shape
            or ilsf_fraction.shape != ilsf_wavelength.shape
        ):
            raise ValueError("ILSF curves must share a strictly increasing wavelength grid")
        if np.any(ilsf_fwhm <= 0.0) or np.any((ilsf_fraction < 0.0) | (ilsf_fraction > 1.0)):
            raise ValueError("ILSF width or Lorentz fraction is outside its valid range")
        if (
            response_wavelength.size < 2
            or np.any(np.diff(response_wavelength) <= 0.0)
            or response.shape != response_wavelength.shape
            or np.any(response < 0.0)
        ):
            raise ValueError("response must be non-negative on an increasing wavelength grid")
        lower = edges[0]
        upper = edges[-1]
        if (
            ilsf_wavelength[0] > lower
            or ilsf_wavelength[-1] < upper
            or response_wavelength[0] > lower
            or response_wavelength[-1] < upper
        ):
            raise ValueError("ILSF and response curves must cover all pixel edges")
        positive_values = (
            self.exposure_s,
            self.conversion_counts_m2_sr_per_joule,
            self.full_well_counts,
        )
        if any(not np.isfinite(value) or value <= 0.0 for value in positive_values):
            raise ValueError("exposure, conversion, and full well must be positive and finite")
        nonnegative_values = (self.dark_rate_counts_s, self.read_noise_std_counts)
        if any(not np.isfinite(value) or value < 0.0 for value in nonnegative_values):
            raise ValueError("dark rate and read noise must be non-negative and finite")
        if self.adc_bits < 1 or self.adc_bits > 32:
            raise ValueError("adc_bits must be between 1 and 32")
        if not np.isfinite(self.nonlinearity_curvature) or abs(self.nonlinearity_curvature) >= 1.0:
            raise ValueError("nonlinearity curvature magnitude must be less than one")
        pixel_count = edges.size - 1
        if any(index < 0 or index >= pixel_count for index in self.bad_pixel_indices):
            raise ValueError("bad pixel index is outside the detector")
        if len(set(self.bad_pixel_indices)) != len(self.bad_pixel_indices):
            raise ValueError("bad pixel indices must be unique")
        if self.curve_out_of_bounds_policy not in {"error", "constant_endpoint"}:
            raise ValueError("curve out-of-bounds policy is unsupported")
        object.__setattr__(self, "pixel_edges_m", edges)
        object.__setattr__(self, "ilsf_wavelength_m", ilsf_wavelength)
        object.__setattr__(self, "ilsf_fwhm_m", ilsf_fwhm)
        object.__setattr__(self, "ilsf_lorentz_fraction", ilsf_fraction)
        object.__setattr__(self, "response_wavelength_m", response_wavelength)
        object.__setattr__(self, "response", response)

    @property
    def pixel_centers_m(self) -> FloatArray:
        return np.asarray(0.5 * (self.pixel_edges_m[:-1] + self.pixel_edges_m[1:]))


@dataclass(frozen=True)
class GeneralSpectrometerObservation:
    pixel_centers_m: FloatArray
    expected_linear_counts: FloatArray
    counts: FloatArray
    saturated_mask: BoolArray
    bad_pixel_mask: BoolArray
    cosmic_ray_mask: BoolArray
    spectral_throughput_audit: SpectralThroughputAudit


def build_generic_silicon_oes_model(
    *,
    exposure_s: float,
    conversion_counts_m2_sr_per_joule: float,
    ilsf_fwhm_m: float,
    dark_rate_counts_s: float,
    read_noise_std_counts: float,
    full_well_counts: float,
    wavelength_min_m: float = 200e-9,
    wavelength_max_m: float = 1100e-9,
    pixel_count: int = 2048,
    adc_bits: int = 16,
    wavelength_medium: WavelengthMedium = WavelengthMedium.AIR,
    nonlinearity_curvature: float = 0.0,
    bad_pixel_indices: tuple[int, ...] = (),
    curve_out_of_bounds_policy: CurveOutOfBoundsPolicy = "error",
) -> GeneralSpectrometerModel:
    """Build a flat-response geometry for simulation, not a measured instrument calibration."""

    if pixel_count < 2:
        raise ValueError("pixel_count must be at least two")
    if wavelength_min_m <= 0.0 or wavelength_max_m <= wavelength_min_m:
        raise ValueError("wavelength limits must be positive and increasing")
    edges = np.linspace(wavelength_min_m, wavelength_max_m, pixel_count + 1)
    curve_wavelength = np.array([wavelength_min_m, wavelength_max_m], dtype=np.float64)
    return GeneralSpectrometerModel(
        model_id="generic-silicon-oes-v1",
        wavelength_medium=wavelength_medium,
        pixel_edges_m=edges,
        ilsf_wavelength_m=curve_wavelength,
        ilsf_fwhm_m=np.array([ilsf_fwhm_m, ilsf_fwhm_m]),
        ilsf_lorentz_fraction=np.zeros(2, dtype=np.float64),
        response_wavelength_m=curve_wavelength,
        response=np.ones(2, dtype=np.float64),
        exposure_s=exposure_s,
        conversion_counts_m2_sr_per_joule=conversion_counts_m2_sr_per_joule,
        dark_rate_counts_s=dark_rate_counts_s,
        read_noise_std_counts=read_noise_std_counts,
        full_well_counts=full_well_counts,
        adc_bits=adc_bits,
        nonlinearity_curvature=nonlinearity_curvature,
        bad_pixel_indices=bad_pixel_indices,
        curve_out_of_bounds_policy=curve_out_of_bounds_policy,
    )


def _apply_nonlinearity(
    counts: FloatArray,
    full_well_counts: float,
    curvature: float,
) -> FloatArray:
    normalized = counts / full_well_counts
    result = counts + curvature * counts * (1.0 - normalized)
    return np.asarray(result, dtype=np.float64)


def _quantize(counts: FloatArray, full_well_counts: float, adc_bits: int) -> FloatArray:
    maximum_code = float(2**adc_bits - 1)
    code = np.rint(np.clip(counts / full_well_counts, 0.0, 1.0) * maximum_code)
    return np.asarray(code * full_well_counts / maximum_code, dtype=np.float64)


def digitize_array_counts(
    analog_counts: FloatArray, *, full_well_counts: float, adc_bits: int,
    nonlinearity_curvature: float,
) -> DetectorObservation:
    """Clip analog counts at full well, apply the transfer curve and map ADC codes to counts."""
    saturated = apply_saturation(np.maximum(analog_counts, 0.0), full_well_counts)
    nonlinear = _apply_nonlinearity(saturated.counts, full_well_counts, nonlinearity_curvature)
    return DetectorObservation(
        _quantize(nonlinear, full_well_counts, adc_bits), saturated.saturated_mask,
    )


def simulate_general_spectrometer(
    source_wavelength_m: ArrayLike,
    source_spectral_density: ArrayLike,
    model: GeneralSpectrometerModel,
    *,
    wavelength_medium: WavelengthMedium | str,
    rng: np.random.Generator | None = None,
    cosmic_ray_probability: float = 0.0,
    cosmic_ray_mean_counts: float = 0.0,
    max_ilsf_truncated_mass_fraction: float | None = None,
) -> GeneralSpectrometerObservation:
    """Propagate a source spectrum whose declared medium matches the instrument model."""

    if WavelengthMedium(wavelength_medium) is not model.wavelength_medium:
        raise ValueError("source spectrum and instrument wavelength media differ")

    wavelength = _finite_1d(source_wavelength_m, name="source_wavelength_m")
    source = _finite_1d(source_spectral_density, name="source_spectral_density")
    if wavelength.size < 3 or source.shape != wavelength.shape:
        raise ValueError("source spectrum must match a wavelength grid with at least three points")
    if np.any(np.diff(wavelength) <= 0.0) or np.any(source < 0.0):
        message = "source wavelength must increase and spectral density must be non-negative"
        raise ValueError(message)
    if wavelength[0] > model.pixel_edges_m[0] or wavelength[-1] < model.pixel_edges_m[-1]:
        raise ValueError("source spectrum does not cover all detector pixel edges")
    if cosmic_ray_probability < 0.0 or cosmic_ray_probability > 1.0:
        raise ValueError("cosmic ray probability must lie between zero and one")
    if cosmic_ray_mean_counts < 0.0 or not np.isfinite(cosmic_ray_mean_counts):
        raise ValueError("cosmic ray mean counts must be non-negative and finite")
    if cosmic_ray_probability > 0.0 and rng is None:
        raise ValueError("an explicit random generator is required for cosmic rays")

    response = _interpolate_instrument_curve(
        wavelength,
        model.response_wavelength_m,
        model.response,
        curve_name="response",
        policy=model.curve_out_of_bounds_policy,
    )
    fwhm = _interpolate_instrument_curve(
        wavelength,
        model.ilsf_wavelength_m,
        model.ilsf_fwhm_m,
        curve_name="ILSF FWHM",
        policy=model.curve_out_of_bounds_policy,
    )
    fraction = _interpolate_instrument_curve(
        wavelength,
        model.ilsf_wavelength_m,
        model.ilsf_lorentz_fraction,
        curve_name="ILSF Lorentz fraction",
        policy=model.curve_out_of_bounds_policy,
    )
    response_weighted_source = source * response
    broadened = variable_pseudo_voigt_ilsf(
        wavelength,
        response_weighted_source,
        fwhm,
        fraction,
        max_truncated_mass_fraction=max_ilsf_truncated_mass_fraction,
    )
    integrated = integrate_pixels(wavelength, broadened, model.pixel_edges_m)
    expected = (
        integrated * model.exposure_s * model.conversion_counts_m2_sr_per_joule
        + model.dark_rate_counts_s * model.exposure_s
    )
    throughput_audit = build_spectral_throughput_audit(
        wavelength,
        source,
        response_weighted_source,
        broadened,
        integrated,
        exposure_s=model.exposure_s,
        conversion_counts_m2_sr_per_joule=model.conversion_counts_m2_sr_per_joule,
        dark_rate_counts_s=model.dark_rate_counts_s,
    )
    sampled = (
        expected.copy()
        if rng is None
        else sample_detector(expected, model.read_noise_std_counts, rng)
    )
    cosmic_mask = np.zeros(sampled.shape, dtype=np.bool_)
    if cosmic_ray_probability > 0.0:
        assert rng is not None
        cosmic_mask = rng.random(sampled.shape) < cosmic_ray_probability
        if cosmic_ray_mean_counts > 0.0:
            sampled[cosmic_mask] += rng.exponential(
                cosmic_ray_mean_counts,
                size=int(np.count_nonzero(cosmic_mask)),
            )
    digitized = digitize_array_counts(
        sampled, full_well_counts=model.full_well_counts, adc_bits=model.adc_bits,
        nonlinearity_curvature=model.nonlinearity_curvature,
    )
    counts = digitized.counts
    bad_mask = np.zeros(counts.shape, dtype=np.bool_)
    if model.bad_pixel_indices:
        bad_mask[np.asarray(model.bad_pixel_indices, dtype=np.int64)] = True
        counts[bad_mask] = 0.0
    return GeneralSpectrometerObservation(
        pixel_centers_m=model.pixel_centers_m,
        expected_linear_counts=np.asarray(expected, dtype=np.float64),
        counts=counts,
        saturated_mask=digitized.saturated_mask,
        bad_pixel_mask=bad_mask,
        cosmic_ray_mask=cosmic_mask,
        spectral_throughput_audit=throughput_audit,
    )
