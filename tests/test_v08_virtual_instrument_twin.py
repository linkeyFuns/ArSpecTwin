"""Comprehensive portable tests for V0.8 parametric virtual instrument twin (V08-A..G)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from scipy.special import ndtr

from arspectwin.datasets.v08_ml_benchmark import run_v08_instrument_conditioned_benchmark
from arspectwin.datasets.virtual_experiment_sweep import (
    PhysicalSweepCondition,
    audit_virtual_sweep_leakage,
    run_two_axis_virtual_sweep,
)
from arspectwin.identifiability.virtual_instrument_sensitivity import (
    analyze_band_information_comparison,
    analyze_instrument_plasma_parameter_coupling,
    analyze_noise_level_precision_sensitivity,
    analyze_resolution_blending_sensitivity,
    analyze_response_tilt_temperature_bias,
    analyze_temporal_gate_width_information_loss,
)
from arspectwin.instrument.virtual_twin import (
    GratingOpticsSpec,
    SpectralCurveSpec,
    TrackedParameter,
    VirtualInstrumentConfig,
    assess_instrument_capabilities,
    builtin_virtual_instrument_presets,
    derive_grating_spectrometer_parameters,
    load_virtual_instrument_from_hardware_profile,
)
from arspectwin.kinetics.transient_cr import (
    TransientPlasmaDrive,
    TransientRateMatrixProvider,
    solve_transient_cr,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    DatasetRole,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.transient_sr430 import integrate_transient_gate
from arspectwin.simulate.virtual_observation import (
    observe_steady_spectrum_with_virtual_instrument,
    observe_transient_solution_with_virtual_instrument,
)
from arspectwin.spectra.contract_v2 import SpectralGridDeclaration, SpectrumV2, spectrum_v2
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.photon_energy import PhotonEnergyConvention

_ROOT = Path(__file__).resolve().parents[1]
_PROFILE_YAML = _ROOT / "configs" / "experiments" / "sr500i_sr430_r928_profile_v0.1.0.yaml"


@dataclass
class _RawSpec:
    wavelength_m: np.ndarray
    spectral_density_W_m2_sr_m: np.ndarray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


def _make_gaussian_line_spectrum(
    *,
    center_nm: float = 750.39,
    lo_nm: float = 744.0,
    hi_nm: float = 756.0,
    n_pts: int = 2401,
    intrinsic_sigma_nm: float = 0.004,
    amplitude: float = 10.0,
) -> SpectrumV2:
    wl_m = np.linspace(lo_nm, hi_nm, n_pts) * 1e-9
    sig_m = intrinsic_sigma_nm * 1e-9
    rad = (
        amplitude
        / (sig_m * math.sqrt(2.0 * math.pi))
        * np.exp(-0.5 * ((wl_m - center_nm * 1e-9) / sig_m) ** 2)
    )
    return spectrum_v2(
        _RawSpec(
            wavelength_m=wl_m,
            spectral_density_W_m2_sr_m=rad,
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
        ),
        grid=SpectralGridDeclaration(
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
            spectral_density_unit=SpectralDensityUnit.PER_METRE,
        ),
    )


def _contract_array(**overrides: object) -> VirtualInstrumentConfig:
    preset = next(p for p in builtin_virtual_instrument_presets() if p.kind == "array_spectrometer")
    return VirtualInstrumentConfig.model_validate({
        **preset.model_dump(), "band_min_nm": 746.0, "band_max_nm": 754.0, **overrides,
    })


def test_virtual_instrument_rejects_wrong_scalar_and_curve_units() -> None:
    with pytest.raises(ValueError, match="exposure_s requires unit 's'"):
        _contract_array(exposure_s=TrackedParameter(value=30.0, unit="ms", source="user_defined"))
    with pytest.raises(ValueError, match="dimensionless"):
        _contract_array(relative_response={
            "wavelength_nm": [740.0, 760.0], "values": [30.0, 30.0], "unit": "percent",
        })
    with pytest.raises(ValueError, match="known source"):
        SpectralCurveSpec(wavelength_nm=(740.0, 760.0), values=(1.0, 1.0), source="unknown")


def test_unknown_dark_rate_degrades_counts_instead_of_assuming_zero() -> None:
    cfg = _contract_array(dark_rate_counts_s=TrackedParameter(unit="counts/s", source="unknown"))
    result = observe_steady_spectrum_with_virtual_instrument(_make_gaussian_line_spectrum(), cfg)
    assert result.output_capability == "relative_spectral_shape"
    assert "dark_rate_counts_s" in result.degradation_reasons
    assert result.native_array is None
    assert result.capability.parameter_roles["dark_rate_counts_s"] == "inactive"
    assert result.capability.parameter_roles["entrance_slit_um"] == "identity_only"


def test_array_shape_only_rejects_sub_picometre_source_overrun() -> None:
    src = _make_gaussian_line_spectrum(center_nm=744.01)
    cfg = _contract_array(
        band_min_nm=743.9995,
        dark_rate_counts_s=TrackedParameter(unit="counts/s", source="unknown"),
    )
    with pytest.raises(ValueError, match="source wavelength domain"):
        observe_steady_spectrum_with_virtual_instrument(src, cfg)


@pytest.mark.parametrize("field,unit", [
    ("wavelength_offset_nm", "nm"), ("ilsf_lorentz_fraction", "dimensionless"),
])
def test_unknown_line_shape_inputs_report_only_ideal_output(field: str, unit: str) -> None:
    cfg = _contract_array(**{field: TrackedParameter(unit=unit, source="unknown")})
    result = observe_steady_spectrum_with_virtual_instrument(_make_gaussian_line_spectrum(), cfg)
    assert field in result.degradation_reasons
    assert result.output_capability == "ideal_physical_only"
    assert not result.capability.can_output_broadened_shape
    assert not result.capability.can_output_synthetic_counts


def test_virtual_instrument_enforces_actual_wavelength_and_time_domains() -> None:
    src = _make_gaussian_line_spectrum()
    fallback = _contract_array(
        valid_wavelength_nm=(749.0, 751.0),
        wavelength_offset_nm=TrackedParameter(unit="nm", source="unknown"),
    )
    with pytest.raises(ValueError, match="instrument valid_wavelength_nm"):
        observe_steady_spectrum_with_virtual_instrument(src, fallback)
    narrow = _make_gaussian_line_spectrum(lo_nm=748.998, hi_nm=751.002, n_pts=4005)
    result = observe_steady_spectrum_with_virtual_instrument(narrow, _contract_array(
        band_min_nm=749.0, band_max_nm=751.0, valid_wavelength_nm=(749.0, 751.0),
        wavelength_offset_nm=TrackedParameter(unit="nm", source="unknown"),
    ))
    assert result.observation_axis_m.min() >= 749.0 * 1e-9
    assert result.observation_axis_m.max() <= 751.0 * 1e-9
    with pytest.raises(ValueError, match="instrument valid_wavelength_nm"):
        observe_steady_spectrum_with_virtual_instrument(src, _contract_array(
            valid_wavelength_nm=(746.0, 754.0),
            wavelength_offset_nm=TrackedParameter(value=0.01, unit="nm", source="user_defined"),
        ))
    with pytest.raises(ValueError, match=r"ilsf_fwhm_nm\.valid_wavelength_nm"):
        observe_steady_spectrum_with_virtual_instrument(src, _contract_array(
            ilsf_fwhm_nm=TrackedParameter(value=0.10, unit="nm", source="user_defined",
                                         valid_wavelength_nm=(746.0, 754.0)),
        ))
    dark = TrackedParameter(value=8.0, unit="counts/s", source="preset", valid_time_s=(0, 0.01))
    with pytest.raises(ValueError, match=r"dark_rate_counts_s\.valid_time_s"):
        observe_steady_spectrum_with_virtual_instrument(
            src, _contract_array(dark_rate_counts_s=dark),
        )
    cfg = _contract_array(dark_rate_counts_s=dark, exposure_s=TrackedParameter(
        value=0.01, unit="s", source="user_defined",
    ))
    assert observe_steady_spectrum_with_virtual_instrument(src, cfg).native_array is not None
    shifted_in = _contract_array(
        band_min_nm=745.9, band_max_nm=753.9, valid_wavelength_nm=(746.0, 754.0),
        wavelength_offset_nm=TrackedParameter(value=0.1, unit="nm", source="user_defined"),
    )
    assert observe_steady_spectrum_with_virtual_instrument(src, shifted_in).native_array is not None


def test_scanning_passband_reuses_optical_kernel_for_shape_and_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    center_nm = 749.96
    sigma_nm = 0.006
    area = 10.0
    width_nm = 0.16
    src = _make_gaussian_line_spectrum(
        center_nm=center_nm, intrinsic_sigma_nm=sigma_nm, amplitude=area, n_pts=12001,
    )
    preset = next(p for p in builtin_virtual_instrument_presets() if p.kind ==
                  "scanning_monochromator")
    cfg = VirtualInstrumentConfig.model_validate({
        **preset.model_dump(), "band_min_nm": 750.0, "band_max_nm": 751.0, "n_channels": 41,
        "ilsf_fwhm_nm": TrackedParameter(value=width_nm, unit="nm", source="user_defined"),
    })
    full = observe_steady_spectrum_with_virtual_instrument(src, cfg)
    assert full.native_sr430 is not None
    unscaled = cfg.model_copy(update={"collection_etendue_m2_sr": TrackedParameter(
        unit="m^2 sr", source="unknown",
    )})
    relative = observe_steady_spectrum_with_virtual_instrument(src, unscaled)
    signal = full.native_sr430.native.signal_rate_counts_s
    np.testing.assert_allclose(relative.expected_observation, signal / signal.max(), atol=2e-14)

    width_m = width_nm * 1e-9
    optical_only = observe_steady_spectrum_with_virtual_instrument(
        src, unscaled.model_copy(update={"quantum_efficiency": None}),
    )
    normalizer = math.sqrt(2.0) * sigma_nm
    analytic = [
        area / (2.0 * width_m) * (
            math.erf((x + width_nm / 2.0 - center_nm) / normalizer)
            - math.erf((x - width_nm / 2.0 - center_nm) / normalizer)
        )
        for x in optical_only.observation_axis_m * 1e9
    ]
    assert optical_only.expected_observation[0] > 0.99 * area / width_m
    np.testing.assert_allclose(optical_only.expected_observation * width_m,
                               np.asarray(analytic) * width_m, atol=0.003 * area, rtol=0.0)
    assert full.convolved_spectral_density is not None
    assert np.trapezoid(full.convolved_spectral_density, src.wavelength_m) == pytest.approx(
        area, rel=1e-10,
    )
    edge_source = _make_gaussian_line_spectrum(lo_nm=750.0, hi_nm=756.0)
    with pytest.raises(ValueError, match="passband lies outside"):
        observe_steady_spectrum_with_virtual_instrument(edge_source, unscaled)
    bounded = cfg.model_copy(update={"valid_wavelength_nm": (749.9, 751.1)})
    bounded_obs = observe_steady_spectrum_with_virtual_instrument(src, bounded)
    assert bounded_obs.convolved_spectral_density is None
    np.testing.assert_array_equal(bounded_obs.expected_observation, full.expected_observation)
    monkeypatch.setattr("arspectwin.instrument.sr430._MAX_PREVIEW_PANELS", 4)
    over_budget = observe_steady_spectrum_with_virtual_instrument(src, cfg)
    assert over_budget.convolved_spectral_density is None
    np.testing.assert_array_equal(over_budget.expected_observation, full.expected_observation)

    timed = cfg.model_copy(update={
        "ilsf_fwhm_nm": cfg.ilsf_fwhm_nm.model_copy(update={"valid_time_s": (0, 0.1)}),
        "dark_rate_counts_s": TrackedParameter(unit="counts/s", source="unknown"),
        "relative_response": SpectralCurveSpec(wavelength_nm=(740.0, 760.0), values=(1.0, 0.1)),
    })
    relative_timed = observe_steady_spectrum_with_virtual_instrument(src, timed)
    assert relative_timed.capability.parameter_roles["relative_response"] == "inactive"
    np.testing.assert_array_equal(
        relative_timed.expected_observation, relative.expected_observation,
    )


def test_ideal_no_instrument_dual_observation_and_analytic_ilsf() -> None:
    src = _make_gaussian_line_spectrum(center_nm=750.39, lo_nm=744.0, hi_nm=756.0)

    # 1. Ideal physical output (no instrument distortion)
    ideal_cfg = VirtualInstrumentConfig(
        config_id="ideal-test",
        label="Ideal",
        mode="ideal",
        kind="ideal_spectrum",
        band_min_nm=746.0,
        band_max_nm=754.0,
    )
    res_ideal = observe_steady_spectrum_with_virtual_instrument(src, ideal_cfg)
    assert res_ideal.output_capability == "ideal_physical_only"
    assert res_ideal.calibrated_absolute_counts is False
    assert np.allclose(res_ideal.convolved_spectral_density, res_ideal.emergent_spectral_density)

    # 2. Analytic ILSF Gaussian width check & same source reused across Array + SR430
    arr_cfg = VirtualInstrumentConfig(
        config_id="arr-020",
        label="Array 0.20 nm",
        mode="parametric",
        kind="array_spectrometer",
        band_min_nm=746.0,
        band_max_nm=754.0,
        n_channels=160,
        ilsf_fwhm_nm=TrackedParameter(value=0.20, unit="nm", source="user_defined"),
        relative_response=SpectralCurveSpec(wavelength_nm=(740.0, 760.0), values=(1.0, 1.0)),
        conversion_counts_m2_sr_per_joule=TrackedParameter(
            value=1e4, unit="counts m^2 sr / J", source="user_defined"
        ),
        exposure_s=TrackedParameter(value=0.05, unit="s", source="user_defined"),
        dark_rate_counts_s=TrackedParameter(value=5.0, unit="counts/s", source="user_defined"),
        read_noise_std_counts=TrackedParameter(value=2.0, unit="counts", source="user_defined"),
        full_well_counts=TrackedParameter(value=1e6, unit="counts", source="user_defined"),
        adc_bits=16,
    )
    sr_cfg = VirtualInstrumentConfig(
        config_id="sr-020",
        label="SR430 0.20 nm",
        mode="parametric",
        kind="scanning_monochromator",
        band_min_nm=746.0,
        band_max_nm=754.0,
        n_channels=81,
        ilsf_fwhm_nm=TrackedParameter(value=0.20, unit="nm", source="user_defined"),
        collection_etendue_m2_sr=TrackedParameter(
            value=1e-12, unit="m^2 sr", source="user_defined"
        ),
        optical_transmission=TrackedParameter(
            value=0.3, unit="dimensionless", source="user_defined"
        ),
        quantum_efficiency=SpectralCurveSpec(wavelength_nm=(740.0, 760.0), values=(0.5, 0.5)),
        bin_width_s=TrackedParameter(value=0.005, unit="s", source="user_defined"),
        bin_count=20,
        acquired_windows=2,
        dark_rate_counts_s=TrackedParameter(value=5.0, unit="counts/s", source="user_defined"),
        maximum_linear_rate_counts_s=TrackedParameter(
            value=1e7, unit="counts/s", source="user_defined"
        ),
        grating_index=2,
        entrance_slit_um=TrackedParameter(value=50.0, unit="um", source="user_defined"),
        exit_slit_um=TrackedParameter(value=100.0, unit="um", source="user_defined"),
    )
    obs_arr = observe_steady_spectrum_with_virtual_instrument(src, arr_cfg, random_seed=42)
    obs_sr = observe_steady_spectrum_with_virtual_instrument(src, sr_cfg, random_seed=42)

    # Identical source SHA-256 proves zero plasma re-solve across different instruments
    assert obs_arr.source_spectrum_sha256 == res_ideal.source_spectrum_sha256
    assert obs_sr.source_spectrum_sha256 == res_ideal.source_spectrum_sha256
    assert obs_arr.output_capability == "synthetic_absolute_counts"
    assert obs_sr.output_capability == "synthetic_absolute_counts"
    assert obs_arr.sampled_observation is not None
    assert obs_sr.sampled_observation is not None

    # Analytic Gaussian convolution FWHM: sqrt(0.20^2 + (2.3548*0.004)^2) ≈ 0.2002 nm
    conv = obs_arr.convolved_spectral_density
    assert conv is not None
    wl_nm = obs_arr.source_wavelength_m * 1e9
    half = 0.5 * float(np.max(conv))
    above = wl_nm[conv >= half]
    measured_fwhm = float(above[-1] - above[0])
    assert math.isclose(measured_fwhm, 0.20, rel_tol=0.03)
    # Radiance conservation through normalized ILSF
    area_in = float(np.trapezoid(src.spectral_density, src.wavelength_m))
    area_out = float(np.trapezoid(conv, obs_arr.source_wavelength_m))
    assert math.isclose(area_out, area_in, rel_tol=1e-2)

    # JSON export/import replay preserves exact config_sha256 and counts
    reloaded = VirtualInstrumentConfig.model_validate_json(arr_cfg.model_dump_json())
    assert reloaded.config_sha256 == arr_cfg.config_sha256
    obs_replay = observe_steady_spectrum_with_virtual_instrument(src, reloaded)
    np.testing.assert_allclose(obs_replay.expected_observation, obs_arr.expected_observation)


def test_array_blend_variable_width_and_tilt_match_independent_pixel_integrals() -> None:
    wl_m = np.linspace(744.0, 756.0, 4801) * 1e-9
    line_indices = np.searchsorted(wl_m, np.asarray([749.80, 750.10]) * 1e-9)
    area = np.asarray([9.0, 4.0])
    density = np.zeros_like(wl_m)
    density[line_indices] = area / ((wl_m[line_indices + 1] - wl_m[line_indices - 1]) / 2.0)
    convention = PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE
    src = spectrum_v2(
        _RawSpec(wl_m, density, WavelengthMedium.VACUUM, convention),
        grid=SpectralGridDeclaration(
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=convention,
            spectral_density_unit=SpectralDensityUnit.PER_METRE,
        ),
    )
    start_nm, end_nm = 0.1, 0.5
    fraction = 0.3
    cfg = _contract_array(
        n_channels=80,
        ilsf_fwhm_nm=TrackedParameter(value=start_nm, unit="nm", source="user_defined"),
        ilsf_fwhm_end_nm=TrackedParameter(value=end_nm, unit="nm", source="user_defined"),
        ilsf_lorentz_fraction=TrackedParameter(
            value=fraction, unit="dimensionless", source="user_defined",
        ),
        relative_response=SpectralCurveSpec(wavelength_nm=(744.0, 756.0), values=(0.3, 1.0)),
    )
    result = observe_steady_spectrum_with_virtual_instrument(src, cfg)
    native = result.native_array
    assert native is not None and cfg.relative_response is not None
    center_nm = wl_m[line_indices] * 1e9
    fwhm_nm = start_nm + (end_nm - start_nm) * (center_nm - 746.0) / 8.0
    sigma = fwhm_nm / math.sqrt(8.0 * math.log(2.0))
    gamma = fwhm_nm / 2.0
    response = 0.3 + 0.7 * (center_nm - 744.0) / 12.0
    delta_nm = native.pixel_edges_m[:, None] * 1e9 - center_nm[None, :]
    cdf = (1.0 - fraction) * ndtr(delta_nm / sigma) + fraction * (
        0.5 + np.arctan(delta_nm / gamma) / math.pi
    )
    analytical_pixels = np.diff(cdf, axis=0) @ (area * response)
    exposure = native.acquisition.instrument.exposure_s
    scale = native.acquisition.instrument.conversion_counts_m2_sr_per_joule
    dark = native.acquisition.instrument.dark_rate_counts_s * exposure
    pixels = (result.expected_observation - dark) / (exposure * scale)
    np.testing.assert_allclose(pixels, analytical_pixels, rtol=5e-4, atol=0.0)
    assert np.sum(pixels) == pytest.approx(float(np.sum(analytical_pixels)), rel=2e-7)


def test_path_b_grating_derivation_hardware_profile_and_illegal_guards() -> None:
    # 1. Path B grating equation analytic verification (Littrow: phi=0, sin(beta)=m*lam/(2*d))
    optics = GratingOpticsSpec(
        groove_density_lines_per_mm=1200.0,
        diffraction_order=1,
        focal_length_m=0.5,
        f_number=6.5,
        reference_wavelength_nm=500.0,
        included_deviation_deg=0.0,
        entrance_slit_um=50.0,
        exit_slit_um=None,
        slit_height_mm=None,
    )
    derived = derive_grating_spectrometer_parameters(optics)
    d_m = 1e-3 / 1200.0
    expected_sin = 500e-9 / (2.0 * d_m)
    expected_beta = math.asin(expected_sin)
    expected_rld_nm_mm = (d_m * math.cos(expected_beta) / 0.5) * 1e6
    assert derived.reciprocal_linear_dispersion_nm_per_mm.value == pytest.approx(
        expected_rld_nm_mm, rel=1e-9
    )
    assert derived.estimated_fwhm_nm.source == "physics_estimated"
    assert derived.estimated_fwhm_nm.is_assumption is True
    assert derived.geometric_etendue_m2_sr.source == "unknown"
    assert derived.geometric_etendue_m2_sr.value is None

    # 2. Optional SR-500i + R928 + SR430 profile loads without fabricating exit_slit
    hw_cfg = load_virtual_instrument_from_hardware_profile(
        _PROFILE_YAML, grating=2, band_nm=(746.0, 754.0), n_channels=41
    )
    assert hw_cfg.exit_slit_um.source == "unknown"
    assert hw_cfg.exit_slit_um.value is None
    assert hw_cfg.exit_slit_dial_mark == "10"
    assert hw_cfg.ilsf_fwhm_nm.source == "physics_estimated"
    assert hw_cfg.ilsf_fwhm_nm.is_assumption
    assert hw_cfg.dark_rate_counts_s.valid_wavelength_nm == (200.0, 900.0)
    cap = assess_instrument_capabilities(hw_cfg)
    assert cap.capability_level == "broadened_shape_only"
    assert cap.can_claim_calibrated_counts is False
    assert "exit_slit_um_uncalibrated_dial_mark" in cap.missing_for_absolute_counts

    # Graceful degradation on real spectrum (never fabricates absolute counts)
    src = _make_gaussian_line_spectrum(center_nm=750.39, lo_nm=744.0, hi_nm=756.0)
    obs_deg = observe_steady_spectrum_with_virtual_instrument(src, hw_cfg)
    assert obs_deg.output_capability == "broadened_shape_only"
    assert obs_deg.calibrated_absolute_counts is False

    # R928 cutoff rejects 912.3 nm
    with pytest.raises(ValueError, match="exceeds instrument valid_wavelength_nm"):
        load_virtual_instrument_from_hardware_profile(
            _PROFILE_YAML, grating=2, band_nm=(750.0, 912.3)
        )

    # 3. Illegal component combinations & calibrated mode rejection
    with pytest.raises(ValueError, match="cannot specify CCD array electronics"):
        VirtualInstrumentConfig(
            config_id="bad-pmt-ccd",
            label="Invalid",
            mode="parametric",
            kind="scanning_monochromator",
            band_min_nm=745.0,
            band_max_nm=755.0,
            read_noise_std_counts=TrackedParameter(value=3.0, unit="counts", source="user_defined"),
        )
    with pytest.raises(ValueError, match="requires_transient_source=True"):
        VirtualInstrumentConfig(
            config_id="bad-iccd",
            label="Invalid ICCD",
            mode="parametric",
            kind="gated_intensified_array",
            band_min_nm=745.0,
            band_max_nm=755.0,
            requires_transient_source=False,
            gate_width_s=TrackedParameter(value=10e-6, unit="s", source="user_defined"),
            intensifier_gain=TrackedParameter(
                value=10.0, unit="counts/photoelectron", source="user_defined"
            ),
        )
    with pytest.raises(ValueError, match="mode='calibrated' requires"):
        VirtualInstrumentConfig(
            config_id="bad-cal",
            label="Unreviewed Cal",
            mode="calibrated",
            kind="array_spectrometer",
            band_min_nm=745.0,
            band_max_nm=755.0,
            ilsf_fwhm_nm=TrackedParameter(value=0.10, unit="nm", source="user_defined"),
        )

    presets = builtin_virtual_instrument_presets(hardware_profile_yaml=_PROFILE_YAML)
    assert len(presets) >= 5


class _TwoStateRateProvider(TransientRateMatrixProvider):
    @property
    def state_ids(self) -> tuple[str, ...]:
        return ("g", "u")

    def rate_matrix_s(
        self, electron_temperature_eV: float, electron_density_m3: float
    ) -> np.ndarray:
        k_ex = 1.0e-15 * math.exp(-2.0 / max(electron_temperature_eV, 0.1))
        a_rad = 2.0e5
        r_ex = electron_density_m3 * k_ex
        return np.array([[-r_ex, a_rad], [r_ex, -a_rad]], dtype=np.float64)


def test_shared_iccd_gate_quadrature_catches_narrow_pulse_between_old_nodes() -> None:
    width_s = 50e-6
    half_pulse_s = 0.10e-6
    peak_s = 18.7e-6
    knots = np.asarray([0.0, peak_s - half_pulse_s, peak_s, peak_s + half_pulse_s, width_s])

    def triangular(t_s: np.ndarray) -> np.ndarray:
        return np.maximum(1.0 - np.abs((t_s - peak_s) / half_pulse_s), 0.0)[:, None]

    old_nodes, _ = np.polynomial.legendre.leggauss(7)
    assert not np.any(triangular(0.5 * width_s * (old_nodes + 1.0)))
    nodes, weights = np.polynomial.legendre.leggauss(5)
    integral, _, panels, error = integrate_transient_gate(
        triangular,
        t_a=0.0, t_b=width_s, drive_knots=knots, gl_fracs=0.5 * (nodes + 1.0),
        gl_norm_weights=0.5 * weights, output_size=1, baseline=0.0,
        adaptive=True, max_panels=16, rtol=1e-5,
    )
    assert integral[0] == pytest.approx(half_pulse_s, rel=1e-12, abs=0.0)
    assert panels >= 8 and error < 1e-12
    with pytest.raises(ValueError, match="panel budget"):
        integrate_transient_gate(
            triangular,
            t_a=0.0, t_b=width_s, drive_knots=knots, gl_fracs=0.5 * (nodes + 1.0),
            gl_norm_weights=0.5 * weights, output_size=1, baseline=0.0,
            adaptive=True, max_panels=4, rtol=1e-5,
        )


def _two_state_iccd_setup() -> tuple[AtomicSnapshot, VirtualInstrumentConfig]:
    snap = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synth-2state-v1",
        sources=(
            SourceRecord(
                source_id="synth-2state",
                source_version="test",
                access_date=date(2026, 12, 14),
                source_hash="sha256:" + "1" * 64,
                license_status=LicenseStatus.REVIEWED,
            ),
        ),
        levels=(
            AtomicLevel(
                level_id="g",
                species="Ar I",
                display_name="g",
                energy_eV=0.0,
                degeneracy=1,
                source_id="synth-2state",
            ),
            AtomicLevel(
                level_id="u",
                species="Ar I",
                display_name="u",
                energy_eV=13.5,
                degeneracy=3,
                source_id="synth-2state",
            ),
        ),
        transitions=(
            Transition(
                transition_id="t1",
                lower_level_id="g",
                upper_level_id="u",
                wavelength_nm=750.39,
                wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=2.0e5,
                source_id="synth-2state",
            ),
        ),
    )

    iccd_cfg = VirtualInstrumentConfig(
        config_id="iccd-gate-50us",
        label="Gated ICCD 50us",
        mode="parametric",
        kind="gated_intensified_array",
        band_min_nm=748.0,
        band_max_nm=752.0,
        n_channels=80,
        requires_transient_source=True,
        ilsf_fwhm_nm=TrackedParameter(value=0.15, unit="nm", source="user_defined"),
        relative_response=SpectralCurveSpec(wavelength_nm=(740.0, 760.0), values=(1.0, 1.0)),
        conversion_counts_m2_sr_per_joule=TrackedParameter(
            value=1e4, unit="counts m^2 sr / J", source="user_defined"
        ),
        gate_delay_s=TrackedParameter(value=30e-6, unit="s", source="user_defined"),
        gate_width_s=TrackedParameter(value=50e-6, unit="s", source="user_defined"),
        intensifier_gain=TrackedParameter(
            value=20.0, unit="counts/photoelectron", source="user_defined"
        ),
        dark_rate_counts_s=TrackedParameter(value=10.0, unit="counts/s", source="user_defined"),
        read_noise_std_counts=TrackedParameter(value=3.0, unit="counts", source="user_defined"),
        full_well_counts=TrackedParameter(value=1e6, unit="counts", source="user_defined"),
        adc_bits=16,
    )
    return snap, iccd_cfg


class _FastRelaxation:
    state_ids = ("g", "u")

    def rate_matrix_s(self, electron_temperature_eV: float, electron_density_m3: float):
        return np.array([[-1.0, 1e8], [1.0, -1e8]], dtype=np.float64)


@pytest.mark.parametrize("method", ["Radau", "BDF"])
def test_iccd_resolves_fast_relaxation_under_a_constant_drive(method: str) -> None:
    snap, iccd = _two_state_iccd_setup()
    gate_s = 1e-3
    total = 1e20
    decay_rate = 1e8 + 1.0
    steady_upper = total / decay_rate
    initial_upper = 1e18
    drive = TransientPlasmaDrive(
        time_s=(0.0, gate_s), electron_temperature_eV=(1.0, 1.0),
        electron_density_m3=(1e16, 1e16), neutral_argon_density_m3=total, line_of_sight_m=0.05,
    )
    cfg = iccd.model_copy(update={
        "gate_delay_s": TrackedParameter(value=0.0, unit="s", source="user_defined"),
        "gate_width_s": TrackedParameter(value=gate_s, unit="s", source="user_defined"),
        "dark_rate_counts_s": TrackedParameter(value=0.0, unit="counts/s", source="ideal"),
    })
    signals = []
    for upper in (initial_upper, steady_upper):
        solution = solve_transient_cr(
            _FastRelaxation(), drive, initial_populations_m3=(total - upper, upper),
            eval_times_s=(0.0, gate_s), method=method,
        )
        obs = observe_transient_solution_with_virtual_instrument(
            solution, snap, line_of_sight_m=drive.line_of_sight_m, config=cfg,
        )
        signals.append(float(np.sum(obs.expected_observation)))
        if upper == initial_upper:
            assert obs.temporal_quadrature_panel_count is not None
            assert obs.temporal_quadrature_panel_count > 2
    transient_area = (initial_upper - steady_upper) * -math.expm1(-decay_rate * gate_s) / decay_rate
    expected_ratio = 1.0 + transient_area / (steady_upper * gate_s)
    assert signals[0] / signals[1] == pytest.approx(expected_ratio, rel=1e-6)


def test_virtual_pmt_resolves_stiff_relaxation_under_a_constant_drive() -> None:
    atomic, _ = _two_state_iccd_setup()
    gate_s, initial_upper, total = 1e-3, 1e18, 1e20
    decay_rate = 1e8 + 1.0
    steady_upper = total / decay_rate
    drive = TransientPlasmaDrive(
        time_s=(0.0, gate_s), electron_temperature_eV=(1.0, 1.0),
        electron_density_m3=(1e16, 1e16), neutral_argon_density_m3=total, line_of_sight_m=0.05,
    )
    preset = next(cfg for cfg in builtin_virtual_instrument_presets()
                  if cfg.config_id == "pmt-mcs-transient-v08")
    config = VirtualInstrumentConfig.model_validate({
        **preset.model_dump(), "band_min_nm": 750.35, "band_max_nm": 750.43,
        "n_channels": 2, "acquired_windows": 1, "bin_count": 1,
        "gate_delay_s": TrackedParameter(value=0.0, unit="s", source="ideal"),
        "bin_width_s": TrackedParameter(value=gate_s, unit="s", source="user_defined"),
        "dark_rate_counts_s": TrackedParameter(value=0.0, unit="counts/s", source="ideal"),
    })
    counts = []
    for upper in (initial_upper, steady_upper):
        solution = solve_transient_cr(
            _FastRelaxation(), drive, initial_populations_m3=(total - upper, upper),
            eval_times_s=(0.0, gate_s), method="Radau",
        )
        prediction = observe_transient_solution_with_virtual_instrument(
            solution, atomic, line_of_sight_m=drive.line_of_sight_m, config=config,
        )
        assert prediction.native_transient_sr430 is not None
        counts.append(float(np.sum(prediction.expected_observation)))
    area = (initial_upper - steady_upper) * -math.expm1(-decay_rate * gate_s) / decay_rate
    reference_ratio = 1.0 + area / (steady_upper * gate_s)
    assert counts[0] / counts[1] == pytest.approx(reference_ratio, rel=1e-6)


def test_steady_vs_transient_semantic_isolation_and_iccd_gating() -> None:
    snap, iccd_cfg = _two_state_iccd_setup()
    drive = TransientPlasmaDrive(
        time_s=(0.0, 20e-6, 100e-6, 200e-6),
        electron_temperature_eV=(1.0, 3.0, 3.0, 0.8),
        electron_density_m3=(1e16, 2e18, 2e18, 1e16),
        neutral_argon_density_m3=1.0e20,
        line_of_sight_m=0.05,
    )
    sol = solve_transient_cr(
        _TwoStateRateProvider(), drive, initial_populations_m3=(1.0e20, 0.0),
        eval_times_s=np.linspace(0.0, 200e-6, 41), method="Radau",
    )

    # Steady-state spectrum MUST reject transient-only ICCD config
    steady_src = _make_gaussian_line_spectrum()
    with pytest.raises(ValueError, match="requires a transient plasma source"):
        observe_steady_spectrum_with_virtual_instrument(steady_src, iccd_cfg)

    # Transient solution MUST work on ICCD config and reject steady array config
    obs_iccd = observe_transient_solution_with_virtual_instrument(
        sol, snap, line_of_sight_m=0.05, config=iccd_cfg
    )
    assert obs_iccd.temporal_regime == "transient_gated"
    assert float(np.max(obs_iccd.expected_observation)) > 0.0
    assert obs_iccd.temporal_quadrature_panel_count is not None
    assert obs_iccd.temporal_quadrature_panel_count >= 2
    assert obs_iccd.temporal_quadrature_relative_error_estimate is not None
    assert obs_iccd.temporal_quadrature_relative_error_estimate <= 1e-5
    assert obs_iccd.iccd_readout is not None
    well = float(np.max(obs_iccd.expected_observation)) / 2.0
    curved = iccd_cfg.model_copy(update={
        "full_well_counts": TrackedParameter(value=well, unit="counts", source="user_defined"),
        "adc_bits": 8, "nonlinearity_curvature": 0.25,
    })
    measured = observe_transient_solution_with_virtual_instrument(
        sol, snap, line_of_sight_m=0.05, config=curved, random_seed=41,
    )
    readout = measured.iccd_readout
    assert readout is not None and readout.sampled_readout is not None
    np.testing.assert_array_equal(
        readout.expected_full_well_mask, measured.expected_observation >= well,
    )
    assert np.any(readout.expected_full_well_mask)
    rng = np.random.default_rng(41)
    primary = readout.expected_primary_photoelectrons
    raw = 20.0 * rng.poisson(primary) + rng.normal(0.0, 3.0, size=primary.shape)
    clipped = np.clip(raw / well, 0.0, 1.0)
    codes = np.rint((clipped + 0.25 * clipped * (1.0 - clipped)) * 255.0)
    np.testing.assert_allclose(measured.sampled_observation, codes * well / 255.0)
    np.testing.assert_array_equal(readout.sampled_readout.saturated_mask, raw >= well)
    np.testing.assert_allclose(readout.linear_variance_counts2, 400.0 * primary + 9.0)
    no_dark = curved.model_copy(update={
        "dark_rate_counts_s": TrackedParameter(value=0.0, unit="counts/s", source="ideal"),
    })
    signal_only = observe_transient_solution_with_virtual_instrument(
        sol, snap, line_of_sight_m=0.05, config=no_dark,
    )
    np.testing.assert_allclose(measured.expected_observation - signal_only.expected_observation,
                               20.0 * 10.0 * 50e-6, atol=1e-5, rtol=0.0)
    jittered = curved.model_copy(update={
        "trigger_jitter_sigma_s": TrackedParameter(value=1e-6, unit="s", source="user_defined"),
    })
    with pytest.raises(ValueError, match="not yet supported"):
        VirtualInstrumentConfig.model_validate(jittered.model_dump())
    with pytest.raises(ValueError, match="not yet supported"):
        observe_transient_solution_with_virtual_instrument(
            sol, snap, line_of_sight_m=0.05, config=jittered,
        )

    steady_arr = VirtualInstrumentConfig(
        config_id="steady-only",
        label="Steady",
        mode="parametric",
        kind="array_spectrometer",
        band_min_nm=748.0,
        band_max_nm=752.0,
    )
    with pytest.raises(ValueError, match="transient observation requires kind"):
        observe_transient_solution_with_virtual_instrument(
            sol, snap, line_of_sight_m=0.05, config=steady_arr
        )


def test_v08e_two_axis_batch_sweep_reuse_and_leakage_detection() -> None:
    phys = tuple(
        PhysicalSweepCondition(physical_group_id=f"pg-{i}", parameters={"amp": 5.0 + i * 2.0})
        for i in range(5)
    )
    insts = (
        VirtualInstrumentConfig(
            config_id="inst-narrow",
            label="Narrow",
            mode="parametric",
            kind="array_spectrometer",
            band_min_nm=746.0,
            band_max_nm=754.0,
            n_channels=60,
            ilsf_fwhm_nm=TrackedParameter(value=0.10, unit="nm", source="user_defined"),
        ),
        VirtualInstrumentConfig(
            config_id="inst-broad",
            label="Broad",
            mode="parametric",
            kind="array_spectrometer",
            band_min_nm=746.0,
            band_max_nm=754.0,
            n_channels=60,
            ilsf_fwhm_nm=TrackedParameter(value=0.40, unit="nm", source="user_defined"),
        ),
    )
    calls = 0

    def _synth(cond: PhysicalSweepCondition) -> SpectrumV2:
        nonlocal calls
        calls += 1
        return _make_gaussian_line_spectrum(amplitude=cond.parameters["amp"])

    sweep = run_two_axis_virtual_sweep(
        dataset_id="v08e-test",
        physical_conditions=phys,
        instrument_configs=insts,
        synthesize_physical_spectrum=_synth,
    )
    assert calls == 5
    assert sweep.physical_synthesis_count == 5
    assert sweep.total_observations == 10
    assert sweep.leakage_audit.passed is True

    # Tampering one record's split to leak a physical group across splits MUST be caught
    tampered = list(sweep.records)
    other_split = (
        DatasetRole.BLIND_TEST
        if tampered[0].split is DatasetRole.DEVELOPMENT
        else DatasetRole.DEVELOPMENT
    )
    tampered[0] = tampered[0].model_copy(update={"split": other_split})
    bad_audit = audit_virtual_sweep_leakage(tuple(tampered))
    assert bad_audit.passed is False
    assert len(bad_audit.group_overlap_pairs) >= 1
    assert len(bad_audit.emergent_hash_overlap_pairs) >= 1

    assert not audit_virtual_sweep_leakage(()).passed
    near = tampered[0].model_copy(update={
        "physical_group_id": "close-but-different-group",
        "physical_parameters": {"amp": phys[0].parameters["amp"] * (1.0 + 1e-10)},
        "emergent_sha256": "sha256:" + "1" * 64,
    })
    overlap = audit_virtual_sweep_leakage((near, sweep.records[0]))
    assert not overlap.passed
    assert not overlap.group_overlap_pairs and not overlap.emergent_hash_overlap_pairs
    assert overlap.near_duplicate_pairs and overlap.observation_overlap_pairs


def test_v08f_all_six_sensitivity_studies_and_v08g_ml_benchmark() -> None:
    # V08-F: 6 executable studies
    c1 = analyze_resolution_blending_sensitivity((0.05, 0.25, 0.60))
    assert c1[0].lines_resolved is True
    assert c1[-1].valley_to_peak_ratio > c1[0].valley_to_peak_ratio
    assert c1[-1].fisher_condition_number > c1[0].fisher_condition_number

    c2 = analyze_response_tilt_temperature_bias((1.0, 0.7, 0.4))
    assert abs(c2[0].relative_bias) < 0.02
    assert abs(c2[-1].relative_bias) > abs(c2[1].relative_bias) > abs(c2[0].relative_bias)

    c3 = analyze_temporal_gate_width_information_loss((10e-6, 100e-6, 300e-6))
    assert c3[0].peak_gate_average_fraction > c3[-1].peak_gate_average_fraction
    assert c3[0].decay_contrast_ratio > c3[-1].decay_contrast_ratio

    c4 = analyze_noise_level_precision_sensitivity((0.005, 0.10), (2.0, 15.0))
    low_snr = next(p for p in c4 if p.exposure_s == 0.005 and p.read_noise_std_counts == 15.0)
    hi_snr = next(p for p in c4 if p.exposure_s == 0.10 and p.read_noise_std_counts == 2.0)
    assert hi_snr.texc_crlb_rel_std < low_snr.texc_crlb_rel_std

    c5 = analyze_instrument_plasma_parameter_coupling()
    assert c5.synthetic_experiment_design_only is True
    assert c5.real_instrument_operating_recommendation is False
    assert c5.variance_inflation_factor > 1.0
    assert c5.max_plasma_instrument_abs_corr > 0.5

    c6 = analyze_band_information_comparison()
    assert c6[0].effective_rank == 1
    assert c6[-1].effective_rank == 2
    assert c6[-1].log_det_fisher > c6[1].log_det_fisher

    # V08-G: instrument-conditioned ML vs blind ML vs traditional physics inversion
    bench = run_v08_instrument_conditioned_benchmark(seed=20261214, n_train=60, n_eval=20)
    assert bench.conditioned_instrument_shift_rmse < 0.35 * bench.blind_instrument_shift_rmse
    assert bench.conditioned_mismatch_rejection_rate >= 0.85
    assert bench.conditioned_report.passed_all_gates is True
    assert bench.blind_report.passed_all_gates is False


def test_v08_review_hardening_c1_c2_c3_r1_to_r7() -> None:
    from pydantic import ValidationError

    # C1 & R1: ICCD adaptive grid removes +7.5 pm undersampling; pmt_mcs_time_resolved works
    drive = TransientPlasmaDrive(
        time_s=(0.0, 20e-6, 100e-6, 200e-6),
        electron_temperature_eV=(1.0, 3.0, 3.0, 0.8),
        electron_density_m3=(1e16, 2e18, 2e18, 1e16),
        neutral_argon_density_m3=1.0e20,
        line_of_sight_m=0.05,
    )
    sol = solve_transient_cr(
        _TwoStateRateProvider(),
        drive,
        initial_populations_m3=np.array([1.0e20, 0.0], dtype=np.float64),
        eval_times_s=np.linspace(0.0, 200e-6, 41),
        method="Radau",
    )

    def _snap_at(wl_nm: float) -> AtomicSnapshot:
        return AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id=f"s-{wl_nm:.4f}",
            sources=(
                SourceRecord(
                    source_id="src",
                    source_version="test",
                    access_date=date(2026, 12, 14),
                    source_hash="sha256:" + "1" * 64,
                    license_status=LicenseStatus.REVIEWED,
                ),
            ),
            levels=(
                AtomicLevel(
                    level_id="g",
                    species="Ar I",
                    display_name="g",
                    energy_eV=0.0,
                    degeneracy=1,
                    source_id="src",
                ),
                AtomicLevel(
                    level_id="u",
                    species="Ar I",
                    display_name="u",
                    energy_eV=13.5,
                    degeneracy=3,
                    source_id="src",
                ),
            ),
            transitions=(
                Transition(
                    transition_id="t1",
                    lower_level_id="g",
                    upper_level_id="u",
                    wavelength_nm=wl_nm,
                    wavelength_medium=WavelengthMedium.VACUUM,
                    einstein_a_s=2.0e5,
                    source_id="src",
                ),
            ),
        )

    iccd_cfg = VirtualInstrumentConfig(
        config_id="iccd-c1",
        label="ICCD C1",
        mode="parametric",
        kind="gated_intensified_array",
        band_min_nm=748.0,
        band_max_nm=752.0,
        n_channels=80,
        requires_transient_source=True,
        ilsf_fwhm_nm=TrackedParameter(value=0.15, unit="nm", source="user_defined"),
        relative_response=SpectralCurveSpec(wavelength_nm=(740.0, 760.0), values=(1.0, 1.0)),
        conversion_counts_m2_sr_per_joule=TrackedParameter(
            value=1e4, unit="counts m^2 sr / J", source="user_defined"
        ),
        gate_delay_s=TrackedParameter(value=30e-6, unit="s", source="user_defined"),
        gate_width_s=TrackedParameter(value=50e-6, unit="s", source="user_defined"),
        intensifier_gain=TrackedParameter(
            value=20.0, unit="counts/photoelectron", source="user_defined"
        ),
        dark_rate_counts_s=TrackedParameter(value=0.0, unit="counts/s", source="user_defined"),
        read_noise_std_counts=TrackedParameter(value=0.0, unit="counts", source="user_defined"),
        full_well_counts=TrackedParameter(value=1e7, unit="counts", source="user_defined"),
        adc_bits=24,
    )
    obs_a = observe_transient_solution_with_virtual_instrument(
        sol, _snap_at(750.3900), line_of_sight_m=0.05, config=iccd_cfg, random_seed=7
    )
    obs_b = observe_transient_solution_with_virtual_instrument(
        sol, _snap_at(750.3975), line_of_sight_m=0.05, config=iccd_cfg
    )
    sum_a = float(np.sum(obs_a.expected_observation))
    sum_b = float(np.sum(obs_b.expected_observation))
    assert math.isclose(sum_a, sum_b, rel_tol=0.02)
    assert obs_a.sampled_observation is not None
    assert obs_a.iccd_readout is not None
    primary = obs_a.iccd_readout.expected_primary_photoelectrons
    np.testing.assert_allclose(obs_a.iccd_readout.linear_variance_counts2, 20.0**2 * primary)
    photoelectrons = np.random.default_rng(7).poisson(primary)
    adc_levels = (1 << 24) - 1
    expected_codes = np.rint(np.minimum(20.0 * photoelectrons, 1e7) * adc_levels / 1e7)
    np.testing.assert_allclose(obs_a.sampled_observation, expected_codes * (1e7 / adc_levels))

    # pmt_mcs_time_resolved end-to-end on TransientCRSolution (R8)
    mcs_cfg = VirtualInstrumentConfig(
        config_id="mcs-tr",
        label="MCS Transient",
        mode="parametric",
        kind="pmt_mcs_time_resolved",
        band_min_nm=750.0,
        band_max_nm=750.8,
        n_channels=5,
        requires_transient_source=True,
        ilsf_fwhm_nm=TrackedParameter(value=0.20, unit="nm", source="user_defined"),
        collection_etendue_m2_sr=TrackedParameter(
            value=1e-12, unit="m^2 sr", source="user_defined"
        ),
        optical_transmission=TrackedParameter(
            value=0.3, unit="dimensionless", source="user_defined"
        ),
        quantum_efficiency=SpectralCurveSpec(wavelength_nm=(740.0, 760.0), values=(0.5, 0.5)),
        bin_width_s=TrackedParameter(value=40e-6, unit="s", source="user_defined"),
        bin_count=4,
        acquired_windows=2,
        dark_rate_counts_s=TrackedParameter(value=10.0, unit="counts/s", source="user_defined"),
        maximum_linear_rate_counts_s=TrackedParameter(
            value=1e9, unit="counts/s", source="user_defined"
        ),
        grating_index=2,
        entrance_slit_um=TrackedParameter(value=50.0, unit="um", source="user_defined"),
        exit_slit_um=TrackedParameter(value=100.0, unit="um", source="user_defined"),
    )
    obs_mcs = observe_transient_solution_with_virtual_instrument(
        sol, _snap_at(750.3900), line_of_sight_m=0.05, config=mcs_cfg, random_seed=11
    )
    assert obs_mcs.temporal_regime == "transient_gated"
    assert obs_mcs.expected_observation.shape == (5, 4)
    assert obs_mcs.native_transient_sr430 is not None
    shifted_mcs = mcs_cfg.model_copy(update={
        "band_min_nm": 747.0, "band_max_nm": 747.8,
        "wavelength_offset_nm": TrackedParameter(value=3.0, unit="nm", source="preset"),
    })
    obs_shifted_mcs = observe_transient_solution_with_virtual_instrument(
        sol, _snap_at(750.3900), line_of_sight_m=0.05, config=shifted_mcs,
    )
    np.testing.assert_allclose(obs_shifted_mcs.expected_observation, obs_mcs.expected_observation)

    # C2 & C3: mode="calibrated" checks ALL TrackedParameter fields & synthetic executor refuses it
    cal_p = lambda v, u: TrackedParameter(  # noqa: E731
        value=v, unit=u, source="calibrated", is_assumption=False, reviewed=True
    )
    with pytest.raises(ValidationError, match="ilsf_fwhm_end_nm"):
        VirtualInstrumentConfig(
            config_id="cal-bad-end",
            label="Bad Cal",
            mode="calibrated",
            kind="array_spectrometer",
            band_min_nm=745.0,
            band_max_nm=755.0,
            wavelength_offset_nm=cal_p(0.0, "nm"),
            ilsf_fwhm_nm=cal_p(0.15, "nm"),
            ilsf_fwhm_end_nm=TrackedParameter(
                value=0.25, unit="nm", source="user_defined", is_assumption=True
            ),
            ilsf_lorentz_fraction=cal_p(0.0, "dimensionless"),
            gate_delay_s=cal_p(0.0, "s"),
            trigger_jitter_sigma_s=cal_p(0.0, "s"),
            dark_rate_counts_s=cal_p(5.0, "counts/s"),
        )

    cal_full = VirtualInstrumentConfig(
        config_id="cal-full",
        label="Full Cal",
        mode="calibrated",
        kind="array_spectrometer",
        band_min_nm=746.0,
        band_max_nm=754.0,
        n_channels=40,
        wavelength_offset_nm=cal_p(0.0, "nm"),
        ilsf_fwhm_nm=cal_p(0.15, "nm"),
        ilsf_lorentz_fraction=cal_p(0.0, "dimensionless"),
        relative_response=SpectralCurveSpec(
            wavelength_nm=(740.0, 760.0),
            values=(1.0, 1.0),
            source="calibrated",
            is_assumption=False,
            reviewed=True,
        ),
        conversion_counts_m2_sr_per_joule=cal_p(1e4, "counts m^2 sr / J"),
        exposure_s=cal_p(0.05, "s"),
        gate_delay_s=cal_p(0.0, "s"),
        trigger_jitter_sigma_s=cal_p(0.0, "s"),
        dark_rate_counts_s=cal_p(5.0, "counts/s"),
        read_noise_std_counts=cal_p(2.0, "counts"),
        full_well_counts=cal_p(1e5, "counts"),
        adc_bits=16,
    )
    assert assess_instrument_capabilities(cal_full).can_claim_calibrated_counts is True
    with pytest.raises(ValueError, match="cannot execute mode='calibrated'"):
        observe_steady_spectrum_with_virtual_instrument(_make_gaussian_line_spectrum(), cal_full)

    # R3: Path B etendue stays unknown when monochromator exit_slit absent, uses min(w_in, w_out)
    d_mono_no_exit = derive_grating_spectrometer_parameters(
        GratingOpticsSpec(
            groove_density_lines_per_mm=1200.0,
            focal_length_m=0.5,
            f_number=6.5,
            reference_wavelength_nm=500.0,
            entrance_slit_um=50.0,
            slit_height_mm=2.0,
        )
    )
    assert d_mono_no_exit.geometric_etendue_m2_sr.source == "unknown"
    d_mono_both = derive_grating_spectrometer_parameters(
        GratingOpticsSpec(
            groove_density_lines_per_mm=1200.0,
            focal_length_m=0.5,
            f_number=6.5,
            reference_wavelength_nm=500.0,
            entrance_slit_um=100.0,
            exit_slit_um=25.0,
            slit_height_mm=2.0,
        )
    )
    assert d_mono_both.geometric_etendue_m2_sr.value == pytest.approx(
        (25e-6 * 2e-3) * (math.pi / (4.0 * 6.5**2)), rel=1e-9
    )

    # R4 & R5: reject negative detector params and bool coercion
    with pytest.raises(ValidationError):
        TrackedParameter(value=True, unit="nm", source="user_defined")
    with pytest.raises(ValidationError, match="read_noise_std_counts"):
        VirtualInstrumentConfig(
            config_id="neg-rn",
            label="Neg RN",
            mode="parametric",
            kind="array_spectrometer",
            band_min_nm=745.0,
            band_max_nm=755.0,
            read_noise_std_counts=TrackedParameter(
                value=-1.0, unit="counts", source="user_defined"
            ),
        )
    with pytest.raises(ValidationError, match="quantum_efficiency"):
        VirtualInstrumentConfig(
            config_id="bad-qe",
            label="Bad QE",
            mode="parametric",
            kind="scanning_monochromator",
            band_min_nm=745.0,
            band_max_nm=755.0,
            quantum_efficiency=SpectralCurveSpec(wavelength_nm=(740.0, 760.0), values=(1.5, 1.5)),
        )

    # R7: degraded relative_spectral_shape with flat PMT QE weights by lambda / (hc)
    wl_m = np.linspace(700.0, 860.0, 3201) * 1e-9
    sig_m = 0.02e-9
    # Two equal-energy-radiance lines at 710 nm and 850 nm
    rad = (
        np.exp(-0.5 * ((wl_m - 710e-9) / sig_m) ** 2)
        + np.exp(-0.5 * ((wl_m - 850e-9) / sig_m) ** 2)
    )
    two_eq = spectrum_v2(
        _RawSpec(
            wavelength_m=wl_m,
            spectral_density_W_m2_sr_m=rad,
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
        ),
        grid=SpectralGridDeclaration(
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
            spectral_density_unit=SpectralDensityUnit.PER_METRE,
        ),
    )
    rel_pmt = VirtualInstrumentConfig(
        config_id="pmt-rel-qe",
        label="PMT Relative",
        mode="parametric",
        kind="scanning_monochromator",
        band_min_nm=705.0,
        band_max_nm=855.0,
        n_channels=301,
        ilsf_fwhm_nm=TrackedParameter(value=0.40, unit="nm", source="user_defined"),
        quantum_efficiency=SpectralCurveSpec(wavelength_nm=(700.0, 860.0), values=(0.2, 0.2)),
    )
    obs_rel = observe_steady_spectrum_with_virtual_instrument(two_eq, rel_pmt)
    assert obs_rel.output_capability == "relative_spectral_shape"
    ax_nm = obs_rel.observation_axis_m * 1e9
    p710 = float(obs_rel.expected_observation[np.argmin(np.abs(ax_nm - 710.0))])
    p850 = float(obs_rel.expected_observation[np.argmin(np.abs(ax_nm - 850.0))])
    assert p850 / p710 == pytest.approx(850.0 / 710.0, rel=0.02)

