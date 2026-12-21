"""V0.12-D independent validation, repeated recovery and performance benchmarks."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from arspectwin.infer.unified_problem import ParameterSpec
from arspectwin.instrument.general import build_generic_silicon_oes_model
from arspectwin.kinetics.coupled_cr import _build_coupled_cr_system_cached
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.coupled_cr_experiment import (
    CoupledCRExperimentSpec,
    coupled_cr_experiment_identity,
    make_coupled_cr_observation,
)
from arspectwin.simulate.coupled_cr_forward import CoupledCRPeriod
from arspectwin.simulate.coupled_cr_inversion import solve_coupled_cr_inversion
from arspectwin.simulate.coupled_cr_timeline import CoupledCRExposureWindow
from arspectwin.simulate.coupled_cr_validation import (
    ValidationBasis,
    _two_level_dataset,
    benchmark_coupled_cr_timeline,
    make_validation_evidence,
    run_repeated_recovery_trials,
    run_validation_benchmark_suite,
)
from arspectwin.spectra.lines import _cached_voigt_profile


def _instrument():
    return build_generic_silicon_oes_model(
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1.0e7,
        ilsf_fwhm_m=0.5e-9,
        dark_rate_counts_s=0.5,
        read_noise_std_counts=0.0,
        full_well_counts=1.0e9,
        wavelength_min_m=300.0e-9,
        wavelength_max_m=800.0e-9,
        pixel_count=32,
        adc_bits=32,
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def _steady_spec() -> CoupledCRExperimentSpec:
    return CoupledCRExperimentSpec(
        experiment_id="v012d-steady",
        dataset=_two_level_dataset(),
        process_ids=("up",),
        radiative_ids=("down",),
        mode="steady",
        periods=(CoupledCRPeriod(2.2, 1.0e17, duration_s=0.0),),
        totals_m3=(("He", 1.0e18),),
        boundary="closed",
        wavelength_m=tuple(np.linspace(300.0e-9, 800.0e-9, 1001)),
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.01,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=_instrument(),
    )


def _temperature_spec() -> ParameterSpec:
    return ParameterSpec(
        name="electron_temperature_eV", unit="eV", role="free", value=2.1,
        lower=1.3, upper=3.2, transform="log", scale=1.0,
    )


def _density_fixed() -> ParameterSpec:
    return ParameterSpec(
        name="electron_density_m3", unit="m-3", role="fixed", value=1.0e17,
    )


def test_independent_validation_suite_and_evidence_level_guard() -> None:
    suite = run_validation_benchmark_suite()
    assert suite.all_synthetic_or_reference_passed is True
    assert suite.experimental_validation == "not_run_blocked"
    assert {item.benchmark_id for item in suite.items} == {
        "two_level_analytic",
        "three_level_cascade_analytic",
        "open_closed_boundary",
        "extreme_rates_time_scales",
        "charge_particle_conservation",
        "exposure_integration_count_balance",
    }
    for item in suite.items:
        assert item.passed is True
        assert item.evidence_level == "E2"
        assert item.basis is ValidationBasis.INDEPENDENT_REFERENCE
        if "relative_error" in item.metrics:
            assert item.metrics["relative_error"] < 1e-8
        else:
            assert item.max_abs_error is not None and item.max_abs_error < 1e-7
    with pytest.raises(ValueError, match="cannot claim E5"):
        make_validation_evidence(
            ValidationBasis.SAME_MODEL_SYNTHETIC, claimed_level="E5",
        )
    with pytest.raises(ValueError, match="experimental validation"):
        make_validation_evidence(ValidationBasis.EXPERIMENTAL)
    with pytest.raises(ValueError, match="experimental validation"):
        make_validation_evidence(
            ValidationBasis.EXPERIMENTAL, approval_record_id="fake-record",
        )
    synthetic = make_validation_evidence(ValidationBasis.SAME_MODEL_SYNTHETIC)
    assert synthetic.evidence_level == "E3"
    assert synthetic.synthetic_only is True


def test_performance_benchmark_reuses_cache_without_changing_results() -> None:
    dataset = _two_level_dataset()
    report = benchmark_coupled_cr_timeline(
        dataset,
        process_ids=("up",),
        radiative_ids=("down",),
        periods=(
            CoupledCRPeriod(2.0, 1.0e17, duration_s=0.5),
            CoupledCRPeriod(2.0, 0.0, duration_s=0.5),
        ),
        sample_times_s=(0.0, 0.5, 1.0),
        initial_population_m3=(1.0, 0.0),
        exposures=(CoupledCRExposureWindow(0.0, 1.0),),
        boundary="closed",
        wavelength_m=np.linspace(300.0e-9, 800.0e-9, 1001),
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=_instrument(),
        repeats=3,
    )
    assert report.state_count == 2
    assert report.process_count == 1
    assert report.transition_count == 1
    assert report.time_sample_count == 3
    assert report.pixel_count == 32
    assert report.wavelength_count == 1001
    assert report.repeats == 3
    assert report.cold_seconds > 0.0
    assert report.warm_seconds_per_repeat > 0.0
    assert report.speedup > 0.0
    assert report.peak_memory_bytes > 0
    assert report.identical_results is True
    assert report.result_sha256.startswith("sha256:")
    assert report.evidence.basis is ValidationBasis.HELD_OUT_CONDITION
    assert report.evidence.evidence_level == "E3"
    assert _build_coupled_cr_system_cached.cache_info().hits > 0
    assert _cached_voigt_profile.cache_info().hits > 0


def test_repeated_recovery_trials_report_statistics_and_identity() -> None:
    spec = _steady_spec()
    truth = {"electron_temperature_eV": 2.2, "electron_density_m3": 1.0e17}
    report = run_repeated_recovery_trials(
        spec,
        problem_id_prefix="v012d-recovery",
        parameter_specs=(_temperature_spec(), _density_fixed()),
        truth_physical=truth,
        seeds=(11, 12, 13),
        max_evaluations=120,
        relative_solution_tolerance=1e-4,
    )
    assert report.sample_size == 3
    assert report.seeds == (11, 12, 13)
    assert 0.0 <= report.rejection_rate <= 1.0
    assert report.evidence.basis is ValidationBasis.SAME_MODEL_SYNTHETIC
    assert report.evidence.evidence_level == "E3"
    assert report.evidence.experimental_validation == "not_run_blocked"
    assert "unknown" in report.unknown_uncertainty_note.casefold()
    summary = report.parameter_summary["electron_temperature_eV"]
    assert summary["truth"] == pytest.approx(2.2)
    assert summary["lower_bound"] == pytest.approx(1.3)
    assert summary["upper_bound"] == pytest.approx(3.2)
    assert len(report.trials) == 3
    assert len({trial.observation_digest for trial in report.trials}) == 3
    assert report.predictor_identity["model_id"] == "coupled_cr_steady_v012d-steady"
    assert report.predictor_identity["source_hashes"]["experiment_identity"].startswith(
        "sha256:"
    )
    assert report.generator_identity["spec_identity_sha256"].startswith("sha256:")
    if report.accepted_count:
        assert summary["bias"] is not None
        assert summary["rmse"] is not None and summary["rmse"] >= 0.0
        assert 0.0 <= summary["interval_coverage_fraction"] <= 1.0
        assert summary["accepted_sample_size"] == report.accepted_count
    assert "electron_density_m3" not in report.parameter_summary


def test_generator_identity_mismatch_and_model_mismatch_rejection() -> None:
    spec = _steady_spec()
    truth = {"electron_temperature_eV": 2.2, "electron_density_m3": 1.0e17}
    changed = {"electron_temperature_eV": 2.35, "electron_density_m3": 1.0e17}
    assert (
        coupled_cr_experiment_identity(spec, truth).identity_sha256
        != coupled_cr_experiment_identity(spec, changed).identity_sha256
    )
    observation = make_coupled_cr_observation(
        spec, truth, observation_id="v012d-mismatch", noisy_seed=21,
        noise_model="synthetic_poisson_variance",
    )
    values = np.array(observation.values, copy=True)
    values[0] += 1.0e6
    outlier = dataclasses.replace(
        observation,
        observation_id="v012d-outlier",
        values=values,
        raw_counts=values,
    )
    report = solve_coupled_cr_inversion(
        spec,
        problem_id="v012d-mismatch",
        parameter_specs=(_temperature_spec(), _density_fixed()),
        observation=outlier,
        max_evaluations=120,
    )
    assert report.accepted is False
    assert report.reliability.verdict == "rejected_unreliable_diagnostic"
    assert report.reliability.rejection_reasons
