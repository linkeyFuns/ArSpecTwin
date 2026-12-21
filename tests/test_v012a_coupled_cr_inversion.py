"""Synthetic validation of V0.12-A coupled-CR parameter inversion and archives."""

from __future__ import annotations

import dataclasses
import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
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
    make_coupled_cr_observation,
)
from arspectwin.simulate.coupled_cr_forward import CoupledCRPeriod
from arspectwin.simulate.coupled_cr_inversion import (
    solve_coupled_cr_inversion,
    validate_coupled_cr_inversion_artifact,
    write_coupled_cr_inversion_artifact,
)
from arspectwin.simulate.coupled_cr_timeline import CoupledCRExposureWindow

_SRC = "synthetic-v012a"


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
            snapshot_id="synthetic-v012a",
            sources=(SourceRecord(
                source_id=_SRC, source_version="1", access_date=date(2026, 12, 21),
                source_hash="sha256:" + "e" * 64, license_status=LicenseStatus.REVIEWED,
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
        read_noise_std_counts=0.0,
        full_well_counts=1.0e9,
        wavelength_min_m=300.0e-9,
        wavelength_max_m=800.0e-9,
        pixel_count=32,
        adc_bits=32,
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def _steady_spec(*, constant_rate: bool = False) -> CoupledCRExperimentSpec:
    return CoupledCRExperimentSpec(
        experiment_id="steady-synthetic-v012a",
        dataset=_dataset(constant_rate=constant_rate),
        process_ids=("up1", "up2"),
        radiative_ids=("line1", "line2"),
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


def _transient_spec() -> CoupledCRExperimentSpec:
    return CoupledCRExperimentSpec(
        experiment_id="transient-synthetic-v012a",
        dataset=_dataset(),
        process_ids=("up1", "up2"),
        radiative_ids=("line1", "line2"),
        mode="transient",
        periods=(
            CoupledCRPeriod(2.2, 1.0e17, duration_s=0.2),
            CoupledCRPeriod(2.2, 0.0, duration_s=1.0),
        ),
        initial_population_m3=(1.0e18, 0.0, 0.0),
        boundary="closed",
        wavelength_m=tuple(np.linspace(300.0e-9, 800.0e-9, 1001)),
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.01,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=_instrument(),
        exposures=(CoupledCRExposureWindow(0.2, 1.2),),
        sample_times_s=(0.0, 0.2, 1.2),
    )


def _temperature_spec() -> ParameterSpec:
    return ParameterSpec(
        name="electron_temperature_eV", unit="eV", role="free", value=2.2,
        lower=1.3, upper=3.7, transform="log", scale=1.0,
    )


def _density_spec() -> ParameterSpec:
    return ParameterSpec(
        name="electron_density_m3", unit="m-3", role="free", value=1.0e17,
        lower=2.5e16, upper=4.5e17, transform="log", scale=1.0,
    )


def test_steady_noise_free_single_and_multiparameter_recovery_with_multistart(
    tmp_path: Path,
) -> None:
    spec = _steady_spec()
    true_t = 2.55
    true_n = 1.25e17
    single_obs = make_coupled_cr_observation(
        spec, {"electron_temperature_eV": true_t, "electron_density_m3": true_n},
        observation_id="steady-single", noisy_seed=None,
        noise_model="noise_free_uniform",
    )
    single = solve_coupled_cr_inversion(
        spec, problem_id="steady-single", parameter_specs=(
            _temperature_spec().model_copy(update={"value": 2.3}),
            _density_spec().model_copy(update={"role": "fixed", "value": true_n}),
        ),
        observation=single_obs, max_evaluations=120,
        relative_solution_tolerance=1e-5,
    )
    assert single.result.status == "converged"
    assert single.accepted is True
    assert single.reliability.verdict == "reliable_under_model_assumptions"
    assert single.result.estimated_physical is not None
    assert single.result.estimated_physical["electron_temperature_eV"] == pytest.approx(
        true_t, rel=2e-2,
    )
    assert single.result.degrees_of_freedom == 31
    assert single.confidence_intervals_1sigma_physical is not None

    multi_obs = make_coupled_cr_observation(
        spec, {"electron_temperature_eV": true_t, "electron_density_m3": true_n},
        observation_id="steady-multi", noisy_seed=None,
        noise_model="noise_free_uniform",
    )
    multi = solve_coupled_cr_inversion(
        spec, problem_id="steady-multi",
        parameter_specs=(_temperature_spec(), _density_spec()),
        observation=multi_obs,
        additional_starts_physical=((1.8, 2.0e17), (3.0, 6.0e16)),
        max_evaluations=180, relative_solution_tolerance=1e-5,
    )
    assert multi.result.status == "converged"
    assert multi.accepted is True
    assert multi.result.estimated_physical is not None
    assert multi.result.estimated_physical["electron_temperature_eV"] == pytest.approx(
        true_t, rel=2e-2,
    )
    assert multi.result.estimated_physical["electron_density_m3"] == pytest.approx(
        true_n, rel=5e-2,
    )
    assert len(multi.result.attempts) == 3
    assert multi.identifiability.is_data_locally_full_rank is True
    assert multi.confidence_intervals_1sigma_physical is not None
    low, high = multi.confidence_intervals_1sigma_physical["electron_temperature_eV"]
    assert low < true_t < high
    assert "inverse crime" in multi.inverse_crime_notice.casefold()

    written = write_coupled_cr_inversion_artifact(multi, tmp_path / "steady-artifact")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "synthetic_recovery_only"
    assert manifest["evidence_level"] == "E3"
    assert manifest["claim_scope"] == "synthetic_recovery_only"
    assert manifest["scientific_validation"] == "not_validated"
    assert manifest["accepted"] is True
    assert "inverse crime" in manifest["inverse_crime_notice"].casefold()
    assert manifest["validation_scope"] == "same_model_synthetic_cycle"
    validated = validate_coupled_cr_inversion_artifact(tmp_path / "steady-artifact")
    assert validated.problem_id == "steady-multi"
    assert validated.accepted and validated.evidence_level == "E3"
    with pytest.raises(FileExistsError):
        write_coupled_cr_inversion_artifact(multi, tmp_path / "steady-artifact")
    manifest["evidence_level"] = "E5"
    written.manifest_path.write_text(json.dumps(manifest), encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="synthetic E3"):
        validate_coupled_cr_inversion_artifact(tmp_path / "steady-artifact")
    manifest["evidence_level"] = "E3"
    manifest["array_sha256"]["values"] = "sha256:" + "0" * 64
    written.manifest_path.write_text(json.dumps(manifest), encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="array digest mismatch"):
        validate_coupled_cr_inversion_artifact(tmp_path / "steady-artifact")


def test_steady_noisy_recovery_confidence_and_model_mismatch_diagnostic() -> None:
    spec = _steady_spec()
    true_t = 2.55
    true_n = 1.25e17
    noisy_obs = make_coupled_cr_observation(
        spec, {"electron_temperature_eV": true_t, "electron_density_m3": true_n},
        observation_id="steady-noisy", noisy_seed=31415,
        noise_model="synthetic_poisson_variance",
    )
    report = solve_coupled_cr_inversion(
        spec, problem_id="steady-noisy",
        parameter_specs=(_temperature_spec(), _density_spec()),
        observation=noisy_obs,
        additional_starts_physical=((2.0, 1.5e17),),
        max_evaluations=180, relative_solution_tolerance=1e-4,
        validation_scope="independent_condition_test",
    )
    assert report.result.status == "converged"
    assert report.validation_scope == "independent_condition_test"
    assert "E3" in report.inverse_crime_notice
    assert report.result.estimated_physical is not None
    assert report.result.estimated_physical["electron_temperature_eV"] == pytest.approx(
        true_t, rel=5e-2,
    )
    assert report.result.estimated_physical["electron_density_m3"] == pytest.approx(
        true_n, rel=1.5e-1,
    )
    assert report.result.residuals_valid is not None
    assert report.result.whitened_residuals is not None
    assert report.identifiability.is_data_locally_full_rank is True
    assert report.uncertainty_budget.sources["observation_statistical_noise"].status == "quantified"
    # Localized outlier produces a model-mismatch diagnostic rather than silent acceptance.
    values = np.array(noisy_obs.values, copy=True)
    values[0] += 1.0e6
    outlier_obs = dataclasses.replace(
        noisy_obs,
        observation_id="steady-outlier",
        values=values,
        raw_counts=values,
    )
    mismatch = solve_coupled_cr_inversion(
        spec, problem_id="steady-mismatch",
        parameter_specs=(_temperature_spec(), _density_spec()),
        observation=outlier_obs, max_evaluations=160,
    )
    assert mismatch.reliability.verdict == "rejected_unreliable_diagnostic"
    assert mismatch.accepted is False
    assert mismatch.reliability.rejection_reasons
    assert mismatch.confidence_intervals_1sigma_physical is None


def test_time_resolved_gated_inversion_and_scope_distinction(tmp_path: Path) -> None:
    spec = _transient_spec()
    true_t = 2.4
    true_n = 1.3e17
    obs = make_coupled_cr_observation(
        spec, {"electron_temperature_eV": true_t, "electron_density_m3": true_n},
        observation_id="transient-noisy", noisy_seed=2718,
        noise_model="synthetic_poisson_variance",
    )
    assert obs.source_provenance["observable"] == "time_gated_expected_pixel_counts"
    report = solve_coupled_cr_inversion(
        spec, problem_id="transient-gated",
        parameter_specs=(_temperature_spec(), _density_spec()),
        observation=obs,
        additional_starts_physical=((2.0, 1.5e17),),
        max_evaluations=200, relative_solution_tolerance=1e-4,
        validation_scope="same_model_synthetic_cycle",
    )
    assert report.result.status == "converged"
    assert report.result.estimated_physical is not None
    assert report.result.estimated_physical["electron_temperature_eV"] == pytest.approx(
        true_t, rel=5e-2,
    )
    assert report.result.estimated_physical["electron_density_m3"] == pytest.approx(
        true_n, rel=1.5e-1,
    )
    assert report.identifiability.is_data_locally_full_rank is True
    assert report.observation.source_provenance["mode"] == "transient"
    assert report.observation.source_provenance["exposure_start_s"] == "0.2"
    assert report.observation.source_provenance["exposure_end_s"] == "1.2"
    written = write_coupled_cr_inversion_artifact(report, tmp_path / "transient-artifact")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["validation_scope"] == "same_model_synthetic_cycle"
    assert "inverse crime" in manifest["inverse_crime_notice"].casefold()
    assert manifest["observation"]["source_provenance"]["mode"] == "transient"
    validated = validate_coupled_cr_inversion_artifact(tmp_path / "transient-artifact")
    assert validated.validation_scope == "same_model_synthetic_cycle"
    independent_obs = make_coupled_cr_observation(
        spec, {"electron_temperature_eV": true_t, "electron_density_m3": true_n},
        observation_id="transient-independent", noisy_seed=999,
        noise_model="synthetic_poisson_variance",
    )
    independent = solve_coupled_cr_inversion(
        spec, problem_id="transient-independent",
        parameter_specs=(_temperature_spec(), _density_spec()),
        observation=independent_obs, max_evaluations=120,
        validation_scope="independent_condition_test",
    )
    assert independent.validation_scope == "independent_condition_test"
    assert independent.inverse_crime_notice != report.inverse_crime_notice


def test_nonidentifiable_case_is_rejected_and_non_synthetic_observation_refused() -> None:
    constant = _steady_spec(constant_rate=True)
    true_t = 2.5
    true_n = 1.2e17
    obs = make_coupled_cr_observation(
        constant, {"electron_temperature_eV": true_t, "electron_density_m3": true_n},
        observation_id="constant-rate", noisy_seed=None,
        noise_model="noise_free_uniform",
    )
    report = solve_coupled_cr_inversion(
        constant, problem_id="nonidentifiable",
        parameter_specs=(
            _temperature_spec().model_copy(update={"value": 2.4}),
            _density_spec().model_copy(update={"value": 1.1e17}),
        ),
        observation=obs, max_evaluations=120, relative_solution_tolerance=1e-4,
    )
    assert report.identifiability.is_data_locally_full_rank is False
    assert report.identifiability.data_fisher.covariance is None
    assert report.accepted is False
    assert report.confidence_intervals_1sigma_physical is None
    assert report.reliability.verdict == "rejected_unreliable_diagnostic"
    assert any("rank" in reason for reason in report.reliability.rejection_reasons)
    non_synthetic = dataclasses.replace(obs, observation_id="not-synthetic",
                                        data_origin="experimental_unapproved")
    with pytest.raises(ValueError, match="restricted to synthetic observations"):
        solve_coupled_cr_inversion(
            constant, problem_id="not-synthetic",
            parameter_specs=(_density_spec(),), observation=non_synthetic,
        )


def test_rank_deficient_rejection_archive_roundtrip(tmp_path: Path) -> None:
    constant = _steady_spec(constant_rate=True)
    obs = make_coupled_cr_observation(
        constant, {"electron_temperature_eV": 2.5, "electron_density_m3": 1.2e17},
        observation_id="constant-rate-archive", noisy_seed=None,
        noise_model="noise_free_uniform",
    )
    report = solve_coupled_cr_inversion(
        constant, problem_id="nonidentifiable-archive",
        parameter_specs=(
            _temperature_spec().model_copy(update={"value": 2.4}),
            _density_spec().model_copy(update={"value": 1.1e17}),
        ),
        observation=obs, max_evaluations=120, relative_solution_tolerance=1e-4,
    )
    assert report.accepted is False
    assert report.identifiability.is_data_locally_full_rank is False
    assert report.reliability.rejection_reasons
    written = write_coupled_cr_inversion_artifact(report, tmp_path / "nonidentifiable")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["accepted"] is False
    assert manifest["identifiability"]["is_data_locally_full_rank"] is False
    assert manifest["identifiability"]["data_effective_rank"] < 2
    assert manifest["identifiability"]["condition_number_finite"] is False
    assert manifest["identifiability"]["condition_number"] == "inf"
    assert manifest["identifiability"]["data_fisher"]["covariance"] is None
    assert manifest["identifiability"]["data_fisher"]["condition_number"] == "inf"
    assert manifest["identifiability"]["data_svd"]["condition_number"] == "inf"
    assert manifest["reliability"]["verdict"] == "rejected_unreliable_diagnostic"
    assert any("rank" in reason for reason in manifest["reliability"]["rejection_reasons"])
    validated = validate_coupled_cr_inversion_artifact(tmp_path / "nonidentifiable")
    assert validated.accepted is False
    assert validated.is_data_locally_full_rank is False
    assert validated.data_effective_rank == report.identifiability.data_effective_rank
    assert validated.condition_number_finite is False
    assert validated.rejection_reasons == tuple(report.reliability.rejection_reasons)
    assert any("rank" in reason for reason in validated.rejection_reasons)
