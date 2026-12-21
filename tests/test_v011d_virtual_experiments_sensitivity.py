"""Synthetic tests for V0.11-D coupled-CR virtual experiments and sensitivity."""

from __future__ import annotations

import dataclasses
from datetime import date

import numpy as np
import pytest

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.infer.uncertainty import UncertaintySourceRecord
from arspectwin.infer.unified_problem import ParameterSpec
from arspectwin.instrument.general import build_generic_silicon_oes_model
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.coupled_cr_experiment import (
    CoupledCRExperimentSpec,
    evaluate_coupled_cr_experiment,
    make_coupled_cr_observation,
)
from arspectwin.simulate.coupled_cr_forward import CoupledCRPeriod
from arspectwin.simulate.coupled_cr_sensitivity import (
    CoupledCRScanAxis,
    analyze_coupled_cr_sensitivity,
    run_coupled_cr_virtual_experiment_scan,
)
from arspectwin.simulate.coupled_cr_timeline import CoupledCRExposureWindow

_SRC = "synthetic-v011d"


def _dataset(*, constant_rate: bool = False) -> AtomicKineticDataset:
    k1 = (2.0e-17, 2.0e-17, 2.0e-17) if constant_rate else (1.0e-17, 4.0e-17, 16.0e-17)
    k2 = (2.0e-17, 2.0e-17, 2.0e-17) if constant_rate else (4.0e-17, 8.0e-17, 16.0e-17)
    processes = (
        KineticProcess(
            process_id="up1", from_level_id="g", to_level_id="e1", kind="excitation",
            recombination_mechanism=None, quantity="maxwellian_rate", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 2.0, 4.0),
            density_grid_m3=(), values=k1, source_id=_SRC,
        ),
        KineticProcess(
            process_id="up2", from_level_id="g", to_level_id="e2", kind="excitation",
            recombination_mechanism=None, quantity="maxwellian_rate", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 2.0, 4.0),
            density_grid_m3=(), values=k2, source_id=_SRC,
        ),
    )
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=(KineticSpecies(
            species_id="synthetic-He", element="He", atomic_number=2, charge=0,
        ),),
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id="synthetic-v011d",
            sources=(SourceRecord(
                source_id=_SRC, source_version="1", access_date=date(2026, 12, 21),
                source_hash="sha256:" + "d" * 64, license_status=LicenseStatus.REVIEWED,
            ),),
            levels=(
                AtomicLevel(
                    level_id="g", species="synthetic-He", energy_eV=0.0, degeneracy=1,
                    display_name="g", source_id=_SRC,
                ),
                AtomicLevel(
                    level_id="e1", species="synthetic-He", energy_eV=2.0, degeneracy=1,
                    display_name="e1", source_id=_SRC,
                ),
                AtomicLevel(
                    level_id="e2", species="synthetic-He", energy_eV=2.5, degeneracy=1,
                    display_name="e2", source_id=_SRC,
                ),
            ),
            transitions=(
                Transition(
                    transition_id="line1", upper_level_id="e1", lower_level_id="g",
                    wavelength_nm=1239.841984 / 2.0, einstein_a_s=5.0, source_id=_SRC,
                    wavelength_medium=WavelengthMedium.VACUUM,
                ),
                Transition(
                    transition_id="line2", upper_level_id="e2", lower_level_id="g",
                    wavelength_nm=1239.841984 / 2.5, einstein_a_s=10.0, source_id=_SRC,
                    wavelength_medium=WavelengthMedium.VACUUM,
                ),
            ),
        ),
        processes=processes,
    )


def _instrument():
    return build_generic_silicon_oes_model(
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1.0e7,
        ilsf_fwhm_m=0.5e-9,
        dark_rate_counts_s=0.5,
        read_noise_std_counts=2.0,
        full_well_counts=1.0e9,
        wavelength_min_m=300.0e-9,
        wavelength_max_m=800.0e-9,
        pixel_count=64,
        adc_bits=32,
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def _steady_spec(*, constant_rate: bool = False) -> CoupledCRExperimentSpec:
    return CoupledCRExperimentSpec(
        experiment_id="steady-synthetic-three-level",
        dataset=_dataset(constant_rate=constant_rate),
        process_ids=("up1", "up2"),
        radiative_ids=("line1", "line2"),
        mode="steady",
        periods=(CoupledCRPeriod(2.0, 1.0e17, duration_s=0.0),),
        totals_m3=(("He", 1.0e18),),
        boundary="closed",
        wavelength_m=tuple(np.linspace(300.0e-9, 800.0e-9, 1001)),
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.01,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=_instrument(),
    )


def _transient_spec() -> CoupledCRExperimentSpec:
    return CoupledCRExperimentSpec(
        experiment_id="transient-synthetic-three-level",
        dataset=_dataset(),
        process_ids=("up1", "up2"),
        radiative_ids=("line1", "line2"),
        mode="transient",
        periods=(
            CoupledCRPeriod(2.0, 1.0e17, duration_s=0.2),
            CoupledCRPeriod(2.0, 0.0, duration_s=1.0),
        ),
        initial_population_m3=(1.0e18, 0.0, 0.0),
        boundary="closed",
        wavelength_m=tuple(np.linspace(300.0e-9, 800.0e-9, 1001)),
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.01,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=_instrument(),
        exposures=(CoupledCRExposureWindow(0.0, 0.15),),
        sample_times_s=(0.0, 0.15),
    )


def _steady_parameters() -> tuple[ParameterSpec, ...]:
    return (
        ParameterSpec(
            name="electron_temperature_eV", unit="eV", role="free", value=2.2,
            lower=1.2, upper=3.8, transform="log", scale=1.0,
        ),
        ParameterSpec(
            name="electron_density_m3", unit="m-3", role="free", value=1.0e17,
            lower=2.0e16, upper=5.0e17, transform="log", scale=1.0,
        ),
    )


def test_scan_dataset_temperature_density_instrument_pulse_and_failures() -> None:
    spec = _steady_spec()
    axes = (
        CoupledCRScanAxis("electron_temperature_eV", "eV", (1.5, 2.0, 10.0)),
        CoupledCRScanAxis("instrument_exposure_s", "s", (0.5, 1.0)),
    )
    first = run_coupled_cr_virtual_experiment_scan(spec, axes, seed=11)
    second = run_coupled_cr_virtual_experiment_scan(spec, axes, seed=11)
    assert first.dataset_id == second.dataset_id
    np.testing.assert_array_equal(first.expected_counts, second.expected_counts)
    np.testing.assert_array_equal(first.sampled_counts, second.sampled_counts)
    assert first.success_mask.tolist() == [True, True, True, True, False, False]
    assert first.failure_reasons[4] is not None and "outside" in first.failure_reasons[4]
    assert first.expected_counts.shape == (6, 64)
    assert np.all(first.expected_counts[first.success_mask] >= 0.0)
    assert np.all(first.sampled_counts[first.success_mask] >= 0.0)
    assert first.elapsed_s >= 0.0
    assert first.lineage["state_basis_sha256"].startswith("sha256:")
    assert first.lineage["instrument_model_sha256"].startswith("sha256:")
    assert first.lineage["scientific_validation"] == "not_validated"
    other_seed = run_coupled_cr_virtual_experiment_scan(spec, axes, seed=12)
    assert other_seed.dataset_id != first.dataset_id
    np.testing.assert_array_equal(other_seed.expected_counts, first.expected_counts)
    assert not np.array_equal(other_seed.sampled_counts, first.sampled_counts)

    # Initial population and pulse-duration scans on the transient experiment.
    transient = _transient_spec()
    pulse_axes = (
        CoupledCRScanAxis("initial_population_scale", "1", (0.5, 1.0)),
        CoupledCRScanAxis("pulse_duration_s", "s", (0.1, 0.2)),
    )
    pulse_scan = run_coupled_cr_virtual_experiment_scan(transient, pulse_axes, seed=3)
    assert pulse_scan.success_mask.tolist() == [True, True, True, True]
    assert pulse_scan.expected_counts.shape == (4, 64)
    assert np.all(pulse_scan.expected_counts >= 0.0)
    assert not np.allclose(
        pulse_scan.expected_counts[0], pulse_scan.expected_counts[2],
    )


def test_local_sensitivity_line_band_uncertainty_and_bounds() -> None:
    spec = _steady_spec()
    specs = _steady_parameters()
    baseline = {"electron_temperature_eV": 2.2, "electron_density_m3": 1.0e17}
    report = analyze_coupled_cr_sensitivity(
        spec, problem_id="sens-steady", parameter_specs=specs,
        baseline_values=baseline, observation_noise_std_counts=50.0,
        relative_steps=1e-5, line_window_m=5.0e-9, band_count=4,
    )
    assert report.parameter_names == ("electron_temperature_eV", "electron_density_m3")
    assert report.parameter_units == ("eV", "m-3")
    assert report.identifiability.is_data_locally_full_rank is True
    assert report.identifiability.effective_rank == 2
    assert report.identifiability.fisher.correlation_matrix is not None
    assert report.line_transition_ids == ("line1", "line2")
    assert report.line_sensitivity.shape == (2, 2)
    assert np.all(np.isfinite(report.line_sensitivity))
    assert np.all(report.line_sensitivity >= 0.0)
    assert np.any(report.line_sensitivity > 0.0)
    assert report.band_sensitivity.shape == (4, 2)
    assert report.band_bounds_m.shape == (4, 2)
    assert report.observation_noise_status == "quantified_synthetic"
    assert report.uncertainty_budget.sources["observation_statistical_noise"].status == "quantified"
    assert report.uncertainty_budget.sources["atomic_data_uncertainty"].status == "unknown"
    assert report.uncertainty_budget.complete_scientific_uncertainty_quantified is False

    # Step-size robustness and boundary one-sided differentiation.
    smaller = analyze_coupled_cr_sensitivity(
        spec, problem_id="sens-step", parameter_specs=specs,
        baseline_values=baseline, observation_noise_std_counts=50.0,
        relative_steps=1e-4, line_window_m=5.0e-9, band_count=4,
    )
    np.testing.assert_allclose(
        report.identifiability.jacobian_raw,
        smaller.identifiability.jacobian_raw, rtol=5e-3, atol=1e-6,
    )
    at_boundary = analyze_coupled_cr_sensitivity(
        spec, problem_id="sens-bound", parameter_specs=specs,
        baseline_values={"electron_temperature_eV": 1.2, "electron_density_m3": 1.0e17},
        observation_noise_std_counts=50.0, relative_steps=1e-4,
        line_window_m=5.0e-9, band_count=4,
    )
    assert at_boundary.identifiability.jacobian_raw.shape[0] == 64

    # Unknown noise is recorded explicitly, not fabricated.
    unknown = analyze_coupled_cr_sensitivity(
        spec, problem_id="sens-unknown-noise", parameter_specs=specs,
        baseline_values=baseline, observation_noise_std_counts=None,
        line_window_m=5.0e-9, band_count=4,
    )
    assert unknown.observation_noise_status == "unknown_unit_weight"
    assert unknown.uncertainty_budget.sources["observation_statistical_noise"].status == "unknown"
    unknown_source = unknown.uncertainty_budget.sources["observation_statistical_noise"]
    assert unknown_source.parameter_std_physical is None

    # Synthetic uncertainty source override keeps categories separate.
    synthetic_atomic = UncertaintySourceRecord(
        category="atomic_data_uncertainty", status="quantified",
        method="synthetic_test_only", parameter_std_physical={"electron_temperature_eV": 0.05},
        summary_note="synthetic test assumption only",
    )
    with_atomic = analyze_coupled_cr_sensitivity(
        spec, problem_id="sens-atomic", parameter_specs=specs,
        baseline_values=baseline, observation_noise_std_counts=50.0,
        atomic_data_record=synthetic_atomic,
        line_window_m=5.0e-9, band_count=4,
    )
    assert with_atomic.uncertainty_budget.sources["atomic_data_uncertainty"].status == "quantified"
    sources = with_atomic.uncertainty_budget.sources
    assert sources["instrument_calibration_error"].status == "unknown"
    assert sources["observation_statistical_noise"].status == "quantified"


def test_rank_deficiency_is_detected_without_losing_zero_sensitivity_diagnostics() -> None:
    constant = _steady_spec(constant_rate=True)
    specs = _steady_parameters()
    baseline = {"electron_temperature_eV": 2.2, "electron_density_m3": 1.0e17}
    report = analyze_coupled_cr_sensitivity(
        constant, problem_id="sens-rank-deficient", parameter_specs=specs,
        baseline_values=baseline, observation_noise_std_counts=50.0,
        line_window_m=5.0e-9, band_count=4,
    )
    assert report.identifiability.data_effective_rank < 2
    assert report.identifiability.is_data_locally_full_rank is False
    assert report.identifiability.data_fisher.covariance is None
    assert report.identifiability.data_fisher.parameter_standard_deviations is None
    assert report.uncertainty_budget.sources["observation_statistical_noise"].status == "unknown"


def test_experiment_observation_contract_and_parameter_validation() -> None:
    spec = _steady_spec()
    observation = make_coupled_cr_observation(
        spec, {"electron_temperature_eV": 2.0, "electron_density_m3": 1.0e17},
        observation_id="obs-1", noisy_seed=None,
        noise_model="synthetic_poisson_variance",
    )
    assert observation.observation_kind == "array_pixels"
    assert observation.data_origin == "synthetic_simulation"
    assert observation.evidence_level == "E3"
    assert observation.source_provenance["observable"] == "steady_expected_pixel_counts"
    assert observation.source_provenance["value_semantics"] == "expected_counts"
    assert observation.source_provenance["synthetic_test_only"] == "true"
    assert observation.raw_counts is not None
    np.testing.assert_array_equal(observation.raw_counts, observation.values)
    assert observation.variance is not None and np.all(observation.variance > 0.0)
    noisy = make_coupled_cr_observation(
        spec, {"electron_temperature_eV": 2.0, "electron_density_m3": 1.0e17},
        observation_id="obs-noisy", noisy_seed=42,
        noise_model="synthetic_poisson_variance",
    )
    assert noisy.source_provenance["value_semantics"] == "sampled_counts"
    assert not np.array_equal(noisy.values, observation.values)
    transient = _transient_spec()
    transient_obs = make_coupled_cr_observation(
        transient, {"electron_temperature_eV": 2.0, "electron_density_m3": 1.0e17},
        observation_id="obs-transient",
    )
    assert transient_obs.source_provenance["observable"] == "time_gated_expected_pixel_counts"
    assert transient_obs.source_provenance["value_semantics"] == "expected_counts"
    assert transient_obs.source_provenance["exposure_start_s"] == "0"
    with pytest.raises(ValueError, match="unsupported coupled-CR experiment parameter"):
        evaluate_coupled_cr_experiment(spec, {"unknown_parameter": 1.0})
    with pytest.raises(ValueError, match="electron_density_m3 must be finite"):
        evaluate_coupled_cr_experiment(spec, {"electron_density_m3": True})


def test_transient_exposure_parameter_is_rejected_and_window_controls_counts() -> None:
    transient = _transient_spec()
    params = {"electron_temperature_eV": 2.0, "electron_density_m3": 1.0e17}
    with pytest.raises(ValueError, match="instrument_exposure_s is not supported for transient"):
        evaluate_coupled_cr_experiment(
            transient, {**params, "instrument_exposure_s": 0.10},
        )
    failed = run_coupled_cr_virtual_experiment_scan(
        transient,
        (CoupledCRScanAxis("instrument_exposure_s", "s", (0.05, 0.10)),),
        seed=3,
    )
    assert failed.success_mask.tolist() == [False, False]
    assert all(
        reason is not None and "instrument_exposure_s" in reason
        for reason in failed.failure_reasons
    )
    baseline = evaluate_coupled_cr_experiment(transient, params)
    short_window = dataclasses.replace(
        transient,
        exposures=(CoupledCRExposureWindow(0.0, 0.10),),
        sample_times_s=(0.0, 0.10),
    )
    shorter = evaluate_coupled_cr_experiment(short_window, params)
    assert not np.allclose(baseline.expected_counts, shorter.expected_counts)
