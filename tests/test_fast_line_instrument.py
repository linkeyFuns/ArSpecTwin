from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from arspectwin.instrument import (
    GaussianLineInstrumentOperator,
    GeneralSpectrometerModel,
    simulate_general_spectrometer,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra import intrinsic_spectrum


def _flat_gaussian_model() -> GeneralSpectrometerModel:
    return GeneralSpectrometerModel(
        model_id="synthetic-flat-gaussian",
        wavelength_medium=WavelengthMedium.AIR,
        pixel_edges_m=np.linspace(500e-9, 510e-9, 101),
        ilsf_wavelength_m=np.array([500e-9, 510e-9]),
        ilsf_fwhm_m=np.array([0.2e-9, 0.2e-9]),
        ilsf_lorentz_fraction=np.zeros(2),
        response_wavelength_m=np.array([500e-9, 510e-9]),
        response=np.array([0.8, 0.8]),
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1.0e8,
        dark_rate_counts_s=2.0,
        read_noise_std_counts=3.0,
        full_well_counts=65_535.0,
        adc_bits=16,
    )


def test_gaussian_line_operator_agrees_with_cpu_golden_within_tolerance() -> None:
    model = _flat_gaussian_model()
    centers = np.array([504e-9, 506e-9])
    radiances = np.array([2.0e-3, 1.0e-3])
    intrinsic_sigma_m = 0.05e-9
    wavelength = np.linspace(500e-9, 510e-9, 20_001)
    source = intrinsic_spectrum(
        wavelength,
        centers,
        radiances,
        np.full(centers.shape, intrinsic_sigma_m),
        np.zeros(centers.shape),
    )
    golden = simulate_general_spectrometer(
        wavelength, source, model, wavelength_medium=model.wavelength_medium
    ).expected_linear_counts
    fast = GaussianLineInstrumentOperator.from_model(model, centers).expected_linear_counts(
        radiances,
        intrinsic_sigma_m,
    )
    np.testing.assert_allclose(fast, golden, rtol=3e-3, atol=2e-4)


def test_gaussian_line_operator_preserves_detector_domain_line_energy() -> None:
    model = _flat_gaussian_model()
    radiance = np.array([2.0e-3])
    operator = GaussianLineInstrumentOperator.from_model(model, np.array([505e-9]))
    counts = operator.expected_linear_counts(radiance, 0.05e-9)
    dark_counts = model.dark_rate_counts_s * model.exposure_s
    recovered_radiance = np.sum(counts - dark_counts) / (
        model.response[0]
        * model.exposure_s
        * model.conversion_counts_m2_sr_per_joule
    )
    assert recovered_radiance == pytest.approx(radiance[0], rel=1e-12)


@pytest.mark.parametrize(
    ("modified", "message"),
    [
        ({"ilsf_lorentz_fraction": np.array([0.1, 0.1])}, "Gaussian ILSF"),
        ({"ilsf_fwhm_m": np.array([0.2e-9, 0.3e-9])}, "constant ILSF"),
        ({"response": np.array([0.8, 0.9])}, "flat response"),
        ({"nonlinearity_curvature": 0.1}, "zero nonlinearity"),
    ],
)
def test_gaussian_line_operator_rejects_unsupported_processes(
    modified: dict[str, object], message: str
) -> None:
    model = replace(_flat_gaussian_model(), **modified)
    with pytest.raises(ValueError, match=message):
        GaussianLineInstrumentOperator.from_model(model, np.array([505e-9]))
