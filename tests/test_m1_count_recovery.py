from __future__ import annotations

from datetime import date

import numpy as np

from arspectwin.infer import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
    fit_wls_multistart,
    make_m1_log_expected_count_forward,
)
from arspectwin.instrument import GaussianLineInstrumentOperator, GeneralSpectrometerModel
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.spectra import atomic_m1_line_radiance


def _problem() -> tuple[
    AtomicSnapshot,
    tuple[Transition, ...],
    GeneralSpectrometerModel,
    GaussianLineInstrumentOperator,
]:
    source = SourceRecord(
        source_id="synthetic-source",
        source_version="test-only",
        access_date=date(2026, 9, 13),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    levels = (
        AtomicLevel(
            level_id="lower",
            species="synthetic",
            display_name="lower",
            energy_eV=0.0,
            degeneracy=1,
            source_id=source.source_id,
        ),
        AtomicLevel(
            level_id="upper-a",
            species="synthetic",
            display_name="upper a",
            energy_eV=2.0,
            degeneracy=3,
            source_id=source.source_id,
        ),
        AtomicLevel(
            level_id="upper-b",
            species="synthetic",
            display_name="upper b",
            energy_eV=3.0,
            degeneracy=5,
            source_id=source.source_id,
        ),
    )
    transitions = (
        Transition(
            transition_id="line-a",
            upper_level_id="upper-a",
            lower_level_id="lower",
            wavelength_nm=504.0,
            wavelength_medium=WavelengthMedium.AIR,
            einstein_a_s=2.0e6,
            source_id=source.source_id,
        ),
        Transition(
            transition_id="line-b",
            upper_level_id="upper-b",
            lower_level_id="lower",
            wavelength_nm=506.0,
            wavelength_medium=WavelengthMedium.AIR,
            einstein_a_s=3.0e6,
            source_id=source.source_id,
        ),
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-snapshot",
        sources=(source,),
        levels=levels,
        transitions=transitions,
    )
    instrument = GeneralSpectrometerModel(
        model_id="synthetic-flat-gaussian",
        wavelength_medium=WavelengthMedium.AIR,
        pixel_edges_m=np.linspace(500e-9, 510e-9, 101),
        ilsf_wavelength_m=np.array([500e-9, 510e-9]),
        ilsf_fwhm_m=np.array([0.2e-9, 0.2e-9]),
        ilsf_lorentz_fraction=np.zeros(2),
        response_wavelength_m=np.array([500e-9, 510e-9]),
        response=np.ones(2),
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1.0e12,
        dark_rate_counts_s=0.1,
        read_noise_std_counts=3.0,
        full_well_counts=1.0e12,
        adc_bits=24,
        bad_pixel_indices=(3,),
    )
    operator = GaussianLineInstrumentOperator.from_model(
        instrument,
        np.array([transition.wavelength_nm * 1e-9 for transition in transitions]),
    )
    return snapshot, transitions, instrument, operator


def test_m1_expected_count_forward_recovers_three_positive_parameters() -> None:
    snapshot, transitions, instrument, operator = _problem()
    truth = np.array([1.5, 2.0e10, 0.05e-9])
    lines = atomic_m1_line_radiance(
        snapshot,
        transitions,
        excitation_temperature_eV=truth[0],
        total_upper_column_density_m2=truth[1],
    )
    observation = operator.expected_linear_counts(
        lines.integrated_line_radiance_W_m2_sr,
        truth[2],
    )
    mask = detector_count_fit_mask(observation, instrument)
    model = make_m1_log_expected_count_forward(
        snapshot,
        transitions,
        operator,
        fit_mask=mask,
    )
    initial = np.array(
        [
            [0.8, 1.0e9, 0.03e-9],
            [1.2, 1.0e11, 0.12e-9],
            [2.7, 1.0e10, 0.08e-9],
        ]
    )
    result = fit_wls_multistart(
        observation[mask],
        np.full(np.count_nonzero(mask), 1.0),
        model,
        initial_points=np.log(initial),
        parameter_scales=np.ones(3),
        bounds=(np.log([0.5, 1.0e8, 0.01e-9]), np.log([3.0, 1.0e12, 0.2e-9])),
        relative_solution_tolerance=1e-5,
    )
    assert result.successful_attempts == 3
    assert result.best_parameters is not None
    np.testing.assert_allclose(np.exp(result.best_parameters), truth, rtol=1e-6)


def test_m1_expected_count_forward_recovers_with_fixed_known_width() -> None:
    snapshot, transitions, _, operator = _problem()
    truth = np.array([1.5, 2.0e10, 0.05e-9])
    lines = atomic_m1_line_radiance(
        snapshot,
        transitions,
        excitation_temperature_eV=truth[0],
        total_upper_column_density_m2=truth[1],
    )
    observation = operator.expected_linear_counts(
        lines.integrated_line_radiance_W_m2_sr,
        truth[2],
    )
    model = make_m1_log_expected_count_forward(
        snapshot,
        transitions,
        operator,
        fixed_intrinsic_gaussian_sigma_m=truth[2],
    )
    result = fit_wls_multistart(
        observation,
        np.ones(observation.shape),
        model,
        initial_points=np.log([[0.8, 1.0e9], [2.7, 1.0e11]]),
        parameter_scales=np.ones(2),
        bounds=(np.log([0.5, 1.0e8]), np.log([3.0, 1.0e12])),
        relative_solution_tolerance=1e-5,
    )
    assert result.best_parameters is not None
    np.testing.assert_allclose(np.exp(result.best_parameters), truth[:2], rtol=1e-6)


def test_m1_expected_count_forward_rejects_invalid_fixed_width() -> None:
    snapshot, transitions, _, operator = _problem()
    for invalid in (0.0, np.nan):
        try:
            make_m1_log_expected_count_forward(
                snapshot,
                transitions,
                operator,
                fixed_intrinsic_gaussian_sigma_m=invalid,
            )
        except ValueError as error:
            assert "fixed intrinsic Gaussian sigma" in str(error)
        else:
            raise AssertionError("invalid fixed width was accepted")


def test_detector_count_fit_mask_excludes_saturation_bad_and_cosmic_pixels() -> None:
    _, _, instrument, _ = _problem()
    counts = np.zeros(100)
    counts[2] = instrument.full_well_counts
    cosmic = np.zeros(100, dtype=np.bool_)
    cosmic[4] = True
    mask = detector_count_fit_mask(counts, instrument, cosmic_ray_mask=cosmic)
    assert not mask[2]
    assert not mask[3]
    assert not mask[4]
    assert np.count_nonzero(mask) == 97


def test_detector_count_fit_mask_prefers_explicit_stored_masks() -> None:
    _, _, instrument, _ = _problem()
    counts = np.zeros(100)
    saturated = np.zeros(100, dtype=np.bool_)
    bad = np.zeros(100, dtype=np.bool_)
    saturated[5] = True
    bad[6] = True

    mask = detector_count_fit_mask(
        counts,
        instrument,
        saturated_mask=saturated,
        bad_pixel_mask=bad,
    )

    assert not mask[5]
    assert not mask[6]
    assert mask[3]
    assert np.count_nonzero(mask) == 98


def test_detector_count_standard_deviation_includes_shot_read_and_quantization() -> None:
    _, _, instrument, _ = _problem()
    counts = np.array([0.0, 16.0])
    sigma = detector_count_standard_deviation_counts(counts, instrument)
    quantization_step = instrument.full_well_counts / (2**instrument.adc_bits - 1)
    expected_variance = counts + instrument.read_noise_std_counts**2 + (
        quantization_step**2 / 12.0
    )
    np.testing.assert_allclose(sigma**2, expected_variance)
