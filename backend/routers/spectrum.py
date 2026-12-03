"""Synthetic single-line forward preview endpoint."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
from fastapi import APIRouter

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
from backend.schemas import SpectrumPreviewRequest, SpectrumPreviewResponse

router = APIRouter(prefix="/api/spectrum", tags=["spectrum"])


@router.post("/preview", response_model=SpectrumPreviewResponse)
def preview(request: SpectrumPreviewRequest) -> SpectrumPreviewResponse:
    """Run one synthetic single-line forward pass and return arrays for plotting.

    This is software test data only: ``synthetic_test_only`` stays true and no scientific
    validation is implied.
    """

    center = request.center_wavelength_nm * 1e-9
    sigma = request.gaussian_sigma_pm * 1e-12
    gamma = request.lorentz_hwhm_pm * 1e-12
    span = max(200.0 * sigma, 1e-9)
    wavelength = np.linspace(center - span, center + span, request.sample_count)
    density = intrinsic_spectrum(
        wavelength,
        np.array([center], dtype=np.float64),
        np.array([request.integrated_radiance], dtype=np.float64),
        np.array([sigma], dtype=np.float64),
        np.array([gamma], dtype=np.float64),
    )
    source = SimpleNamespace(
        wavelength_m=wavelength,
        spectral_density_W_m2_sr_m=density,
        wavelength_medium=WavelengthMedium.VACUUM,
        photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
    )
    spectrum = spectrum_v2(
        source,  # type: ignore[arg-type]
        grid=SpectralGridDeclaration(
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
            spectral_density_unit=SpectralDensityUnit.PER_METRE,
        ),
    )
    tau = synthetic_test_optical_depth(
        wavelength,
        wavelength_medium=WavelengthMedium.VACUUM,
        scale=request.tau_scale,
        confirm_test_only=True,
    )
    forward = forward_spectrum(spectrum, tau)

    return SpectrumPreviewResponse(
        wavelength_nm=(spectrum.wavelength_m * 1e9).tolist(),
        source_spectral_density=spectrum.spectral_density.tolist(),
        emergent_spectral_radiance=forward.emergent_spectral_radiance.tolist(),
        optical_depth=forward.optical_depth.tolist(),
        source_integral=spectrum.conservation.source_integral,
        emergent_integral=forward.conservation.emergent_integral_W_m2_sr,
        transfer_retained_fraction=forward.conservation.transfer_retained_fraction,
        synthetic_test_only=forward.synthetic_test_only,
    )
