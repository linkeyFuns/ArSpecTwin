"""V06-04 tests: unified scene-driven synthetic parameter inference closed-loop."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from arspectwin.infer.scene_recovery import (
    generate_synthetic_observation,
    make_m2_cr_predictor,
    make_vacuum_ar_i_predictor,
    run_synthetic_recovery_closed_loop,
)
from arspectwin.infer.unified_problem import ParameterSpec
from arspectwin.instrument.acquisition import ScanAxis, TimeBinSpec
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.sr430 import SR430Configuration, SR430SyntheticCalibration
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    VacuumPlasmaSourceInput,
)
from arspectwin.simulate.m2_forward import M2SourceInput
from arspectwin.simulate.scene_observation import ArraySceneAcquisition, SR430SceneAcquisition
from tests.test_v06_m2_eedf_scenes import _synthetic_15_state_inputs

VACUUM = WavelengthMedium.VACUUM


def _three_line_ar_i_snapshot() -> AtomicSnapshot:
    src = SourceRecord(
        source_id="v06_ar_i_syn",
        source_version="1.0.0",
        access_date=date(2026, 12, 13),
        source_hash="sha256:" + "4" * 64,
        license_status=LicenseStatus.UNKNOWN,
    )
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="v06-ar-i-three-line-vacuum",
        sources=(src,),
        levels=(
            AtomicLevel(
                level_id="lo-4s", species="Ar I", display_name="4s", energy_eV=11.55,
                degeneracy=5, source_id=src.source_id,
            ),
            AtomicLevel(
                level_id="up-low", species="Ar I", display_name="4p-low", energy_eV=13.00,
                degeneracy=3, source_id=src.source_id,
            ),
            AtomicLevel(
                level_id="up-mid", species="Ar I", display_name="4p-mid", energy_eV=13.60,
                degeneracy=5, source_id=src.source_id,
            ),
            AtomicLevel(
                level_id="up-high", species="Ar I", display_name="5p-high", energy_eV=14.70,
                degeneracy=3, source_id=src.source_id,
            ),
        ),
        transitions=(
            Transition(
                transition_id="ar-i-750", upper_level_id="up-low", lower_level_id="lo-4s",
                wavelength_nm=750.50, wavelength_medium=VACUUM, einstein_a_s=4.4e7,
                source_id=src.source_id,
            ),
            Transition(
                transition_id="ar-i-752", upper_level_id="up-mid", lower_level_id="lo-4s",
                wavelength_nm=752.00, wavelength_medium=VACUUM, einstein_a_s=3.5e7,
                source_id=src.source_id,
            ),
            Transition(
                transition_id="ar-i-753", upper_level_id="up-high", lower_level_id="lo-4s",
                wavelength_nm=753.50, wavelength_medium=VACUUM, einstein_a_s=5.0e7,
                source_id=src.source_id,
            ),
        ),
    )


def _ar_i_source(
    *,
    population_mode: str = "boltzmann_upper_column",
    texc: float = 0.85,
    upper_col: float = 2.0e11,
    n_ar: float = 1.0e20,
    los_m: float = 0.05,
    sigma_pm: float = 25.0,
) -> VacuumPlasmaSourceInput:
    params = BroadbandForwardParameters(
        population_mode=population_mode,  # type: ignore[arg-type]
        excitation_temperature_eV=texc,
        total_upper_column_density_m2=upper_col,
        neutral_argon_density_m3=n_ar,
        line_of_sight_m=los_m,
        broadening_mode="manual",
        intrinsic_gaussian_sigma_pm=sigma_pm,
        intrinsic_lorentz_hwhm_pm=0.0,
        self_absorption_mode="none",
        wavelength_min_nm=749.5,
        wavelength_max_nm=754.5,
        photon_energy_convention="level_energy_difference",
    )
    return VacuumPlasmaSourceInput(
        parameters=params,
        neutral_snapshot=_three_line_ar_i_snapshot(),
        source_bounds_m=(749.5e-9, 754.5e-9),
        sampling_fwhm_m=0.045e-9,
    )


def _array_acq(
    *, seed: int | None = None, bad_pixels: tuple[int, ...] = (0,), full_well: float = 1.0e7
) -> ArraySceneAcquisition:
    return ArraySceneAcquisition(
        instrument=GeneralSpectrometerConfig(
            schema_version="1.0.0",
            model_id="v06-ar-i-array",
            simulation_assumption_only=True,
            wavelength_medium=VACUUM,
            wavelength_min_nm=750.0,
            wavelength_max_nm=754.0,
            pixel_count=160,
            ilsf_wavelength_nm=(749.0, 755.0),
            ilsf_fwhm_nm=(0.05, 0.05),
            ilsf_lorentz_fraction=(0.0, 0.0),
            response_wavelength_nm=(749.0, 755.0),
            relative_response=(1.0, 1.0),
            exposure_s=0.1,
            conversion_counts_m2_sr_per_joule=2.5e3,
            dark_rate_counts_s=5.0,
            read_noise_std_counts=1.5,
            full_well_counts=full_well,
            adc_bits=24,
            nonlinearity_curvature=0.0,
            bad_pixel_indices=bad_pixels,
        ),
        random_seed=seed,
    )


def test_vacuum_ar_i_noiseless_and_noisy_recovery_with_masks() -> None:
    truth = {
        "excitation_temperature_eV": 0.85,
        "total_upper_column_density_m2": 5.0e12,
        "intrinsic_gaussian_sigma_pm": 25.0,
    }
    true_src = _ar_i_source(
        texc=truth["excitation_temperature_eV"],
        upper_col=truth["total_upper_column_density_m2"],
        sigma_pm=truth["intrinsic_gaussian_sigma_pm"],
    )
    # 1. Noiseless closed-loop with multi-start independent offsets.
    acq_clean = _array_acq(seed=None, bad_pixels=(0, 1))
    obs_clean = generate_synthetic_observation(
        true_src, acq_clean, observation_id="v06-clean-array", use_sampled=False
    )
    assert not obs_clean.valid_mask[0] and not obs_clean.valid_mask[1]
    identity, predictor = make_vacuum_ar_i_predictor(true_src, acq_clean)

    params = (
        ParameterSpec(
            name="excitation_temperature_eV", unit="eV", role="free",
            value=0.60, lower=0.25, upper=3.0, transform="log", scale=0.3,
        ),
        ParameterSpec(
            name="total_upper_column_density_m2", unit="m^-2", role="free",
            value=2.0e12, lower=1.0e10, upper=1.0e15, transform="log", scale=0.5,
        ),
        ParameterSpec(
            name="intrinsic_gaussian_sigma_pm", unit="pm", role="free",
            value=15.0, lower=5.0, upper=80.0, transform="log", scale=0.3,
        ),
    )
    rep_clean = run_synthetic_recovery_closed_loop(
        case_id="v06-ar-i-clean",
        forward_model=identity,
        predictor=predictor,
        observation=obs_clean,
        parameters=params,
        truth_physical=truth,
        additional_starts_physical=((1.20, 1.0e13, 40.0),),
        max_evaluations=250,
    )
    assert rep_clean.result.status == "converged"
    assert rep_clean.experimental_validation is False
    assert rep_clean.result.validation_claim.experimental_validation is False
    assert not rep_clean.result.inconsistent_multistart
    for err in rep_clean.parameter_errors:
        assert err.relative_error < 1e-4

    # 2. Noisy closed-loop with explicit seed and bad-pixel masking.
    acq_noisy = _array_acq(seed=20261213, bad_pixels=(0, 5))
    obs_noisy = generate_synthetic_observation(
        true_src, acq_noisy, observation_id="v06-noisy-array", use_sampled=True
    )
    rep_noisy = run_synthetic_recovery_closed_loop(
        case_id="v06-ar-i-noisy",
        forward_model=identity,
        predictor=predictor,
        observation=obs_noisy,
        parameters=params,
        truth_physical=truth,
        additional_starts_physical=((1.15, 9.0e12, 35.0),),
        max_evaluations=250,
        random_seed=20261213,
    )
    assert rep_noisy.result.status == "converged"
    assert not rep_noisy.result.inconsistent_multistart
    for err in rep_noisy.parameter_errors:
        assert err.relative_error < 0.08

    # Deterministic replay digest check.
    rep_noisy_2 = run_synthetic_recovery_closed_loop(
        case_id="v06-ar-i-noisy",
        forward_model=identity,
        predictor=predictor,
        observation=obs_noisy,
        parameters=params,
        truth_physical=truth,
        additional_starts_physical=((1.15, 9.0e12, 35.0),),
        max_evaluations=250,
        random_seed=20261213,
    )
    assert rep_noisy_2.result.replay_digest == rep_noisy.result.replay_digest


def test_low_count_sr430_poisson_mle_closed_loop() -> None:
    truth = {"excitation_temperature_eV": 0.90, "total_upper_column_density_m2": 5.0e10}
    true_src = _ar_i_source(
        texc=truth["excitation_temperature_eV"],
        upper_col=truth["total_upper_column_density_m2"],
        sigma_pm=20.0,
    )
    cfg = SR430Configuration(
        instrument_id="v06-sr430-lowcount",
        grating=2,
        entrance_slit_m=50e-6,
        exit_slit_m=100e-6,
        counting_settings_id="v06-pmt-low",
    )
    cal = SR430SyntheticCalibration(
        configuration=cfg,
        response_axis=ScanAxis(np.array([749.0, 755.0]) * 1e-9, VACUUM),
        quantum_efficiency=(0.20, 0.20),
        collection_etendue_m2_sr=2.0e-14,
        monochromator_passband_m=0.10e-9,
        monochromator_transmission=0.25,
        wavelength_offset_m=0.0,
        dark_rate_counts_s=2.0,
        maximum_linear_rate_counts_s=1.0e6,
    )
    setpoints = ScanAxis(
        np.array([750.45, 750.50, 750.55, 751.95, 752.00, 752.05, 753.45, 753.50, 753.55]) * 1e-9,
        VACUUM,
    )
    sr_acq = SR430SceneAcquisition(
        setpoints=setpoints,
        time_bins=TimeBinSpec(0.01, 10, time_zero_s=0.0),
        acquired_windows=(5,) * 9,
        configuration=cfg,
        calibration=cal,
        synthetic_test_only=True,
        random_seed=42,
    )
    obs = generate_synthetic_observation(
        true_src, sr_acq, observation_id="v06-sr430-pois", use_sampled=True
    )
    assert obs.observation_kind == "sr430_scan_bins"
    assert obs.time_bin_edges_s is not None and obs.live_time_s is not None
    identity, predictor = make_vacuum_ar_i_predictor(true_src, sr_acq)
    params = (
        ParameterSpec(
            name="excitation_temperature_eV", unit="eV", role="free",
            value=0.65, lower=0.25, upper=3.0, transform="log", scale=0.3,
        ),
        ParameterSpec(
            name="total_upper_column_density_m2", unit="m^-2", role="free",
            value=2.0e10, lower=1.0e9, upper=1.0e13, transform="log", scale=0.5,
        ),
        ParameterSpec(name="intrinsic_gaussian_sigma_pm", unit="pm", role="fixed", value=20.0),
    )
    rep = run_synthetic_recovery_closed_loop(
        case_id="v06-sr430-poisson-recovery",
        forward_model=identity,
        predictor=predictor,
        observation=obs,
        parameters=params,
        truth_physical=truth,
        likelihood="poisson_mle",
        optimizer="lbfgsb_multistart",
        additional_starts_physical=((1.30, 1.5e11),),
        max_evaluations=250,
    )
    assert rep.result.status == "converged"
    assert rep.result.observation_kind == "sr430_scan_bins"
    assert rep.result.likelihood == "poisson_mle"
    for err in rep.parameter_errors:
        assert err.relative_error < 0.20


def test_optically_thin_density_path_non_identifiable_case() -> None:
    """In optically thin Boltzmann gas, n_Ar and L only enter via their product n_Ar * L."""
    truth = {"neutral_argon_density_m3": 1.0e20, "line_of_sight_m": 0.05}
    true_src = _ar_i_source(
        population_mode="boltzmann_neutral_gas",
        texc=0.85,
        n_ar=truth["neutral_argon_density_m3"],
        los_m=truth["line_of_sight_m"],
        sigma_pm=20.0,
    )
    acq = _array_acq(seed=None)
    obs = generate_synthetic_observation(
        true_src, acq, observation_id="v06-degen-nL", use_sampled=False
    )
    identity, predictor = make_vacuum_ar_i_predictor(true_src, acq)
    params = (
        ParameterSpec(
            name="neutral_argon_density_m3", unit="m^-3", role="free",
            value=2.0e20, lower=1.0e18, upper=1.0e22, transform="log", scale=0.5,
        ),
        ParameterSpec(
            name="line_of_sight_m", unit="m", role="free",
            value=0.025, lower=1.0e-3, upper=1.0, transform="log", scale=0.5,
        ),
        ParameterSpec(name="excitation_temperature_eV", unit="eV", role="fixed", value=0.85),
        ParameterSpec(name="intrinsic_gaussian_sigma_pm", unit="pm", role="fixed", value=20.0),
    )
    rep = run_synthetic_recovery_closed_loop(
        case_id="v06-degen-density-path",
        forward_model=identity,
        predictor=predictor,
        observation=obs,
        parameters=params,
        truth_physical=truth,
        additional_starts_physical=((5.0e19, 0.10),),
        relative_solution_tolerance=1e-2,
        max_evaluations=200,
    )
    assert rep.result.status == "converged"
    assert rep.result.inconsistent_multistart is True
    assert rep.result.maximum_scaled_separation is not None
    assert rep.result.maximum_scaled_separation > 0.5
    assert any("non-identifiable" in d for d in rep.unrecoverable_diagnosis)
    assert rep.result.estimated_physical is not None
    # Although individual n_Ar and L are unrecoverable, their product n_Ar * L IS recovered!
    prod_est = (
        rep.result.estimated_physical["neutral_argon_density_m3"]
        * rep.result.estimated_physical["line_of_sight_m"]
    )
    prod_true = truth["neutral_argon_density_m3"] * truth["line_of_sight_m"]
    assert prod_est == pytest.approx(prod_true, rel=1e-3)


def test_m2_maxwellian_cr_synthetic_te_recovery() -> None:
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    truth = {"electron_temperature_eV": 2.4, "neutral_argon_density_m3": 1.2e21}
    base_m2 = M2SourceInput(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        electron_temperature_eV=truth["electron_temperature_eV"],
        electron_density_m3=1.0e16,
        neutral_argon_density_m3=truth["neutral_argon_density_m3"],
        line_of_sight_m=0.05,
        beta_1s4=0.01,
        beta_1s2=0.1,
        onset_policy="zero_onset",
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.15e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )
    acq = ArraySceneAcquisition(
        instrument=GeneralSpectrometerConfig(
            schema_version="1.0.0",
            model_id="v06-m2-recovery-array",
            simulation_assumption_only=True,
            wavelength_medium=WavelengthMedium.AIR,
            wavelength_min_nm=750.0,
            wavelength_max_nm=796.0,
            pixel_count=120,
            ilsf_wavelength_nm=(745.0, 805.0),
            ilsf_fwhm_nm=(0.20, 0.20),
            ilsf_lorentz_fraction=(0.0, 0.0),
            response_wavelength_nm=(745.0, 805.0),
            relative_response=(1.0, 1.0),
            exposure_s=0.1,
            conversion_counts_m2_sr_per_joule=2.0e4,
            dark_rate_counts_s=5.0,
            read_noise_std_counts=1.5,
            full_well_counts=1.0e7,
            adc_bits=24,
            nonlinearity_curvature=0.0,
        ),
        random_seed=None,
    )
    obs = generate_synthetic_observation(
        base_m2, acq, observation_id="v06-m2-clean", use_sampled=False
    )
    identity, predictor = make_m2_cr_predictor(base_m2, acq)
    params = (
        ParameterSpec(
            name="electron_temperature_eV", unit="eV", role="free",
            value=1.8, lower=1.0, upper=5.0, transform="log", scale=0.3,
        ),
        ParameterSpec(
            name="neutral_argon_density_m3", unit="m^-3", role="free",
            value=7.0e20, lower=1.0e20, upper=1.0e22, transform="log", scale=0.5,
        ),
    )
    rep = run_synthetic_recovery_closed_loop(
        case_id="v06-m2-te-nar",
        forward_model=identity,
        predictor=predictor,
        observation=obs,
        parameters=params,
        truth_physical=truth,
        max_evaluations=120,
    )
    assert rep.result.status == "converged"
    for err in rep.parameter_errors:
        assert err.relative_error < 1e-3

    # Verify unknown parameter name is explicitly rejected.
    with pytest.raises(ValueError, match="unknown M2 CR parameter"):
        predictor({"bogus_param": 1.0})

    # Verify non-synthetic observation is rejected by closed-loop runner.
    fake_exp_obs = replace(obs, data_origin="experimental_unapproved")
    with pytest.raises(ValueError, match="synthetic_simulation"):
        run_synthetic_recovery_closed_loop(
            case_id="bad-origin",
            forward_model=identity,
            predictor=predictor,
            observation=fake_exp_obs,
            parameters=params,
            truth_physical=truth,
        )
