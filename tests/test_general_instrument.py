from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from arspectwin.instrument import (
    GeneralSpectrometerModel,
    build_generic_silicon_oes_model,
    pseudo_voigt_ilsf_truncated_mass_fraction,
    simulate_general_spectrometer,
    variable_pseudo_voigt_ilsf,
)
from arspectwin.instrument.ilsf_accuracy import support_for_pseudo_voigt_mass_limit
from arspectwin.schemas import WavelengthMedium


def test_generic_geometry_uses_configurable_broad_oes_domain() -> None:
    model = build_generic_silicon_oes_model(
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1e12,
        ilsf_fwhm_m=0.5e-9,
        dark_rate_counts_s=0.1,
        read_noise_std_counts=3.0,
        full_well_counts=65_535.0,
    )
    assert model.model_id == "generic-silicon-oes-v1"
    assert model.pixel_edges_m.size == 2049
    assert model.pixel_edges_m[0] == pytest.approx(200e-9)
    assert model.pixel_edges_m[-1] == pytest.approx(1100e-9)


def test_variable_gaussian_ilsf_preserves_an_interior_line_area() -> None:
    wavelength = np.linspace(500e-9, 510e-9, 10_001)
    sigma = 0.01e-9
    source = np.exp(-0.5 * ((wavelength - 505e-9) / sigma) ** 2) / (
        sigma * np.sqrt(2.0 * np.pi)
    )
    broadened = variable_pseudo_voigt_ilsf(
        wavelength,
        source,
        fwhm_m=np.linspace(0.08e-9, 0.12e-9, wavelength.size),
    )
    assert np.trapezoid(broadened, wavelength) == pytest.approx(
        np.trapezoid(source, wavelength),
        rel=2e-4,
    )
    assert broadened.max() < source.max()


def test_pseudo_voigt_support_reports_analytic_lorentz_tail_mass() -> None:
    at_twelve = pseudo_voigt_ilsf_truncated_mass_fraction(12.0, 1.0)
    assert at_twelve == pytest.approx(2.0 * np.arctan(1.0 / 24.0) / np.pi, rel=1e-14)
    assert at_twelve > 0.026
    assert pseudo_voigt_ilsf_truncated_mass_fraction(12.0, 0.0) < 1e-100
    controlled_support = support_for_pseudo_voigt_mass_limit(12.0, 1.0, 1e-3)
    assert controlled_support > 12.0
    assert pseudo_voigt_ilsf_truncated_mass_fraction(controlled_support, 1.0) <= 1e-3
    with pytest.raises(ValueError, match="support"):
        pseudo_voigt_ilsf_truncated_mass_fraction(0.0, 0.5)
    with pytest.raises(ValueError, match="fraction"):
        pseudo_voigt_ilsf_truncated_mass_fraction(12.0, 1.1)


def test_lorentz_ilsf_tail_control_restores_interior_line_area_and_has_ablation() -> None:
    wavelength = np.linspace(550e-9, 650e-9, 20_001)
    source = np.zeros_like(wavelength)
    source[wavelength.size // 2] = 1.0 / (wavelength[1] - wavelength[0])
    legacy = variable_pseudo_voigt_ilsf(
        wavelength, source, fwhm_m=0.1e-9, lorentz_fraction=1.0,
    )
    explicit_ablation = variable_pseudo_voigt_ilsf(
        wavelength, source, fwhm_m=0.1e-9, lorentz_fraction=1.0,
        support_fwhm=12.0, max_truncated_mass_fraction=None,
    )
    np.testing.assert_array_equal(legacy, explicit_ablation)
    controlled = variable_pseudo_voigt_ilsf(
        wavelength, source, fwhm_m=0.1e-9, lorentz_fraction=1.0,
        max_truncated_mass_fraction=1e-3,
    )
    assert np.trapezoid(legacy, wavelength) < 0.975
    assert np.trapezoid(controlled, wavelength) > 0.998
    assert np.trapezoid(controlled, wavelength) > np.trapezoid(legacy, wavelength) + 0.02
    with pytest.raises(ValueError, match="truncated mass"):
        variable_pseudo_voigt_ilsf(
            wavelength, source, 0.1e-9, 1.0, max_truncated_mass_fraction=0.0,
        )


def test_lorentz_tail_control_does_not_renormalize_finite_grid_edge_loss() -> None:
    wavelength = np.linspace(600e-9, 610e-9, 2001)
    source = np.zeros_like(wavelength)
    source[20] = 1.0 / (wavelength[1] - wavelength[0])
    broadened = variable_pseudo_voigt_ilsf(
        wavelength, source, 0.1e-9, 1.0, max_truncated_mass_fraction=1e-3,
    )
    assert 0.80 < np.trapezoid(broadened, wavelength) < 0.90


def test_general_detector_pipeline_passes_through_lorentz_tail_control() -> None:
    wavelength = np.linspace(550e-9, 650e-9, 20_001)
    source = np.zeros_like(wavelength)
    source[wavelength.size // 2] = 1.0 / (wavelength[1] - wavelength[0])
    model = GeneralSpectrometerModel(
        model_id="synthetic-lorentz-tail-ablation-test-only",
        wavelength_medium=WavelengthMedium.AIR,
        pixel_edges_m=np.linspace(550e-9, 650e-9, 101),
        ilsf_wavelength_m=np.array([550e-9, 650e-9]),
        ilsf_fwhm_m=np.array([0.1e-9, 0.1e-9]),
        ilsf_lorentz_fraction=np.array([1.0, 1.0]),
        response_wavelength_m=np.array([550e-9, 650e-9]),
        response=np.array([1.0, 1.0]),
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1.0,
        dark_rate_counts_s=0.0,
        read_noise_std_counts=0.0,
        full_well_counts=1e6,
        adc_bits=24,
    )
    legacy = simulate_general_spectrometer(
        wavelength, source, model, wavelength_medium=model.wavelength_medium
    )
    controlled = simulate_general_spectrometer(
        wavelength, source, model, max_ilsf_truncated_mass_fraction=1e-3,
        wavelength_medium=model.wavelength_medium,
    )
    assert legacy.expected_linear_counts.sum() < 0.975
    assert controlled.expected_linear_counts.sum() > 0.998
    assert controlled.expected_linear_counts.sum() > (
        legacy.expected_linear_counts.sum() + 0.02
    )


def test_general_detector_records_deterministic_spectral_throughput_stages() -> None:
    wavelength = np.linspace(500e-9, 510e-9, 10_001)
    spacing = wavelength[1] - wavelength[0]
    source = np.zeros_like(wavelength)
    source[wavelength.size // 2] = 1.0 / spacing
    model = GeneralSpectrometerModel(
        model_id="synthetic-throughput-audit-test-only",
        wavelength_medium=WavelengthMedium.AIR,
        pixel_edges_m=np.linspace(500e-9, 510e-9, 101),
        ilsf_wavelength_m=np.array([500e-9, 510e-9]),
        ilsf_fwhm_m=np.array([0.05e-9, 0.05e-9]),
        ilsf_lorentz_fraction=np.zeros(2),
        response_wavelength_m=np.array([500e-9, 510e-9]),
        response=np.array([0.5, 0.5]),
        exposure_s=2.0,
        conversion_counts_m2_sr_per_joule=3.0,
        dark_rate_counts_s=0.25,
        read_noise_std_counts=0.0,
        full_well_counts=1e6,
        adc_bits=24,
    )
    observation = simulate_general_spectrometer(
        wavelength, source, model, wavelength_medium=model.wavelength_medium
    )
    audit = observation.spectral_throughput_audit
    assert audit.source_spectral_integral_W_m2_sr == pytest.approx(1.0, rel=1e-10)
    assert audit.response_weighted_spectral_integral_W_m2_sr == pytest.approx(
        0.5, rel=1e-10
    )
    assert audit.response_weighted_to_source_ratio == pytest.approx(0.5, rel=1e-12)
    assert audit.ilsf_retained_fraction == pytest.approx(1.0, rel=2e-4)
    assert audit.detector_band_retained_fraction == pytest.approx(1.0, rel=2e-12)
    assert audit.expected_signal_counts_sum == pytest.approx(
        audit.detector_band_spectral_integral_W_m2_sr * 6.0,
        rel=2e-12,
    )
    assert audit.expected_dark_counts_sum == pytest.approx(50.0)
    assert audit.expected_total_counts_sum == pytest.approx(
        observation.expected_linear_counts.sum(), rel=2e-12
    )
    assert audit.manifest_record()["expected_dark_counts_sum"] == pytest.approx(50.0)


def test_spectral_throughput_audit_exposes_finite_band_edge_loss() -> None:
    wavelength = np.linspace(600e-9, 610e-9, 2001)
    source = np.zeros_like(wavelength)
    source[20] = 1.0 / (wavelength[1] - wavelength[0])
    observation = simulate_general_spectrometer(
        wavelength,
        source,
        GeneralSpectrometerModel(
            model_id="synthetic-edge-loss-audit-test-only",
            wavelength_medium=WavelengthMedium.AIR,
            pixel_edges_m=np.linspace(600e-9, 610e-9, 101),
            ilsf_wavelength_m=np.array([600e-9, 610e-9]),
            ilsf_fwhm_m=np.array([0.1e-9, 0.1e-9]),
            ilsf_lorentz_fraction=np.ones(2),
            response_wavelength_m=np.array([600e-9, 610e-9]),
            response=np.ones(2),
            exposure_s=1.0,
            conversion_counts_m2_sr_per_joule=1.0,
            dark_rate_counts_s=0.0,
            read_noise_std_counts=0.0,
            full_well_counts=1e6,
            adc_bits=24,
        ),
        max_ilsf_truncated_mass_fraction=1e-3,
        wavelength_medium=WavelengthMedium.AIR,
    )
    audit = observation.spectral_throughput_audit
    assert 0.80 < audit.ilsf_retained_fraction < 0.90
    assert audit.detector_band_retained_fraction == pytest.approx(1.0, rel=1e-12)


def _small_model(*, bad_pixels: tuple[int, ...] = ()) -> GeneralSpectrometerModel:
    return GeneralSpectrometerModel(
        model_id="synthetic-test-instrument",
        wavelength_medium=WavelengthMedium.AIR,
        pixel_edges_m=np.linspace(500e-9, 510e-9, 11),
        ilsf_wavelength_m=np.array([499e-9, 511e-9]),
        ilsf_fwhm_m=np.array([0.1e-9, 0.2e-9]),
        ilsf_lorentz_fraction=np.array([0.0, 0.2]),
        response_wavelength_m=np.array([499e-9, 511e-9]),
        response=np.array([0.8, 1.0]),
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1e10,
        dark_rate_counts_s=0.0,
        read_noise_std_counts=1.0,
        full_well_counts=1e9,
        adc_bits=24,
        nonlinearity_curvature=0.05,
        bad_pixel_indices=bad_pixels,
    )


def test_general_pipeline_rejects_implicit_curve_endpoint_extrapolation() -> None:
    wavelength = np.linspace(499e-9, 511e-9, 2001)
    source = np.zeros_like(wavelength)
    model = replace(
        _small_model(),
        ilsf_wavelength_m=np.array([500e-9, 510e-9]),
        response_wavelength_m=np.array([500e-9, 510e-9]),
        curve_out_of_bounds_policy="error",
    )
    with pytest.raises(ValueError, match="response curve does not cover the source grid"):
        simulate_general_spectrometer(
            wavelength, source, model, wavelength_medium=model.wavelength_medium
        )


def test_constant_endpoint_curve_extrapolation_is_an_explicit_ablation() -> None:
    wavelength = np.linspace(499e-9, 511e-9, 2001)
    source = np.zeros_like(wavelength)
    model = replace(
        _small_model(),
        ilsf_wavelength_m=np.array([500e-9, 510e-9]),
        response_wavelength_m=np.array([500e-9, 510e-9]),
        curve_out_of_bounds_policy="constant_endpoint",
    )
    result = simulate_general_spectrometer(
        wavelength, source, model, wavelength_medium=model.wavelength_medium
    )
    assert result.expected_linear_counts.shape == (10,)
    assert result.spectral_throughput_audit.source_spectral_integral_W_m2_sr == 0.0


def test_general_pipeline_returns_all_detector_masks() -> None:
    wavelength = np.linspace(499e-9, 511e-9, 12_001)
    sigma = 0.02e-9
    source = 1e-3 * np.exp(-0.5 * ((wavelength - 505e-9) / sigma) ** 2) / (
        sigma * np.sqrt(2.0 * np.pi)
    )
    result = simulate_general_spectrometer(
        wavelength,
        source,
        _small_model(bad_pixels=(2,)),
        wavelength_medium=_small_model(bad_pixels=(2,)).wavelength_medium,
    )
    assert result.counts.shape == (10,)
    assert result.bad_pixel_mask[2]
    assert result.counts[2] == 0.0
    assert not np.any(result.saturated_mask)
    assert not np.any(result.cosmic_ray_mask)
    assert np.all(result.expected_linear_counts >= 0.0)


def test_general_pipeline_requires_explicit_source_medium() -> None:
    wavelength = np.linspace(499e-9, 511e-9, 2001)
    with pytest.raises(TypeError, match="wavelength_medium"):
        simulate_general_spectrometer(wavelength, np.zeros_like(wavelength), _small_model())


def test_general_pipeline_rejects_source_medium_mismatch() -> None:
    wavelength = np.linspace(499e-9, 511e-9, 2001)
    with pytest.raises(ValueError, match="source spectrum and instrument wavelength media differ"):
        simulate_general_spectrometer(
            wavelength,
            np.zeros_like(wavelength),
            _small_model(),
            wavelength_medium=WavelengthMedium.VACUUM,
        )


def test_cosmic_ray_simulation_requires_rng_and_is_reproducible() -> None:
    wavelength = np.linspace(499e-9, 511e-9, 2001)
    source = np.zeros_like(wavelength)
    with pytest.raises(ValueError, match="random generator"):
        simulate_general_spectrometer(
            wavelength,
            source,
            _small_model(),
            cosmic_ray_probability=0.5,
            cosmic_ray_mean_counts=100.0,
            wavelength_medium=_small_model().wavelength_medium,
        )

    first = simulate_general_spectrometer(
        wavelength,
        source,
        _small_model(),
        rng=np.random.default_rng(11),
        cosmic_ray_probability=0.5,
        cosmic_ray_mean_counts=100.0,
        wavelength_medium=_small_model().wavelength_medium,
    )
    second = simulate_general_spectrometer(
        wavelength,
        source,
        _small_model(),
        rng=np.random.default_rng(11),
        cosmic_ray_probability=0.5,
        cosmic_ray_mean_counts=100.0,
        wavelength_medium=_small_model().wavelength_medium,
    )
    np.testing.assert_array_equal(first.counts, second.counts)
    np.testing.assert_array_equal(first.cosmic_ray_mask, second.cosmic_ray_mask)
