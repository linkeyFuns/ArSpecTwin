"""Common physical source, native acquisition axes, and independent count checks."""

from dataclasses import replace
from datetime import date
from math import erfc, sqrt

import numpy as np
import pytest
from scipy.constants import c, h
from scipy.special import ndtr

from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError, ScanAxis, TimeBinSpec
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.sr430 import SR430Configuration, SR430SyntheticCalibration
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    VacuumPlasmaSourceInput,
)
from arspectwin.simulate.scene import (
    SceneSpec,
    execute_scene,
    observe_scene,
    synthesize_scene,
    synthesize_vacuum_plasma_spectra,
    vacuum_plasma_sources,
)
from arspectwin.simulate.scene_observation import (
    ArraySceneAcquisition,
    ArraySceneObservation,
    SR430SceneAcquisition,
    SR430SceneObservation,
    observe_exit_spectrum,
)

VACUUM = WavelengthMedium.VACUUM


def source_input(center_nm: float = 620.123, **changes) -> VacuumPlasmaSourceInput:
    atomic = AtomicSnapshot(
        schema_version="1.0.0", snapshot_id="synthetic-vacuum-doublet",
        sources=(SourceRecord(
            source_id="synthetic_fixture", source_version="1.0.0",
            access_date=date(2026, 12, 12), source_hash="sha256:" + "1" * 64,
            license_status="unknown",
        ),),
        levels=(
            AtomicLevel(level_id="lower", species="Ar I", display_name="Lower",
                        energy_eV=0, degeneracy=1, source_id="synthetic_fixture"),
            AtomicLevel(level_id="upper", species="Ar I", display_name="Upper",
                        energy_eV=2, degeneracy=3, source_id="synthetic_fixture"),
        ),
        transitions=(Transition(
            transition_id="synthetic-line", upper_level_id="upper", lower_level_id="lower",
            wavelength_nm=center_nm, wavelength_medium=VACUUM, einstein_a_s=1e6,
            source_id="synthetic_fixture",
        ),),
    )
    parameters = dict(
        wavelength_min_nm=619.0, wavelength_max_nm=621.0, neutral_argon_density_m3=1e17,
        photon_energy_convention="level_energy_difference", broadening_mode="manual",
        intrinsic_gaussian_sigma_pm=8.0,
    )
    parameters.update(changes)
    return VacuumPlasmaSourceInput(
        parameters=BroadbandForwardParameters(**parameters), neutral_snapshot=atomic,
        source_bounds_m=(619.0 * 1e-9, 621.0 * 1e-9), sampling_fwhm_m=0.060e-9,
    )


def _spec(source: VacuumPlasmaSourceInput, *, scan: bool = False) -> SceneSpec:
    return SceneSpec(
        run_id="620000000001" if scan else "620000000002",
        sources=vacuum_plasma_sources(source), wavelength_medium=VACUUM, transfer="optically_thin",
        observation="sr430_scan_expected_counts" if scan else "array_expected_counts",
        evidence="simulation_assumption_only",
    )


def test_shared_vacuum_synthesis_preserves_explicit_level_energy_contract() -> None:
    inputs = source_input()
    native, intrinsic, emergent = synthesize_vacuum_plasma_spectra(inputs)
    historical = synthesize_scene(_spec(inputs), inputs)
    assert intrinsic.grid.photon_energy_convention.value == "level_energy_difference"
    assert historical.intrinsic.grid.photon_energy_convention.value == "level_energy_difference"
    np.testing.assert_array_equal(intrinsic.wavelength_m, historical.intrinsic.wavelength_m)
    np.testing.assert_array_equal(
        intrinsic.spectral_density, native.radiance.thin_density_W_m2_sr_m,
    )
    np.testing.assert_array_equal(emergent.spectral_density, historical.emergent.spectral_density)

    unsupported = source_input(photon_energy_convention="hc_over_tabulated_wavelength")
    with pytest.raises(ValueError, match="requires the level-energy convention"):
        synthesize_vacuum_plasma_spectra(unsupported)
    with pytest.raises(ValueError, match="requires the level-energy convention"):
        synthesize_scene(_spec(unsupported), unsupported)


def _array() -> ArraySceneAcquisition:
    return ArraySceneAcquisition(instrument=GeneralSpectrometerConfig(
        schema_version="1.0.0", model_id="synthetic-array", simulation_assumption_only=True,
        wavelength_medium=VACUUM, wavelength_min_nm=619.5, wavelength_max_nm=620.5,
        pixel_count=40, ilsf_wavelength_nm=(619.0, 621.0), ilsf_fwhm_nm=(0.06, 0.06),
        ilsf_lorentz_fraction=(0.0, 0.0), response_wavelength_nm=(619.0, 621.0),
        relative_response=(1.0, 1.0), exposure_s=0.3, conversion_counts_m2_sr_per_joule=3e5,
        dark_rate_counts_s=7.0, read_noise_std_counts=2.0, full_well_counts=1e5,
        adc_bits=24, nonlinearity_curvature=0.0, bad_pixel_indices=(0,),
    ))


def _scan() -> SR430SceneAcquisition:
    config = SR430Configuration(
        instrument_id="synthetic-sr430", grating=2, entrance_slit_m=50e-6,
        exit_slit_m=100e-6, counting_settings_id="synthetic-pmt",
    )
    calibration = SR430SyntheticCalibration(
        configuration=config, response_axis=ScanAxis(np.array([619, 621]) * 1e-9, VACUUM),
        quantum_efficiency=(0.5, 0.5), collection_etendue_m2_sr=1e-14,
        monochromator_passband_m=0.08e-9, monochromator_transmission=0.25,
        wavelength_offset_m=0.005e-9, dark_rate_counts_s=7.0,
        maximum_linear_rate_counts_s=1e6,
    )
    return SR430SceneAcquisition(
        setpoints=ScanAxis(np.array([620.03, 620.12]) * 1e-9, VACUUM),
        time_bins=TimeBinSpec(0.01, 10, time_zero_s=-0.05),
        acquired_windows=(2, 3), configuration=config, calibration=calibration,
        synthetic_test_only=True, random_seed=7,
    )


def test_same_exit_spectrum_flows_to_array_and_scan() -> None:
    inputs = source_input()
    array_spec, scan_spec = _spec(inputs), _spec(inputs, scan=True)
    source = synthesize_scene(array_spec, inputs)
    array = observe_scene(array_spec, source, _array())
    scan = observe_scene(scan_spec, source, _scan())
    assert array.spectrum is scan.spectrum
    assert execute_scene(scan_spec, inputs, acquisition=_scan()).spectrum.emergent_sha256 == (
        array.spectrum.emergent_sha256
    )
    assert isinstance(array.observation, ArraySceneObservation)
    assert array.observation.pixel_edges_m.size == 41
    assert array.observation.native.bad_pixel_mask[0]
    np.testing.assert_array_equal(
        array.observation.conditional_linear_variance_counts2,
        array.observation.native.expected_linear_counts + 4,
    )
    assert isinstance(scan.observation, SR430SceneObservation)
    assert scan.observation.configuration_sha256 != array.observation.configuration_sha256
    model = scan.observation.acquisition
    assert model.calibration is not None
    nm = model.setpoints.center_wavelengths_m + model.calibration.wavelength_offset_m
    # Integrate the exactly piecewise-linear sampled energy density times vacuum wavelength,
    # using the analytic integral of each quadratic segment instead of the SR430 Gauss rule.
    rates = []
    for center in nm:
        lo, hi = center - 0.04e-9, center + 0.04e-9
        wavelengths = source.emergent.wavelength_m
        x = np.concatenate(([lo], wavelengths[(lo < wavelengths) & (wavelengths < hi)], [hi]))
        y = np.interp(x, wavelengths, source.emergent.spectral_density)
        integral = np.dot(np.diff(x), (2*x[:-1] + x[1:])*y[:-1] + (x[:-1] + 2*x[1:])*y[1:])/6
        rate_scale = model.calibration.collection_etendue_m2_sr * 0.25 * 0.5 / (h * c)
        rates.append(integral * rate_scale)
    raw = scan.observation.native
    np.testing.assert_allclose(raw.live_time_s, [0.2, 0.3], rtol=1e-15)
    # The quadrature nodes are formed at an absolute wavelength near 620 nm.
    # Scale the rounding allowance to the 8 pm source width, including the tail.
    coordinate_rtol = 64 * np.spacing(nm[-1]) / 8e-12
    np.testing.assert_allclose(raw.signal_rate_counts_s, rates, rtol=coordinate_rtol)
    np.testing.assert_allclose(raw.expected_counts_per_bin, (np.array(rates) + 7) * 0.01)
    np.testing.assert_allclose(raw.expected_raw_counts, (np.array(rates) + 7) * raw.live_time_s)
    np.testing.assert_array_equal(raw.conditional_poisson_variance_counts2, raw.expected_raw_counts)
    np.testing.assert_array_equal(raw.sampled_raw_counts, np.random.default_rng(7).poisson(
        raw.expected_raw_counts,
    ))


def test_scan_scene_has_no_array_dependency(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected_array(*args, **kwargs):
        pytest.fail("scan should not evaluate an array observation")

    monkeypatch.setattr(
        "arspectwin.simulate.broadband_forward.simulate_general_spectrometer", unexpected_array,
    )
    monkeypatch.setattr(
        "arspectwin.simulate.scene_observation.simulate_general_spectrometer", unexpected_array,
    )
    inputs = source_input()
    assert isinstance(
        execute_scene(_spec(inputs, scan=True), inputs, acquisition=_scan()).observation,
        SR430SceneObservation,
    )


def test_scene_rejects_inconsistent_instrument_binding() -> None:
    inputs = source_input()
    scan_spec = _spec(inputs, scan=True)
    spectrum = synthesize_scene(scan_spec, inputs)
    scan = _scan()
    with pytest.raises(ScanAcquisitionBlockedError, match="sr430_calibration_required"):
        observe_scene(scan_spec, spectrum, replace(scan, synthetic_test_only=False))
    with pytest.raises(ScanAcquisitionBlockedError, match="sr430_calibration_required"):
        observe_scene(scan_spec, spectrum, replace(scan, calibration=None))
    with pytest.raises(ValueError, match="configuration differ"):
        observe_scene(scan_spec, spectrum, replace(scan, configuration=replace(
            scan.configuration, counting_settings_id="unbound",
        )))
    with pytest.raises(ValueError, match="outside the source or calibration domain"):
        observe_scene(scan_spec, spectrum, replace(
            scan, setpoints=ScanAxis(np.array([619e-9, 620e-9]), VACUUM),
        ))
    with pytest.raises(ValueError, match="wavelength media differ"):
        observe_scene(scan_spec, spectrum, replace(
            scan, setpoints=replace(scan.setpoints, wavelength_medium=WavelengthMedium.AIR),
        ))
    with pytest.raises(ValueError, match="observation mode differs"):
        observe_scene(scan_spec, spectrum, _array())
    bad_source = scan_spec.sources[0].model_copy(update={"role": "asserted_instrument"})
    with pytest.raises(ValueError, match="atomic source roles"):
        synthesize_scene(scan_spec.model_copy(update={"sources": (bad_source,)}), inputs)


def test_finite_window_preserves_outside_center_wings_and_ilsf_inflow() -> None:
    inputs = source_input(center_nm=620.52)
    spec = _spec(inputs)
    array = _array()
    padded = synthesize_scene(spec, inputs)
    clipped = synthesize_scene(spec, replace(inputs, source_bounds_m=(619.5e-9, 620.5e-9)))
    padded_result = observe_scene(spec, padded, array).observation
    clipped_result = observe_scene(spec, clipped, array).observation
    assert isinstance(padded_result, ArraySceneObservation)
    assert isinstance(clipped_result, ArraySceneObservation)
    assert padded.native.lines.transitions[0].wavelength_nm > 620.5
    assert clipped.native.radiance.thin_total_W_m2_sr > 0
    assert clipped.native.radiance.thin_total_W_m2_sr < padded.native.radiance.thin_total_W_m2_sr
    # Analytic accumulated line area in the clipped source window (center remains outside).
    center = 620.52e-9
    sigma = 8e-12
    clipped_fraction = ndtr((620.5e-9 - center) / sigma) - ndtr((619.5e-9 - center) / sigma)
    radiance = padded.native.lines.radiance_W_m2_sr[0]
    assert clipped.native.radiance.finite_window_line_radiance_W_m2_sr == pytest.approx(
        radiance * clipped_fraction, rel=1e-10,
    )
    dark = array.instrument.dark_rate_counts_s * array.instrument.exposure_s
    counts = padded_result.native.expected_linear_counts - dark
    clipped_counts = clipped_result.native.expected_linear_counts - dark
    assert counts.sum() > clipped_counts.sum() > 0
    # Padded source boundaries are > 100 source sigmas away. Gaussian convolution
    # therefore reduces to the closed form without relevant truncation at those boundaries.
    sigma_ilsf = 0.06e-9 / np.sqrt(8 * np.log(2))
    combined = np.hypot(sigma, sigma_ilsf)
    reference_pixels = np.diff(ndtr((padded_result.pixel_edges_m - center) / combined))
    reference_counts = reference_pixels * (radiance * array.instrument.exposure_s
                                            * array.instrument.conversion_counts_m2_sr_per_joule)
    padded_l1 = np.sum(np.abs(counts - reference_counts))
    clip_l1 = np.sum(np.abs(clipped_counts - reference_counts))
    assert padded_l1 < clip_l1
    # The known finite-window reference is reported by the source solver independently of ILSF.
    assert padded.native.radiance.line_quadrature_relative_error < 1e-3


def test_lorentz_area_and_disjoint_source_segments_on_one_pixel_grid() -> None:
    inputs = source_input(
        center_nm=620.52, intrinsic_gaussian_sigma_pm=0, intrinsic_lorentz_hwhm_pm=20,
    )
    spec = _spec(inputs)
    spectrum = synthesize_scene(spec, inputs)
    source = spectrum.emergent
    lo, hi = inputs.source_bounds_m
    center, gamma = 620.52e-9, 20e-12
    fraction = (np.arctan((hi - center) / gamma) - np.arctan((lo - center) / gamma)) / np.pi
    assert spectrum.native.radiance.finite_window_line_radiance_W_m2_sr == pytest.approx(
        fraction * spectrum.native.lines.radiance_W_m2_sr[0], rel=1e-13,
    )

    base = _array().instrument
    array = ArraySceneAcquisition(instrument=base.model_copy(update={
        "ilsf_lorentz_fraction": (0.05, 0.05),
    }))
    full = observe_scene(spec, spectrum, array).observation
    assert isinstance(full, ArraySceneObservation)
    segment_mask = source.wavelength_m < 620.25e-9
    # Split the source contributions using the original grid and its quadrature weights.
    # Both segment responses target all pixels. Dark counts are added only once.
    segments = [
        observe_exit_spectrum(replace(source, spectral_density=np.where(mask,
                              source.spectral_density, 0.0)), array)
        for mask in (segment_mask, ~segment_mask)
    ]
    first, second = segments
    assert isinstance(first, ArraySceneObservation) and isinstance(second, ArraySceneObservation)
    np.testing.assert_array_equal(first.pixel_edges_m, second.pixel_edges_m)
    dark = base.dark_rate_counts_s * base.exposure_s
    reconstructed = (
        first.native.expected_linear_counts + second.native.expected_linear_counts - dark
    )
    expected = full.native.expected_linear_counts
    accumulated_rounding = 16 * source.wavelength_m.size * np.finfo(float).eps
    np.testing.assert_allclose(reconstructed, expected, rtol=accumulated_rounding)


@pytest.mark.parametrize("z_lo", [7.5, 8.1])
def test_window_on_far_gaussian_tail_uses_positive_reference(z_lo: float) -> None:
    center, sigma = 620.0 * 1e-9, 8.0 * 1e-12
    lo = center + z_lo * sigma
    hi = center + (z_lo + 0.01) * sigma
    inputs = replace(source_input(center_nm=620.0), source_bounds_m=(lo, hi))
    source = synthesize_scene(_spec(inputs), inputs).native
    fraction = 0.5 * (
        erfc((lo - center) / (sqrt(2) * sigma)) - erfc((hi - center) / (sqrt(2) * sigma))
    )
    reference = fraction * source.lines.radiance_W_m2_sr[0]
    assert source.radiance.finite_window_line_radiance_W_m2_sr == pytest.approx(
        reference, rel=1e-12, abs=0,
    )
    assert source.radiance.thin_total_W_m2_sr == pytest.approx(reference, rel=1e-8, abs=0)
