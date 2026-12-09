"""Versioned, source-bound forward pipeline: intrinsic spectrum -> tau -> instrument."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    GeneralSpectrometerObservation,
    simulate_general_spectrometer,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.contract_v2 import SpectrumV2
from arspectwin.spectra.coordinates import (
    SpectralDensityUnit,
    convert_spectral_density,
    integrate_spectral_density,
)
from arspectwin.spectra.tau import OpticalDepth, TauBlockedError, validate_optical_depth_binding
from arspectwin.spectra.transfer import propagate_uniform_slab_on_grid

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class ForwardConservationAudit:
    source_integral_W_m2_sr: float
    emergent_integral_W_m2_sr: float
    transfer_retained_fraction: float | None
    expected_signal_counts_sum: float | None
    expected_total_counts_sum: float | None
    count_balance_relative_error: float | None


@dataclass(frozen=True)
class ForwardResult:
    wavelength_m: FloatArray
    wavelength_medium: WavelengthMedium
    emergent_spectral_radiance: FloatArray
    optical_depth: FloatArray
    instrument_observation: GeneralSpectrometerObservation | None
    conservation: ForwardConservationAudit
    synthetic_test_only: bool


def _ratio(numerator: float, denominator: float) -> float | None:
    return float(numerator / denominator) if denominator else None


def forward_spectrum(
    spectrum: SpectrumV2,
    tau: OpticalDepth | None,
    *,
    instrument_model: GeneralSpectrometerModel | None = None,
    incident_spectral_radiance: ArrayLike | float = 0.0,
    rng: np.random.Generator | None = None,
    count_balance_tolerance: float = 1e-12,
) -> ForwardResult:
    """Run the explicit forward pipeline without changing the thin-optics default."""

    if tau is None:
        raise TauBlockedError("tau_missing", "optical depth is required; missing tau is not zero")
    if not isinstance(tau, OpticalDepth):
        raise TypeError("tau must be an OpticalDepth with an explicit source")
    validate_optical_depth_binding(tau)
    if not np.isfinite(count_balance_tolerance) or count_balance_tolerance <= 0.0:
        raise ValueError("count_balance_tolerance must be positive and finite")
    if tau.wavelength_medium is not spectrum.grid.wavelength_medium:
        raise ValueError("tau and spectrum wavelength media differ")
    if tau.wavelength_m.shape != spectrum.wavelength_m.shape or not np.array_equal(
        tau.wavelength_m, spectrum.wavelength_m
    ):
        raise ValueError("tau and spectrum must use the same wavelength grid")

    _, thin = convert_spectral_density(
        spectrum.wavelength_m,
        spectrum.spectral_density,
        wavelength_medium=spectrum.grid.wavelength_medium,
        source=spectrum.grid.spectral_density_unit,
        target=SpectralDensityUnit.PER_METRE,
    )
    transferred = propagate_uniform_slab_on_grid(
        spectrum.wavelength_m,
        thin,
        tau.optical_depth,
        wavelength_medium=spectrum.grid.wavelength_medium,
        incident_spectral_radiance=incident_spectral_radiance,
    )
    source_integral = integrate_spectral_density(spectrum.wavelength_m, thin)
    emergent_integral = integrate_spectral_density(
        spectrum.wavelength_m, transferred.emergent_spectral_radiance
    )

    observation: GeneralSpectrometerObservation | None = None
    signal_counts: float | None = None
    total_counts: float | None = None
    count_error: float | None = None
    if instrument_model is not None:
        if instrument_model.wavelength_medium is not spectrum.grid.wavelength_medium:
            raise ValueError("instrument and spectrum wavelength media differ")
        observation = simulate_general_spectrometer(
            spectrum.wavelength_m,
            transferred.emergent_spectral_radiance,
            instrument_model,
            rng=rng,
            wavelength_medium=instrument_model.wavelength_medium,
        )
        audit = observation.spectral_throughput_audit
        signal_counts = audit.expected_signal_counts_sum
        total_counts = audit.expected_total_counts_sum
        count_arrays = (observation.expected_linear_counts, observation.counts)
        if any(not np.all(np.isfinite(values)) for values in count_arrays) or any(
            not np.isfinite(value) for value in (signal_counts, total_counts)
        ):
            raise ValueError("instrument counts and audit totals must be finite")
        observed_total = float(np.sum(observation.expected_linear_counts))
        scale = max(abs(total_counts), abs(observed_total))
        count_error = abs(observed_total - total_counts) / scale if scale else 0.0
        if not np.isfinite(count_error):
            raise ValueError("instrument count-balance error must be finite")
        if count_error > count_balance_tolerance:
            raise ValueError(
                "instrument count balance exceeds tolerance: "
                f"{count_error:.3e} > {count_balance_tolerance:.3e}"
            )

    return ForwardResult(
        wavelength_m=transferred.wavelength_m,
        wavelength_medium=transferred.wavelength_medium,
        emergent_spectral_radiance=transferred.emergent_spectral_radiance,
        optical_depth=transferred.optical_depth,
        instrument_observation=observation,
        conservation=ForwardConservationAudit(
            source_integral_W_m2_sr=source_integral,
            emergent_integral_W_m2_sr=emergent_integral,
            transfer_retained_fraction=_ratio(emergent_integral, source_integral),
            expected_signal_counts_sum=signal_counts,
            expected_total_counts_sum=total_counts,
            count_balance_relative_error=count_error,
        ),
        synthetic_test_only=tau.source.synthetic_test_only,
    )
