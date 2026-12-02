"""End-to-end M1 synthetic spectrum used as a reference before reduced CR integration."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.instrument import (
    DetectorObservation,
    apply_response,
    apply_saturation,
    expected_counts,
    gaussian_ilsf,
    sample_detector,
)
from arspectwin.spectra import boltzmann_population, intrinsic_spectrum, line_radiance

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class M1SimulationResult:
    upper_relative_population: FloatArray
    integrated_line_radiance: FloatArray
    intrinsic_spectral_density: FloatArray
    detector_spectral_density: FloatArray
    expected_counts: FloatArray
    observation: DetectorObservation


def simulate_m1_observation(
    *,
    wavelength_m: ArrayLike,
    line_centers_m: ArrayLike,
    upper_energy_eV: ArrayLike,
    upper_degeneracy: ArrayLike,
    einstein_a_s: ArrayLike,
    total_upper_column_density_m2: float,
    excitation_temperature_eV: float,
    gaussian_sigma_m: ArrayLike,
    lorentz_hwhm_m: ArrayLike,
    ilsf_sigma_m: float,
    response_wavelength_m: ArrayLike,
    response: ArrayLike,
    exposure_s: float,
    conversion_counts_m2_sr_per_joule: float,
    dark_rate_counts_s: ArrayLike | float,
    read_noise_std_counts: float,
    full_well_counts: float,
    rng: np.random.Generator | None = None,
) -> M1SimulationResult:
    """Generate an M1 spectrum through the complete deterministic/stochastic instrument chain.

    Relative populations are normalized only over the supplied effective upper-level set. This is
    an M1 baseline and must not be interpreted as an electron-temperature calculation.
    """

    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    centers = np.asarray(line_centers_m, dtype=np.float64)
    a_values = np.asarray(einstein_a_s, dtype=np.float64)
    if wavelength.ndim != 1 or wavelength.size < 3 or np.any(np.diff(wavelength) <= 0.0):
        raise ValueError("wavelength grid must be strictly increasing with at least three points")
    if total_upper_column_density_m2 < 0.0 or not np.isfinite(total_upper_column_density_m2):
        raise ValueError("total upper column density must be non-negative and finite")
    if centers.shape != a_values.shape:
        raise ValueError("line centers and Einstein A arrays must match")

    population = boltzmann_population(
        upper_energy_eV,
        upper_degeneracy,
        excitation_temperature_eV,
    )
    if population.shape != centers.shape:
        raise ValueError("upper-level arrays must match the line arrays in the M1 reference model")
    radiance = line_radiance(
        population * total_upper_column_density_m2,
        a_values,
        centers,
    )
    intrinsic = intrinsic_spectrum(
        wavelength,
        centers,
        radiance,
        gaussian_sigma_m,
        lorentz_hwhm_m,
    )
    broadened = gaussian_ilsf(wavelength, intrinsic, ilsf_sigma_m)
    detector_density = apply_response(
        wavelength,
        broadened,
        response_wavelength_m,
        response,
    )
    pixel_width = np.gradient(wavelength)
    mean_counts = expected_counts(
        detector_density,
        pixel_width,
        exposure_s,
        conversion_counts_m2_sr_per_joule,
        dark_rate_counts_s,
    )
    sampled = (
        mean_counts.copy()
        if rng is None
        else sample_detector(mean_counts, read_noise_std_counts, rng)
    )
    observation = apply_saturation(sampled, full_well_counts)
    return M1SimulationResult(
        upper_relative_population=population,
        integrated_line_radiance=radiance,
        intrinsic_spectral_density=intrinsic,
        detector_spectral_density=detector_density,
        expected_counts=mean_counts,
        observation=observation,
    )
