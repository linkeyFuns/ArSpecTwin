"""REST route for a bounded line-profile fit against a synthetic observation."""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace

import numpy as np
from fastapi import APIRouter

from arspectwin.infer.bounded_fit import BoundedFitSpec, BoundedParameter, fit_bounded_wls
from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra import (
    SpectralDensityUnit,
    SpectralGridDeclaration,
    intrinsic_spectrum,
    spectrum_v2,
    synthetic_test_optical_depth,
)
from arspectwin.spectra.forward import forward_spectrum
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from backend.schemas import LineFitAttempt, LineFitRequest, LineFitResponse

router = APIRouter(prefix="/api/fit", tags=["fit"])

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


@router.post("/line", response_model=LineFitResponse)
def fit_line(request: LineFitRequest) -> LineFitResponse:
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
