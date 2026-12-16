"""Instrument-free synthetic line fitting use case for legacy and analysis entry points."""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace

import numpy as np
from pydantic import BaseModel, Field

from arspectwin.forward import forward_spectrum
from arspectwin.infer.bounded_fit import BoundedFitSpec, BoundedParameter, fit_bounded_wls
from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra import (
    SpectralDensityUnit,
    SpectralGridDeclaration,
    intrinsic_spectrum,
    spectrum_v2,
    synthetic_test_optical_depth,
)
from arspectwin.spectra.photon_energy import PhotonEnergyConvention


class LineFitRequest(BaseModel):
    """Fit line centre and width against a synthetic observed spectrum."""

    line_center_nm: float = Field(default=750.0, gt=100.0, lt=2000.0)
    line_sigma_pm: float = Field(default=150.0, gt=0.0)
    amplitude: float = Field(default=1e-3, gt=0.0)
    tau_scale: float = Field(default=0.2, ge=0.0)
    noise_scale: float = Field(default=0.05, ge=0.0, le=1.0)
    initial_center_nm: float = Field(default=752.0, gt=100.0, lt=2000.0)
    initial_sigma_pm: float = Field(default=180.0, gt=0.0)
    max_evaluations: int = Field(default=200, ge=1, le=10000)
    sample_count: int = Field(default=201, ge=51, le=10001)


class LineFitAttempt(BaseModel):
    """One bounded-fit start attempt."""

    start_index: int
    status: str
    evaluations: int | None
    objective: float | None
    message: str


class LineFitResponse(BaseModel):
    """Fit outcome plus observed and fitted curves for plotting."""

    status: str
    reason_code: str | None
    true_center_nm: float
    true_sigma_pm: float
    fitted_center_nm: float | None
    fitted_sigma_pm: float | None
    objective: float | None
    evaluations: int
    attempts: list[LineFitAttempt]
    wavelength_nm: list[float]
    observed: list[float]
    fitted: list[float]


_GRID = SpectralGridDeclaration(
    wavelength_medium=WavelengthMedium.VACUUM,
    photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
    spectral_density_unit=SpectralDensityUnit.PER_METRE,
)


def _model(
    wavelength: np.ndarray, amplitude: float, tau_scale: float
) -> Callable[[np.ndarray], np.ndarray]:
    def predict(params: np.ndarray) -> np.ndarray:
        center, sigma = params
        density = intrinsic_spectrum(
            wavelength,
            np.array([center], dtype=np.float64),
            np.array([amplitude], dtype=np.float64),
            np.array([sigma], dtype=np.float64),
            np.array([0.0], dtype=np.float64),
        )
        source = SimpleNamespace(
            wavelength_m=wavelength,
            spectral_density_W_m2_sr_m=density,
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
        )
        spectrum = spectrum_v2(source, grid=_GRID)
        tau = synthetic_test_optical_depth(
            wavelength,
            wavelength_medium=WavelengthMedium.VACUUM,
            scale=tau_scale,
            confirm_test_only=True,
        )
        return forward_spectrum(spectrum, tau).emergent_spectral_radiance

    return predict


def fit_synthetic_line(request: LineFitRequest) -> LineFitResponse:
    """Recover line centre and width from a synthetic noisy spectrum."""

    true_center = request.line_center_nm * 1e-9
    true_sigma = request.line_sigma_pm * 1e-12
    span = 10e-9
    wavelength = np.linspace(true_center - span, true_center + span, request.sample_count)
    predict = _model(wavelength, request.amplitude, request.tau_scale)

    clean = predict(np.array([true_center, true_sigma], dtype=np.float64))
    rng = np.random.default_rng(0)
    noise_std = request.noise_scale * float(np.max(clean))
    observed = clean + rng.normal(0.0, noise_std, size=clean.shape)

    spec = BoundedFitSpec(
        parameters=(
            BoundedParameter(
                name="line_center_m",
                lower=true_center - 5e-9,
                upper=true_center + 5e-9,
                initial=request.initial_center_nm * 1e-9,
                scale=1e-9,
            ),
            BoundedParameter(
                name="line_sigma_m",
                lower=50e-12,
                upper=300e-12,
                initial=request.initial_sigma_pm * 1e-12,
                scale=1e-12,
            ),
        ),
        max_evaluations=request.max_evaluations,
    )
    result = fit_bounded_wls(observed, np.full_like(observed, noise_std), predict, spec)

    fitted = result.parameters
    fitted_curve = predict(fitted).tolist() if fitted is not None else []
    return LineFitResponse(
        status=result.status,
        reason_code=result.reason_code,
        true_center_nm=request.line_center_nm,
        true_sigma_pm=request.line_sigma_pm,
        fitted_center_nm=(fitted[0] * 1e9) if fitted is not None else None,
        fitted_sigma_pm=(fitted[1] * 1e12) if fitted is not None else None,
        objective=result.objective,
        evaluations=result.evaluations,
        attempts=[
            LineFitAttempt(
                start_index=attempt.start_index,
                status=attempt.status,
                evaluations=attempt.evaluations,
                objective=attempt.objective,
                message=attempt.message,
            )
            for attempt in result.attempts
        ],
        wavelength_nm=(wavelength * 1e9).tolist(),
        observed=observed.tolist(),
        fitted=fitted_curve,
    )
