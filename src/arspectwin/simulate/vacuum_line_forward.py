"""Optically thin vacuum line profiles through a configured array spectrometer."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.special import ndtr

from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    GeneralSpectrometerObservation,
    simulate_general_spectrometer,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.broadband_forward import (
    build_broadband_source_grid,
    validate_vacuum_forward_workload,
)
from arspectwin.spectra.broadening import thermal_doppler_sigma_m
from arspectwin.spectra.lines import intrinsic_spectrum

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class VacuumLineForwardResult:
    wavelength_m: FloatArray
    spectral_density_W_m2_sr_m: FloatArray
    analytic_in_band_radiance_W_m2_sr: float
    source_quadrature_relative_error: float | None
    detector: GeneralSpectrometerObservation


def predict_vacuum_line_spectrum(
    line_centres_m: FloatArray,
    line_radiance_W_m2_sr: FloatArray,
    *,
    gas_temperature_K: float,
    instrument: GeneralSpectrometerModel,
    enforce_work_budget: bool = False,
) -> VacuumLineForwardResult:
    """Broaden in-band vacuum line centres thermally and predict deterministic array counts.

    Input centres must already be in vacuum metres. The source grid ends at the detector
    boundaries. Thermal wings outside those boundaries are lost, without renormalization.
    """
    if instrument.wavelength_medium is not WavelengthMedium.VACUUM:
        raise ValueError("a vacuum-medium spectrometer is required for vacuum line synthesis")
    if not math.isfinite(gas_temperature_K) or gas_temperature_K <= 0:
        raise ValueError("gas temperature must be positive and finite")
    lower_m, upper_m = map(float, instrument.pixel_edges_m[[0, -1]])
    if (
        line_centres_m.ndim != 1
        or not line_centres_m.size
        or not np.all(np.isfinite(line_centres_m))
        or np.any(line_centres_m < lower_m)
        or np.any(line_centres_m > upper_m)
    ):
        raise ValueError("at least one finite vacuum line centre within the instrument is required")
    if (
        line_radiance_W_m2_sr.shape != line_centres_m.shape
        or not np.all(np.isfinite(line_radiance_W_m2_sr))
        or np.any(line_radiance_W_m2_sr < 0.0)
    ):
        raise ValueError("line radiances must be finite, non-negative and match the line centres")

    if enforce_work_budget and line_centres_m.size > 1500:
        raise ValueError("vacuum forward exceeds the 1500 line grid budget")
    sigma_m = thermal_doppler_sigma_m(line_centres_m, gas_temperature_K)
    gamma_m = np.zeros_like(sigma_m)
    min_fwhm_m = float(np.min(instrument.ilsf_fwhm_m))
    wavelength_m = build_broadband_source_grid(
        lower_m, upper_m, line_centres_m, sigma_m, gamma_m,
        min_ilsf_fwhm_m=min_fwhm_m, gaussian_core_samples=129,
        minimum_spacing_m=0.0,
    )
    # The shared grid builder caps the background. Check its nominal ILSF sampling after capping.
    if np.max(np.diff(wavelength_m)) > min_fwhm_m / 6 + 32 * np.finfo(np.float64).eps * upper_m:
        raise ValueError("the vacuum instrument band is too wide to resolve its ILSF on one grid")
    if enforce_work_budget:
        validate_vacuum_forward_workload(wavelength_m, line_centres_m.size, instrument)
    spectral_density = intrinsic_spectrum(
        wavelength_m, line_centres_m, line_radiance_W_m2_sr, sigma_m, gamma_m,
    )
    captured = ndtr((upper_m - line_centres_m) / sigma_m) - ndtr(
        (lower_m - line_centres_m) / sigma_m
    )
    analytic_radiance = float(np.dot(line_radiance_W_m2_sr, captured))
    sampled_radiance = float(np.trapezoid(spectral_density, wavelength_m))
    quadrature_error = (
        abs(sampled_radiance - analytic_radiance) / analytic_radiance
        if analytic_radiance > 0 else None
    )
    if quadrature_error is not None and quadrature_error > 1.0e-3:
        raise ValueError(
            "vacuum source quadrature did not resolve the in-band line radiance "
            f"(relative error {quadrature_error:.6g} exceeds 0.001)"
        )
    detector = simulate_general_spectrometer(
        wavelength_m, spectral_density, instrument, wavelength_medium=WavelengthMedium.VACUUM,
        max_ilsf_truncated_mass_fraction=1e-3,
    )
    return VacuumLineForwardResult(
        wavelength_m, spectral_density, analytic_radiance, quadrature_error, detector,
    )
