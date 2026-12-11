"""Finite-grid CPU golden and old-operator ablation for per-line Gaussian widths."""

from dataclasses import replace

import numpy as np
import pytest

from arspectwin.instrument import build_generic_silicon_oes_model, simulate_general_spectrometer
from arspectwin.instrument.affine_response_lines import AffineResponseGaussianLineOperator
from arspectwin.instrument.linewise_gaussian import LinewiseGaussianOperator
from arspectwin.spectra.lines import intrinsic_spectrum


def model():
    base = build_generic_silicon_oes_model(
        exposure_s=0.2,
        conversion_counts_m2_sr_per_joule=1e11,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=2.0,
        read_noise_std_counts=0,
        full_well_counts=1e9,
        wavelength_min_m=550e-9,
        wavelength_max_m=560e-9,
        pixel_count=100,
    )
    return replace(base, response=np.array([0.8, 1.2]))


def test_constant_array_reproduces_frozen_scalar_operator_dark_once() -> None:
    centers, radiance, sigma = [552e-9, 558.02e-9], [1e-7, 2e-7], 20e-12
    expected = AffineResponseGaussianLineOperator.from_model(
        model(), centers
    ).expected_linear_counts(radiance, sigma)
    actual = LinewiseGaussianOperator.from_model(model(), centers).expected_linear_counts(
        radiance, [sigma, sigma]
    )
    np.testing.assert_allclose(actual, expected, rtol=1e-13, atol=1e-12)
    zeros = LinewiseGaussianOperator.from_model(model(), centers).expected_linear_counts(
        [0, 0], [sigma, sigma]
    )
    np.testing.assert_allclose(zeros, 0.4, atol=1e-15)


@pytest.mark.parametrize("tilt", [-0.2, 0.2])
def test_variable_widths_agree_with_independent_cpu_golden(tilt: float) -> None:
    instrument = replace(model(), response=np.array([1 - tilt, 1 + tilt]))
    centers, radiance, sigmas = [552.04e-9, 558.03e-9], [1e-7, 2e-7], [16e-12, 32e-12]
    grid = np.linspace(550e-9, 560e-9, 20001)
    density = intrinsic_spectrum(grid, centers, radiance, sigmas, [0, 0])
    cpu = simulate_general_spectrometer(
        grid, density, instrument, rng=None, max_ilsf_truncated_mass_fraction=1e-6,
        wavelength_medium=instrument.wavelength_medium,
    ).expected_linear_counts
    fast = LinewiseGaussianOperator.from_model(instrument, centers).expected_linear_counts(
        radiance, sigmas
    )
    dark = instrument.dark_rate_counts_s * instrument.exposure_s
    l2 = np.linalg.norm(fast - cpu) / np.linalg.norm(cpu - dark)
    assert l2 < 5e-4  # Declared before implementation; finite-grid probe, not universal bound.


def test_selected_native_pixels_and_flux_sum() -> None:
    instrument = model()
    op = LinewiseGaussianOperator.from_model(instrument, [552e-9, 558e-9])
    all_counts = op.expected_linear_counts([1e-7, 2e-7], [18e-12, 30e-12])
    selected = op.expected_linear_counts([1e-7, 2e-7], [18e-12, 30e-12], pixel_indices=[80, 20, 4])
    np.testing.assert_array_equal(selected, all_counts[[80, 20, 4]])
    source = np.array([1e-7, 2e-7]) @ op.affine.response_at_centers
    signal_sum = np.sum(all_counts - 0.4)
    assert signal_sum == pytest.approx(source * 0.2 * 1e11, rel=1e-12)


@pytest.mark.parametrize("widths", [[0, 1e-11], [1e-11], [1e-11, float("nan")], [[1e-11, 1e-11]]])
def test_bad_width_vectors_rejected(widths: list) -> None:
    with pytest.raises(ValueError, match="width"):
        LinewiseGaussianOperator.from_model(model(), [552e-9, 558e-9]).expected_linear_counts(
            [1e-7, 1e-7], widths
        )


@pytest.mark.parametrize("indices", [[], [1, 1], [-1], [100], [1.5]])
def test_invalid_native_indices_rejected(indices: list) -> None:
    with pytest.raises(ValueError, match="indices"):
        LinewiseGaussianOperator.from_model(model(), [555e-9]).expected_linear_counts(
            [1e-7], [2e-11], pixel_indices=indices
        )


@pytest.mark.parametrize(
    "change",
    [
        {"ilsf_lorentz_fraction": np.array([0.1, 0.1])},
        {"ilsf_fwhm_m": np.array([0.1e-9, 0.11e-9])},
        {"nonlinearity_curvature": 0.1},
        {
            "response_wavelength_m": np.array([550e-9, 555e-9, 560e-9]),
            "response": np.array([1.0, 0.8, 1.0]),
        },
    ],
)
def test_restricted_contract_is_not_silently_extended(change: dict) -> None:
    with pytest.raises(ValueError):
        LinewiseGaussianOperator.from_model(replace(model(), **change), [555e-9])
