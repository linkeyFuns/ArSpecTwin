"""V0.12-B scientific contract, identity and engineering reliability tests."""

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
from arspectwin.infer.unified_problem import DiagnosticObservation, ParameterSpec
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
    bind_coupled_cr_inference_problem,
    coupled_cr_experiment_identity,
    evaluate_coupled_cr_experiment,
    make_coupled_cr_inference_problem,
    make_coupled_cr_observation,
)
from arspectwin.simulate.coupled_cr_forward import CoupledCRPeriod
from arspectwin.simulate.coupled_cr_inversion import (
    solve_coupled_cr_inversion,
    validate_coupled_cr_inversion_artifact,
    write_coupled_cr_inversion_artifact,
)
from arspectwin.simulate.coupled_cr_sensitivity import analyze_coupled_cr_sensitivity
from arspectwin.simulate.coupled_cr_timeline import CoupledCRExposureWindow
from arspectwin.spectra.tau import synthetic_test_optical_depth

_SRC = "synthetic-v012b"


def _dataset(*, rate_scale: float = 1.0) -> AtomicKineticDataset:
    processes = (
        KineticProcess(
            process_id="up1", from_level_id="g", to_level_id="e1", kind="excitation",
            recombination_mechanism=None, quantity="maxwellian_rate", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 2.0, 4.0),
            density_grid_m3=(),
            values=(1.0e-17 * rate_scale, 4.0e-17 * rate_scale, 16.0e-17 * rate_scale),
            source_id=_SRC,
        ),
        KineticProcess(
            process_id="up2", from_level_id="g", to_level_id="e2", kind="excitation",
            recombination_mechanism=None, quantity="maxwellian_rate", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 2.0, 4.0),
            density_grid_m3=(),
            values=(4.0e-17 * rate_scale, 8.0e-17 * rate_scale, 16.0e-17 * rate_scale),
            source_id=_SRC,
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
            snapshot_id="synthetic-v012b",
            sources=(SourceRecord(
                source_id=_SRC, source_version="1", access_date=date(2026, 12, 21),
                source_hash="sha256:" + "b" * 64, license_status=LicenseStatus.REVIEWED,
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


def _instrument(*, wavelength_min_m: float = 300.0e-9, wavelength_max_m: float = 800.0e-9):
    return build_generic_silicon_oes_model(
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1.0e7,
        ilsf_fwhm_m=0.5e-9,
        dark_rate_counts_s=0.5,
        read_noise_std_counts=0.0,
        full_well_counts=1.0e9,
        wavelength_min_m=wavelength_min_m,
        wavelength_max_m=wavelength_max_m,
        pixel_count=32,
        adc_bits=32,
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def _steady_spec(
    *, dataset: AtomicKineticDataset | None = None,
    instrument=None,
    **updates: object,
) -> CoupledCRExperimentSpec:
    base = dict(
        experiment_id="steady-v012b",
        dataset=_dataset() if dataset is None else dataset,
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
        instrument_model=_instrument() if instrument is None else instrument,
    )
    base.update(updates)
    return CoupledCRExperimentSpec(**base)  # type: ignore[arg-type]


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


def test_spec_coordinates_media_pixel_edges_and_observation_binding() -> None:
    spec = _steady_spec()
    with pytest.raises(ValueError, match="wavelength_m"):
        coupled_cr_experiment_identity(
            _steady_spec(wavelength_m=(500.0e-9, 400.0e-9, 600.0e-9))
        )
    air_instrument = dataclasses.replace(
        _instrument(), wavelength_medium=WavelengthMedium.AIR
    )
    with pytest.raises(ValueError, match="wavelength media differ"):
        coupled_cr_experiment_identity(_steady_spec(instrument=air_instrument))
    observation = make_coupled_cr_observation(
        spec, {"electron_temperature_eV": 2.2, "electron_density_m3": 1.0e17},
        observation_id="binding-obs", noisy_seed=None, noise_model="noise_free_uniform",
    )
    parameters = (_temperature_spec(), _density_spec())
    bind_coupled_cr_inference_problem(
        spec, observation, problem_id="binding", parameter_specs=parameters,
    )
    # Same array length is not enough: coordinates, edges, kind, medium and provenance matter.
    shifted = dataclasses.replace(
        observation, coordinate_m=observation.coordinate_m + 1.0e-9,
    )
    with pytest.raises(ValueError, match="coordinate"):
        bind_coupled_cr_inference_problem(
            spec, shifted, problem_id="shifted", parameter_specs=parameters,
        )
    edges = observation.coordinate_edges_m
    assert edges is not None
    bad_edges = dataclasses.replace(
        observation, coordinate_edges_m=edges + 1.0e-9,
    )
    with pytest.raises(ValueError, match="edges"):
        bind_coupled_cr_inference_problem(
            spec, bad_edges, problem_id="edges", parameter_specs=parameters,
        )
    bad_medium = dataclasses.replace(observation, wavelength_medium=WavelengthMedium.AIR)
    with pytest.raises(ValueError, match="media differ"):
        bind_coupled_cr_inference_problem(
            spec, bad_medium, problem_id="medium", parameter_specs=parameters,
        )
    provenance = dict(observation.source_provenance)
    provenance["mode"] = "transient"
    bad_provenance = dataclasses.replace(observation, source_provenance=provenance)
    with pytest.raises(ValueError, match="provenance mode"):
        bind_coupled_cr_inference_problem(
            spec, bad_provenance, problem_id="provenance", parameter_specs=parameters,
        )
    bad_kind: DiagnosticObservation = dataclasses.replace(
        observation,
        observation_kind="sr430_scan_bins",
        time_bin_edges_s=np.array([0.0, 1.0]),
        acquired_windows=tuple(1 for _ in range(observation.coordinate_m.size)),
        live_time_s=np.ones(observation.coordinate_m.size, dtype=np.float64),
    )
    with pytest.raises(ValueError, match="array_pixels"):
        bind_coupled_cr_inference_problem(
            spec, bad_kind, problem_id="kind", parameter_specs=parameters,
        )


def test_scientific_identity_changes_with_inputs_and_problem_hashes() -> None:
    spec = _steady_spec()
    params = {"electron_temperature_eV": 2.2, "electron_density_m3": 1.0e17}
    identity = coupled_cr_experiment_identity(spec, params)
    assert identity.identity_sha256.startswith("sha256:")
    assert identity.transfer_mode == "optically_thin"
    assert identity.admitted_manifest_sha256 is None
    assert identity.five_part_identity.state_space_sha256.startswith("sha256:")
    assert identity.five_part_identity.kinetics_state_sha256.startswith("sha256:")
    assert identity.five_part_identity.radiation_model_sha256.startswith("sha256:")
    assert identity.five_part_identity.numerical_representation_sha256.startswith("sha256:")
    assert identity.five_part_identity.instrument_observation_sha256 == (
        identity.effective_instrument_sha256
    )
    assert identity.five_part_identity.code_sha256.startswith("sha256:")
    assert identity.payload["five_part_identity"] == (
        identity.five_part_identity.model_dump(mode="json")
    )
    assert identity.payload["kinetics"]["rate_table_sha256"] == identity.rate_table_sha256
    assert identity.payload["optical_depth"]["source_kind"] == "synthetic_test_only"
    different_rate = coupled_cr_experiment_identity(
        _steady_spec(dataset=_dataset(rate_scale=2.0)), params,
    )
    assert different_rate.identity_sha256 != identity.identity_sha256
    assert different_rate.rate_table_sha256 != identity.rate_table_sha256
    different_period = coupled_cr_experiment_identity(
        _steady_spec(periods=(CoupledCRPeriod(2.2, 1.0e17, duration_s=0.5),))
    )
    assert different_period.identity_sha256 != coupled_cr_experiment_identity(spec).identity_sha256
    assert (
        different_period.five_part_identity.kinetics_state_sha256
        != identity.five_part_identity.kinetics_state_sha256
    )
    assert (
        different_period.five_part_identity.radiation_model_sha256
        == identity.five_part_identity.radiation_model_sha256
    )
    different_grid = coupled_cr_experiment_identity(
        _steady_spec(wavelength_m=tuple(np.linspace(310.0e-9, 800.0e-9, 1001))), params,
    )
    assert different_grid.identity_sha256 != identity.identity_sha256
    tau = synthetic_test_optical_depth(
        spec.wavelength_m, wavelength_medium=WavelengthMedium.VACUUM, scale=0.2,
        confirm_test_only=True,
    )
    slab_spec = _steady_spec(optical_depth=tau)
    slab_identity = coupled_cr_experiment_identity(slab_spec, params)
    assert slab_identity.identity_sha256 != identity.identity_sha256
    assert slab_identity.transfer_mode == "uniform_slab"
    assert (
        slab_identity.five_part_identity.radiation_model_sha256
        != identity.five_part_identity.radiation_model_sha256
    )
    problem = make_coupled_cr_inference_problem(
        slab_spec, problem_id="slab", parameter_specs=(_temperature_spec(), _density_spec()),
    )
    assert problem.forward_model.transfer_mode == "uniform_slab"
    hashes = problem.forward_model.source_hashes
    problem_identity = coupled_cr_experiment_identity(slab_spec)
    assert hashes["experiment_identity"] == problem_identity.identity_sha256
    assert hashes["kinetics_dataset"] == slab_identity.kinetics_payload_sha256
    assert hashes["kinetics_rate_table"] == slab_identity.rate_table_sha256
    assert hashes["instrument_model_effective"] == slab_identity.effective_instrument_sha256
    observation = make_coupled_cr_observation(
        slab_spec, params, observation_id="identity-obs", noisy_seed=None,
        noise_model="noise_free_uniform",
    )
    assert observation.source_provenance["run_identity_sha256"] == slab_identity.identity_sha256
    assert observation.source_provenance["transfer_mode"] == "uniform_slab"


def test_observation_binding_rejects_kinetics_and_tau_provenance_mismatch() -> None:
    spec = _steady_spec()
    observation = make_coupled_cr_observation(
        spec, {"electron_temperature_eV": 2.2, "electron_density_m3": 1.0e17},
        observation_id="provenance-obs", noisy_seed=None, noise_model="noise_free_uniform",
    )
    parameters = (_temperature_spec(), _density_spec())
    changed_kinetics = _steady_spec(dataset=_dataset(rate_scale=2.0))
    with pytest.raises(ValueError, match="kinetics_payload_sha256"):
        bind_coupled_cr_inference_problem(
            changed_kinetics, observation, problem_id="changed-kinetics",
            parameter_specs=parameters,
        )
    tau = synthetic_test_optical_depth(
        spec.wavelength_m, wavelength_medium=WavelengthMedium.VACUUM, scale=0.2,
        confirm_test_only=True,
    )
    changed_tau = _steady_spec(optical_depth=tau)
    with pytest.raises(ValueError, match="transfer_mode"):
        bind_coupled_cr_inference_problem(
            changed_tau, observation, problem_id="changed-tau",
            parameter_specs=parameters,
        )


def test_fixed_and_free_instrument_parameter_binding_semantics() -> None:
    spec = _steady_spec()
    baseline_params = {"electron_temperature_eV": 2.2, "electron_density_m3": 1.0e17}
    observation = make_coupled_cr_observation(
        spec, baseline_params, observation_id="fixed-instrument", noisy_seed=None,
        noise_model="noise_free_uniform",
    )
    fixed = (_temperature_spec(), _density_spec())
    bind_coupled_cr_inference_problem(
        spec, observation, problem_id="fixed-ok", parameter_specs=fixed,
    )
    wrong_fixed = (
        _temperature_spec(),
        _density_spec(),
        ParameterSpec(
            name="instrument_exposure_s", unit="s", role="fixed", value=2.0,
        ),
    )
    with pytest.raises(ValueError, match="fixed experiment parameters"):
        bind_coupled_cr_inference_problem(
            spec, observation, problem_id="fixed-bad", parameter_specs=wrong_fixed,
        )
    true_conversion = 1.2e7
    changed_obs = make_coupled_cr_observation(
        spec,
        {**baseline_params, "instrument_conversion_counts_m2_sr_per_joule": true_conversion},
        observation_id="free-instrument", noisy_seed=None, noise_model="noise_free_uniform",
    )
    free_instrument = (
        ParameterSpec(
            name="instrument_conversion_counts_m2_sr_per_joule",
            unit="m-2 sr-1 J-1", role="free", value=1.0e7,
            lower=0.5e7, upper=2.0e7, transform="log", scale=1.0,
        ),
        ParameterSpec(
            name="electron_temperature_eV", unit="eV", role="fixed", value=2.2,
        ),
        ParameterSpec(
            name="electron_density_m3", unit="m-3", role="fixed", value=1.0e17,
        ),
    )
    bound = bind_coupled_cr_inference_problem(
        spec, changed_obs, problem_id="free-instrument", parameter_specs=free_instrument,
    )
    assert bound.observation.instrument_config_sha256 == changed_obs.instrument_config_sha256
    assert changed_obs.instrument_config_sha256 != observation.instrument_config_sha256


def test_parameter_units_modes_and_consumption_are_rejected() -> None:
    spec = _steady_spec()
    with pytest.raises(ValueError, match="unit must be"):
        make_coupled_cr_inference_problem(
            spec, problem_id="unit",
            parameter_specs=(ParameterSpec(
                name="electron_temperature_eV", unit="K", role="free", value=2.2,
                lower=1.3, upper=3.7, transform="log", scale=1.0,
            ),),
        )
    with pytest.raises(ValueError, match="unsupported coupled-CR experiment parameter"):
        make_coupled_cr_inference_problem(
            spec, problem_id="unknown",
            parameter_specs=(ParameterSpec(
                name="mystery_parameter", unit="1", role="free", value=1.0,
                lower=0.5, upper=2.0, transform="log", scale=1.0,
            ),),
        )
    with pytest.raises(ValueError, match="not supported for steady"):
        make_coupled_cr_inference_problem(
            spec, problem_id="mode",
            parameter_specs=(ParameterSpec(
                name="pulse_duration_s", unit="s", role="fixed", value=0.2,
            ),),
        )
    transient = CoupledCRExperimentSpec(
        experiment_id="transient-v012b",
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
        exposures=(CoupledCRExposureWindow(0.0, 0.15),),
        sample_times_s=(0.0, 0.15),
    )
    with pytest.raises(ValueError, match="not supported for transient"):
        make_coupled_cr_inference_problem(
            transient, problem_id="transient-exposure",
            parameter_specs=(ParameterSpec(
                name="instrument_exposure_s", unit="s", role="fixed", value=0.1,
            ), _temperature_spec()),
        )
    with pytest.raises(ValueError, match="exposure window"):
        coupled_cr_experiment_identity(
            _steady_spec(exposures=(transient.exposures[0],))
        )


def test_sensitivity_marks_out_of_band_lines_without_nearest_pixel_fallback() -> None:
    spec = _steady_spec()
    baseline = {"electron_temperature_eV": 2.2, "electron_density_m3": 1.0e17}
    full_obs = make_coupled_cr_observation(
        spec, baseline, observation_id="band-limited", noisy_seed=None,
        noise_model="noise_free_uniform", variance_floor_counts2=50.0**2,
    )
    band_mask = full_obs.coordinate_m >= 550.0e-9
    assert np.any(band_mask) and not np.all(band_mask)
    band_obs = dataclasses.replace(full_obs, valid_mask=band_mask)
    report = analyze_coupled_cr_sensitivity(
        spec, problem_id="out-of-band", parameter_specs=(_temperature_spec(), _density_spec()),
        baseline_values=baseline, observation=band_obs,
        observation_noise_std_counts=50.0,
        relative_steps=1e-5, line_window_m=5.0e-9, band_count=4,
    )
    # line2 is ~495.9 nm outside the observed 550-800 nm channels; line1 is covered.
    assert report.line_transition_ids == ("line1", "line2")
    assert report.line_coverage_status[0] == "covered"
    assert report.line_valid_channel_counts[0] >= 1
    assert report.line_coverage_status[1] == "not_computable"
    assert report.line_valid_channel_counts[1] == 0
    assert np.all(np.isnan(report.line_sensitivity[1]))
    assert np.all(np.isfinite(report.line_sensitivity[0]))
    narrow = analyze_coupled_cr_sensitivity(
        spec, problem_id="narrow-window", parameter_specs=(_temperature_spec(), _density_spec()),
        baseline_values=baseline, observation=band_obs,
        observation_noise_std_counts=50.0,
        relative_steps=1e-5, line_window_m=1.0e-13, band_count=4,
    )
    assert narrow.line_coverage_status[0] == "insufficient_coverage"
    assert narrow.line_valid_channel_counts[0] == 0
    assert np.all(np.isnan(narrow.line_sensitivity[0]))


def test_inversion_archive_schema_compat_strict_json_and_admitted_boundary(
    tmp_path: Path,
) -> None:
    spec = _steady_spec()
    observation = make_coupled_cr_observation(
        spec, {"electron_temperature_eV": 2.55, "electron_density_m3": 1.25e17},
        observation_id="archive-compat", noisy_seed=None, noise_model="noise_free_uniform",
    )
    report = solve_coupled_cr_inversion(
        spec, problem_id="archive-compat",
        parameter_specs=(_temperature_spec(), _density_spec()),
        observation=observation, max_evaluations=120,
    )
    written = write_coupled_cr_inversion_artifact(report, tmp_path / "archive")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "1.1.0"
    validate_coupled_cr_inversion_artifact(tmp_path / "archive")
    legacy = dict(manifest)
    legacy["schema_version"] = "1.0.0"
    legacy["identifiability"] = dict(manifest["identifiability"])
    legacy["identifiability"].pop("condition_number_finite")
    written.manifest_path.write_text(json.dumps(legacy), encoding="utf-8", newline="\n")
    validate_coupled_cr_inversion_artifact(tmp_path / "archive")
    strict = dict(manifest)
    for token in ("NaN", "Infinity", "-Infinity"):
        raw = written.manifest_path.read_text(encoding="utf-8")
        raw = json.dumps(strict, ensure_ascii=False, indent=2)
        needle = '  "accepted":'
        assert needle in raw
        tampered = raw.replace(
            needle, f'  "bad_{token}": {token},\n' + needle, 1,
        )
        assert f'"bad_{token}": {token}' in tampered
        assert token in tampered
        written.manifest_path.write_text(tampered, encoding="utf-8", newline="\n")
        with pytest.raises(ValueError, match="non-standard JSON"):
            validate_coupled_cr_inversion_artifact(tmp_path / "archive")
    written.manifest_path.write_text(
        json.dumps(strict, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n",
    )
    validate_coupled_cr_inversion_artifact(tmp_path / "archive")

    external_raw = _dataset().model_copy(update={"origin": "external"})
    external_spec = _steady_spec(dataset=external_raw)
    with pytest.raises(ValueError, match="AdmittedKinetics"):
        coupled_cr_experiment_identity(external_spec)
    with pytest.raises(ValueError, match="AdmittedKinetics"):
        evaluate_coupled_cr_experiment(external_spec, None)
