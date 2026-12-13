"""V0.7-B tests: stiff ODE transient CR solver and finite-gate time-resolved SR430 observation."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.linalg import expm

from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError, ScanAxis, TimeBinSpec
from arspectwin.instrument.sr430 import SR430Configuration, SR430SyntheticCalibration
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix
from arspectwin.kinetics.transient_cr import (
    ConstantRateMatrixProvider,
    TransientPlasmaDrive,
    build_maxwellian_transient_provider,
    compare_transient_against_qss,
    solve_transient_cr,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.m2_forward import M2SourceInput, calculate_m2_source
from arspectwin.simulate.scene import SceneSpec, m2_scene_sources, observe_scene, synthesize_scene
from arspectwin.simulate.scene_observation import SR430SceneAcquisition
from arspectwin.simulate.transient_sr430 import (
    TransientSR430Acquisition,
    observe_transient_sr430,
)
from tests.test_v06_m2_eedf_scenes import _synthetic_15_state_inputs


def test_transient_cr_matches_expm_on_2_state_and_15_state_step_response() -> None:
    # 1. Exact 2-state step response verified against expm(M * t) @ n0.
    k12, k21 = 1.5e4, 3.0e7
    sys2 = assemble_rate_matrix(
        ("s1", "s2"),
        (
            RateProcess("p12", "s1", "s2", k12, "up", "test"),
            RateProcess("p21", "s2", "s1", k21, "down", "test"),
        ),
    )
    provider2 = ConstantRateMatrixProvider(sys2)
    n_tot = 1.0e21
    drive2 = TransientPlasmaDrive(
        time_s=(0.0, 2.0e-7),
        electron_temperature_eV=(2.0, 2.0),
        electron_density_m3=(1.0e17, 1.0e17),
        neutral_argon_density_m3=n_tot,
        line_of_sight_m=0.05,
    )
    t_eval = np.linspace(0.0, 2.0e-7, 25)
    y0_2 = np.array([n_tot, 0.0], dtype=np.float64)
    for method in ("Radau", "BDF"):
        sol = solve_transient_cr(
            provider2,
            drive2,
            initial_populations_m3=y0_2,
            eval_times_s=t_eval,
            method=method,  # type: ignore[arg-type]
            rtol=1e-10,
            atol_rel=1e-14,
        )
        assert sol.max_conservation_error < 1e-11
        assert sol.simulation_assumption_only is True
        assert sol.experimental_validation is False
        for idx, t_val in enumerate(t_eval.tolist()):
            ref = expm(sys2.matrix_s * t_val) @ y0_2
            np.testing.assert_allclose(sol.populations_m3[idx], ref, rtol=1e-7, atol=1e-11 * n_tot)

    # 2. Exact 15-state M2 step response against expm(M * t) @ n0 and steady-state convergence.
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    te_const = 2.5
    ne_const = 1.0e17
    m2_src = calculate_m2_source(
        M2SourceInput(
            atomic=atomic,
            resonance=resonance,
            resonance_1s4_id="ar-i-1s4",
            resonance_1s2_id="ar-i-1s2",
            ground_mapped=ground,
            stepwise_mapped=stepwise,
            mixing_mapped=mixing,
            electron_temperature_eV=te_const,
            electron_density_m3=ne_const,
            neutral_argon_density_m3=n_tot,
            line_of_sight_m=0.05,
            beta_1s4=0.01,
            beta_1s2=0.1,
            onset_policy="zero_onset",
            wavelength_medium=WavelengthMedium.AIR,
            source_bounds_m=(748.0e-9, 800.0e-9),
            sampling_fwhm_m=0.15e-9,
            intrinsic_gaussian_sigma_pm=20.0,
            source_grid_points=401,
        )
    )
    provider15 = build_maxwellian_transient_provider(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        temperature_grid_eV=(te_const,),
        beta_1s4=0.01,
        beta_1s2=0.1,
    )
    # Decomposed M_rad + n_e * K(T_e) must reproduce frozen assemble_temperature_node exactly.
    np.testing.assert_allclose(
        provider15.rate_matrix_s(te_const, ne_const),
        m2_src.network.system.matrix_s,
        rtol=1e-13,
        atol=0.0,
    )

    # Point-by-point expm comparison during transient evolution and steady-state limit at t -> inf.
    y0_15 = np.zeros(len(provider15.state_ids), dtype=np.float64)
    y0_15[0] = n_tot
    drive15 = TransientPlasmaDrive(
        time_s=(0.0, 5.0e-3),
        electron_temperature_eV=(te_const, te_const),
        electron_density_m3=(ne_const, ne_const),
        neutral_argon_density_m3=n_tot,
        line_of_sight_m=0.05,
    )
    t_grid_15 = np.array(
        [0.0, 1.0e-8, 5.0e-8, 2.0e-7, 1.0e-6, 1.0e-5, 1.0e-4, 5.0e-3], dtype=np.float64
    )
    sol15 = solve_transient_cr(
        provider15,
        drive15,
        initial_populations_m3=y0_15,
        eval_times_s=t_grid_15,
        method="Radau",
        rtol=1e-10,
        atol_rel=1e-16,
    )
    assert sol15.max_conservation_error < 1e-10
    for idx, t_val in enumerate(t_grid_15.tolist()):
        ref_vec = expm(m2_src.network.system.matrix_s * t_val) @ y0_15
        np.testing.assert_allclose(
            sol15.populations_m3[idx], ref_vec, rtol=1e-6, atol=1e-14 * n_tot
        )
    # Late-time convergence to existing steady-state solve_population (E2 limit <= 1e-8).
    np.testing.assert_allclose(
        sol15.populations_m3[-1], m2_src.solution.population_m3, rtol=1e-8, atol=0.0
    )


def test_hipims_pulsed_drive_qss_lag_and_transient_sr430_equivalence_and_guards() -> None:
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    n_tot = 1.0e21
    provider = build_maxwellian_transient_provider(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        temperature_grid_eV=np.linspace(0.8, 3.2, 9),
        beta_1s4=0.01,
        beta_1s2=0.1,
    )

    # 1. Stationary limit: constant steady-state population -> transient SR430 matches
    #    stationary observe_scene(..., SR430SceneAcquisition) to machine precision!
    te_ss, ne_ss = 2.0, 1.0e16
    m2_in = M2SourceInput(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        electron_temperature_eV=te_ss,
        electron_density_m3=ne_ss,
        neutral_argon_density_m3=n_tot,
        line_of_sight_m=0.05,
        beta_1s4=0.01,
        beta_1s2=0.1,
        onset_policy="zero_onset",
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.12e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )
    ss_res = calculate_m2_source(m2_in)
    ss_drive = TransientPlasmaDrive(
        time_s=(0.0, 2.0e-4),
        electron_temperature_eV=(te_ss, te_ss),
        electron_density_m3=(ne_ss, ne_ss),
        neutral_argon_density_m3=n_tot,
        line_of_sight_m=0.05,
    )
    ss_sol = solve_transient_cr(
        provider,
        ss_drive,
        initial_populations_m3=ss_res.solution.population_m3,
        eval_times_s=np.linspace(0.0, 2.0e-4, 21),
        rtol=1e-10,
        atol_rel=1e-16,
    )
    cfg = SR430Configuration(
        instrument_id="v07-transient-sr430",
        grating=2,
        entrance_slit_m=50e-6,
        exit_slit_m=100e-6,
        counting_settings_id="v07-pmt",
    )
    cal = SR430SyntheticCalibration(
        configuration=cfg,
        response_axis=ScanAxis(np.array([748.0, 800.0]) * 1e-9, WavelengthMedium.AIR),
        quantum_efficiency=(0.25, 0.25),
        collection_etendue_m2_sr=1.0e-12,
        monochromator_passband_m=0.12e-9,
        monochromator_transmission=0.30,
        wavelength_offset_m=0.0,
        dark_rate_counts_s=10.0,
        maximum_linear_rate_counts_s=1.0e12,
    )
    setpoints = ScanAxis(np.array([751.5, 753.0]) * 1e-9, WavelengthMedium.AIR)
    tb = TimeBinSpec(bin_width_s=1.0e-5, bin_count=10, time_zero_s=0.0)
    windows = (50, 50)

    stat_spec = SceneSpec(
        run_id="700000000001",
        sources=m2_scene_sources(m2_in),
        wavelength_medium=WavelengthMedium.AIR,
        transfer="optically_thin",
        observation="sr430_scan_expected_counts",
        evidence="simulation_assumption_only",
    )
    stat_obs = observe_scene(
        stat_spec,
        synthesize_scene(stat_spec, m2_in),
        SR430SceneAcquisition(
            setpoints=setpoints,
            time_bins=tb,
            acquired_windows=windows,
            configuration=cfg,
            calibration=cal,
            synthetic_test_only=True,
            random_seed=None,
        ),
    )
    trans_ss_obs = observe_transient_sr430(
        ss_sol,
        atomic,
        TransientSR430Acquisition(
            setpoints=setpoints,
            time_bins=tb,
            acquired_windows=windows,
            configuration=cfg,
            calibration=cal,
            synthetic_test_only=True,
            trigger_delay_s=0.0,
            trigger_jitter_std_s=0.0,
            quadrature_order=5,
        ),
        line_of_sight_m=0.05,
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.12e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )
    assert trans_ss_obs.observation_regime == "transient_time_resolved_synthetic"
    assert trans_ss_obs.experimental_validation is False
    np.testing.assert_allclose(
        trans_ss_obs.expected_total_counts,
        stat_obs.observation.native.expected_raw_counts,
        rtol=1e-9,
        atol=0.0,
    )
    for b_idx in range(tb.bin_count):
        np.testing.assert_allclose(
            trans_ss_obs.expected_counts_per_bin[:, b_idx],
            stat_obs.observation.native.expected_counts_per_bin * np.array(windows),
            rtol=1e-9,
            atol=0.0,
        )

    # 2. Pulsed HiPIMS drive: fast 5 us rise, 20 us peak, 35 us afterglow -> clear QSS lag!
    pulse_drive = TransientPlasmaDrive(
        time_s=(0.0, 5.0e-6, 10.0e-6, 30.0e-6, 35.0e-6, 70.0e-6),
        electron_temperature_eV=(0.9, 0.9, 3.0, 3.0, 0.9, 0.9),
        electron_density_m3=(1.0e15, 1.0e15, 2.0e17, 2.0e17, 5.0e15, 1.0e15),
        neutral_argon_density_m3=n_tot,
        line_of_sight_m=0.05,
    )
    y0_ground = np.zeros(len(provider.state_ids), dtype=np.float64)
    y0_ground[0] = n_tot
    pulse_sol = solve_transient_cr(
        provider,
        pulse_drive,
        initial_populations_m3=y0_ground,
        eval_times_s=np.linspace(0.0, 70.0e-6, 71),
        method="Radau",
        rtol=1e-8,
        atol_rel=1e-14,
    )
    assert pulse_sol.max_conservation_error < 1e-8
    qss_cmp = compare_transient_against_qss(pulse_sol, provider, pulse_drive)
    assert qss_cmp.max_excited_relative_lag > 0.2

    # Observe pulsed emission with trigger delay & Gaussian trigger jitter + reproducible Poisson.
    pulse_obs = observe_transient_sr430(
        pulse_sol,
        atomic,
        TransientSR430Acquisition(
            setpoints=setpoints,
            time_bins=TimeBinSpec(bin_width_s=5.0e-6, bin_count=10, time_zero_s=0.0),
            acquired_windows=(100, 100),
            configuration=cfg,
            calibration=cal,
            synthetic_test_only=True,
            trigger_delay_s=5.0e-6,
            trigger_jitter_std_s=1.0e-6,
            quadrature_order=5,
            jitter_quadrature_order=5,
            random_seed=20261213,
        ),
        line_of_sight_m=0.05,
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.12e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )
    assert pulse_obs.sampled_counts_per_bin is not None
    # Peak bin during the HiPIMS pulse far exceeds the late afterglow bin!
    peak_bin_idx = int(np.argmax(pulse_obs.expected_counts_per_bin[0]))
    assert 1 <= peak_bin_idx <= 6
    assert (
        pulse_obs.expected_counts_per_bin[0, peak_bin_idx]
        > 5.0 * pulse_obs.expected_counts_per_bin[0, -1]
    )

    # 3. Instantaneous peak-rate dead-time guard must reject spike above linear limit!
    low_limit_cal = SR430SyntheticCalibration(
        configuration=cfg,
        response_axis=cal.response_axis,
        quantum_efficiency=cal.quantum_efficiency,
        collection_etendue_m2_sr=cal.collection_etendue_m2_sr,
        monochromator_passband_m=cal.monochromator_passband_m,
        monochromator_transmission=cal.monochromator_transmission,
        wavelength_offset_m=0.0,
        dark_rate_counts_s=10.0,
        maximum_linear_rate_counts_s=(
            float(np.max(pulse_obs.peak_instantaneous_rate_counts_s)) * 0.5
        ),
    )
    with pytest.raises(ScanAcquisitionBlockedError, match="linear limit"):
        observe_transient_sr430(
            pulse_sol,
            atomic,
            TransientSR430Acquisition(
                setpoints=setpoints,
                time_bins=TimeBinSpec(bin_width_s=5.0e-6, bin_count=10, time_zero_s=0.0),
                acquired_windows=(100, 100),
                configuration=cfg,
                calibration=low_limit_cal,
                synthetic_test_only=True,
                trigger_delay_s=5.0e-6,
            ),
            line_of_sight_m=0.05,
            wavelength_medium=WavelengthMedium.AIR,
            source_bounds_m=(748.0e-9, 800.0e-9),
            sampling_fwhm_m=0.12e-9,
            intrinsic_gaussian_sigma_pm=20.0,
            source_grid_points=501,
        )

    # 4. Out-of-domain gate/jitter window, extrapolation, and missing calibration must reject.
    with pytest.raises(ValueError, match="outside solved ODE time span"):
        observe_transient_sr430(
            pulse_sol,
            atomic,
            TransientSR430Acquisition(
                setpoints=setpoints,
                time_bins=TimeBinSpec(bin_width_s=10.0e-6, bin_count=8, time_zero_s=0.0),
                acquired_windows=(10, 10),
                configuration=cfg,
                calibration=cal,
                synthetic_test_only=True,
            ),
            line_of_sight_m=0.05,
            wavelength_medium=WavelengthMedium.AIR,
            source_bounds_m=(748.0e-9, 800.0e-9),
            sampling_fwhm_m=0.12e-9,
            intrinsic_gaussian_sigma_pm=20.0,
            source_grid_points=501,
        )

    with pytest.raises(ValueError, match="extrapolation is forbidden"):
        pulse_drive.evaluate(1.0e-3)
    with pytest.raises(ValueError, match="extrapolation is forbidden"):
        provider.rate_matrix_s(5.0, 1.0e16)
    with pytest.raises(ScanAcquisitionBlockedError):
        observe_transient_sr430(
            pulse_sol,
            atomic,
            TransientSR430Acquisition(
                setpoints=setpoints,
                time_bins=TimeBinSpec(bin_width_s=5.0e-6, bin_count=2, time_zero_s=0.0),
                acquired_windows=(10, 10),
                configuration=cfg,
                calibration=None,
                synthetic_test_only=True,
            ),
            line_of_sight_m=0.05,
            wavelength_medium=WavelengthMedium.AIR,
            source_bounds_m=(748.0e-9, 800.0e-9),
            sampling_fwhm_m=0.12e-9,
            intrinsic_gaussian_sigma_pm=20.0,
            source_grid_points=501,
        )


def test_transient_trigger_delay_jitter_and_input_validation() -> None:
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    n_tot = 1.0e21
    provider = build_maxwellian_transient_provider(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        temperature_grid_eV=np.linspace(0.9, 3.0, 5),
        beta_1s4=0.01,
        beta_1s2=0.1,
    )
    drive = TransientPlasmaDrive(
        time_s=(0.0, 15.0e-6, 17.0e-6, 30.0e-6, 32.0e-6, 60.0e-6),
        electron_temperature_eV=(0.9, 0.9, 3.0, 3.0, 0.9, 0.9),
        electron_density_m3=(1.0e15, 1.0e15, 2.0e17, 2.0e17, 1.0e15, 1.0e15),
        neutral_argon_density_m3=n_tot,
        line_of_sight_m=0.05,
    )
    y0 = np.zeros(len(provider.state_ids), dtype=np.float64)
    y0[0] = n_tot
    sol = solve_transient_cr(
        provider,
        drive,
        initial_populations_m3=y0,
        eval_times_s=np.linspace(0.0, 60.0e-6, 61),
        method="BDF",
        rtol=1e-8,
        atol_rel=1e-14,
    )
    assert sol.method == "BDF"
    assert sol.max_conservation_error < 1e-8

    cfg = SR430Configuration(
        instrument_id="v07-jitter-sr430",
        grating=2,
        entrance_slit_m=50e-6,
        exit_slit_m=100e-6,
        counting_settings_id="v07-pmt",
    )
    cal = SR430SyntheticCalibration(
        configuration=cfg,
        response_axis=ScanAxis(np.array([748.0, 800.0]) * 1e-9, WavelengthMedium.AIR),
        quantum_efficiency=(0.25, 0.25),
        collection_etendue_m2_sr=1.0e-12,
        monochromator_passband_m=0.12e-9,
        monochromator_transmission=0.30,
        wavelength_offset_m=0.0,
        dark_rate_counts_s=5.0,
        maximum_linear_rate_counts_s=1.0e12,
    )
    setpoints = ScanAxis(np.array([751.5]) * 1e-9, WavelengthMedium.AIR)
    tb = TimeBinSpec(bin_width_s=5.0e-6, bin_count=6, time_zero_s=0.0)

    obs_no_jitter = observe_transient_sr430(
        sol,
        atomic,
        TransientSR430Acquisition(
            setpoints=setpoints,
            time_bins=tb,
            acquired_windows=(20,),
            configuration=cfg,
            calibration=cal,
            synthetic_test_only=True,
            trigger_delay_s=10.0e-6,
            trigger_jitter_std_s=0.0,
        ),
        line_of_sight_m=0.05,
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.12e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=401,
    )
    obs_with_jitter = observe_transient_sr430(
        sol,
        atomic,
        TransientSR430Acquisition(
            setpoints=setpoints,
            time_bins=tb,
            acquired_windows=(20,),
            configuration=cfg,
            calibration=cal,
            synthetic_test_only=True,
            trigger_delay_s=10.0e-6,
            trigger_jitter_std_s=2.0e-6,
        ),
        line_of_sight_m=0.05,
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.12e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=401,
    )
    # Pre-pulse bin [10, 15] us receives smeared pulse counts once trigger jitter > 0!
    assert (
        obs_with_jitter.expected_counts_per_bin[0, 0]
        > obs_no_jitter.expected_counts_per_bin[0, 0] * 1.5
    )

    # Validation guards: non-stiff solver, non-conserved initial pop, non-monotonic eval times.
    with pytest.raises(ValueError, match="implicit stiff method"):
        solve_transient_cr(
            provider,
            drive,
            initial_populations_m3=y0,
            eval_times_s=np.linspace(0.0, 60.0e-6, 10),
            method="RK45",  # type: ignore[arg-type]
        )
    bad_y0 = y0.copy()
    bad_y0[0] *= 0.5
    with pytest.raises(ValueError, match="conservation error"):
        solve_transient_cr(
            provider,
            drive,
            initial_populations_m3=bad_y0,
            eval_times_s=np.linspace(0.0, 60.0e-6, 10),
        )
    with pytest.raises(ValueError, match="strictly increasing"):
        solve_transient_cr(
            provider,
            drive,
            initial_populations_m3=y0,
            eval_times_s=np.array([0.0, 20.0e-6, 10.0e-6]),
        )


def test_transient_c1_delayed_short_pulse_c2_gate_edges_r1_r2_r3_s1() -> None:
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    n_tot = 1.0e21
    provider = build_maxwellian_transient_provider(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        temperature_grid_eV=np.linspace(0.8, 3.2, 9),
        beta_1s4=0.01,
        beta_1s2=0.1,
    )

    # S1: Arrhenius log-linear 1/T_e interpolation stays accurate at cold midpoint Te=0.95 eV.
    mid_exact = calculate_m2_source(
        M2SourceInput(
            atomic=atomic,
            resonance=resonance,
            resonance_1s4_id="ar-i-1s4",
            resonance_1s2_id="ar-i-1s2",
            ground_mapped=ground,
            stepwise_mapped=stepwise,
            mixing_mapped=mixing,
            electron_temperature_eV=0.95,
            electron_density_m3=1.0e16,
            neutral_argon_density_m3=n_tot,
            line_of_sight_m=0.05,
            beta_1s4=0.01,
            beta_1s2=0.1,
            onset_policy="zero_onset",
            wavelength_medium=WavelengthMedium.AIR,
            source_bounds_m=(748.0e-9, 800.0e-9),
            sampling_fwhm_m=0.15e-9,
            intrinsic_gaussian_sigma_pm=20.0,
            source_grid_points=201,
        )
    ).network.system.matrix_s
    mid_interp = provider.rate_matrix_s(0.95, 1.0e16)
    # Column 0 (ground -> excited) excitation rates agree within 5% (vs >230% for linear).
    exc_exact = mid_exact[1:, 0]
    exc_interp = mid_interp[1:, 0]
    assert float(np.max(np.abs(exc_interp - exc_exact) / exc_exact)) < 0.05
    # Exact zero column sum preserved.
    col_scale = np.max(np.abs(mid_interp), axis=0)
    assert float(np.max(np.abs(mid_interp.sum(axis=0)) / col_scale)) < 1e-13

    # C1: Delayed 10 us pulse after 400 us flat idle must NEVER be stepped over by Radau/BDF!
    delayed_drive = TransientPlasmaDrive(
        time_s=(0.0, 400.0e-6, 402.0e-6, 412.0e-6, 414.0e-6, 1000.0e-6),
        electron_temperature_eV=(0.8, 0.8, 3.0, 3.0, 0.8, 0.8),
        electron_density_m3=(1.0e15, 1.0e15, 2.0e17, 2.0e17, 1.0e15, 1.0e15),
        neutral_argon_density_m3=n_tot,
        line_of_sight_m=0.05,
    )
    y0 = np.zeros(len(provider.state_ids), dtype=np.float64)
    y0[0] = n_tot
    t_chk = np.array([0.0, 400.0e-6, 410.0e-6, 1000.0e-6], dtype=np.float64)
    ref_sol = solve_transient_cr(
        provider,
        delayed_drive,
        initial_populations_m3=y0,
        eval_times_s=t_chk,
        method="Radau",
        rtol=1e-10,
        atol_rel=1e-16,
        max_step_s=1.0e-6,
    )
    for method in ("Radau", "BDF"):
        sol_default = solve_transient_cr(
            provider,
            delayed_drive,
            initial_populations_m3=y0,
            eval_times_s=t_chk,
            method=method,  # type: ignore[arg-type]
        )
        assert sol_default.segment_count == 5
        # Excited density at t=410 us must match fine-step reference closely (not skipped!).
        np.testing.assert_allclose(
            sol_default.populations_m3[2], ref_sol.populations_m3[2], rtol=1e-4, atol=1e-13 * n_tot
        )

    # R2: evaluate_at rejects empty arrays and out-of-span queries.
    with pytest.raises(ValueError, match="non-empty"):
        ref_sol.evaluate_at(np.array([], dtype=np.float64))
    with pytest.raises(ValueError, match="outside solved span"):
        ref_sol.evaluate_at(2.0e-3)

    # R1: compare_transient_against_qss fails clearly when n_e = 0 (rank < N - 1).
    zero_ne_drive = TransientPlasmaDrive(
        time_s=(0.0, 80.0e-6),
        electron_temperature_eV=(1.0, 1.0),
        electron_density_m3=(0.0, 0.0),
        neutral_argon_density_m3=n_tot,
        line_of_sight_m=0.05,
    )
    zero_sol = solve_transient_cr(
        provider, zero_ne_drive, initial_populations_m3=y0, eval_times_s=np.linspace(0, 80e-6, 9)
    )
    with pytest.raises(ValueError, match="QSS is undefined"):
        compare_transient_against_qss(zero_sol, provider, zero_ne_drive)

    # C2: Gate [0, 100 us] on ODE [0, 80 us] must fail even though 2-pt GL nodes lie in (0, 80 us)!
    cfg = SR430Configuration(
        instrument_id="v07-edge-sr430",
        grating=2,
        entrance_slit_m=50e-6,
        exit_slit_m=100e-6,
        counting_settings_id="v07-pmt",
    )
    cal = SR430SyntheticCalibration(
        configuration=cfg,
        response_axis=ScanAxis(np.array([748.0, 800.0]) * 1e-9, WavelengthMedium.AIR),
        quantum_efficiency=(0.25, 0.25),
        collection_etendue_m2_sr=1.0e-12,
        monochromator_passband_m=0.12e-9,
        monochromator_transmission=0.30,
        wavelength_offset_m=0.0,
        dark_rate_counts_s=5.0,
        maximum_linear_rate_counts_s=1.0e12,
    )
    sp = ScanAxis(np.array([751.5]) * 1e-9, WavelengthMedium.AIR)
    with pytest.raises(ValueError, match="outside solved ODE time span"):
        observe_transient_sr430(
            zero_sol,
            atomic,
            TransientSR430Acquisition(
                setpoints=sp,
                time_bins=TimeBinSpec(bin_width_s=100.0e-6, bin_count=1, time_zero_s=0.0),
                acquired_windows=(10,),
                configuration=cfg,
                calibration=cal,
                synthetic_test_only=True,
                quadrature_order=2,
            ),
            wavelength_medium=WavelengthMedium.AIR,
            source_bounds_m=(748.0e-9, 800.0e-9),
            sampling_fwhm_m=0.12e-9,
            intrinsic_gaussian_sigma_pm=20.0,
            source_grid_points=201,
        )

    # R3: bool rejection, configuration mismatch, LOS mismatch, and config hash sensitivity.
    with pytest.raises(ValueError, match="trigger_delay_s"):
        TransientSR430Acquisition(
            setpoints=sp,
            time_bins=TimeBinSpec(bin_width_s=10.0e-6, bin_count=2, time_zero_s=0.0),
            acquired_windows=(10,),
            configuration=cfg,
            calibration=cal,
            synthetic_test_only=True,
            trigger_delay_s=True,  # type: ignore[arg-type]
        )
    other_cfg = SR430Configuration(
        instrument_id="other-sr430",
        grating=1,
        entrance_slit_m=50e-6,
        exit_slit_m=100e-6,
        counting_settings_id="v07-pmt",
    )
    with pytest.raises(ValueError, match="configuration differ"):
        observe_transient_sr430(
            zero_sol,
            atomic,
            TransientSR430Acquisition(
                setpoints=sp,
                time_bins=TimeBinSpec(bin_width_s=10.0e-6, bin_count=2, time_zero_s=0.0),
                acquired_windows=(10,),
                configuration=other_cfg,
                calibration=cal,
                synthetic_test_only=True,
            ),
            wavelength_medium=WavelengthMedium.AIR,
            source_bounds_m=(748.0e-9, 800.0e-9),
            sampling_fwhm_m=0.12e-9,
            intrinsic_gaussian_sigma_pm=20.0,
            source_grid_points=201,
        )
    with pytest.raises(ValueError, match="differs from solved drive line_of_sight_m"):
        observe_transient_sr430(
            zero_sol,
            atomic,
            TransientSR430Acquisition(
                setpoints=sp,
                time_bins=TimeBinSpec(bin_width_s=10.0e-6, bin_count=2, time_zero_s=0.0),
                acquired_windows=(10,),
                configuration=cfg,
                calibration=cal,
                synthetic_test_only=True,
            ),
            line_of_sight_m=0.25,
            wavelength_medium=WavelengthMedium.AIR,
            source_bounds_m=(748.0e-9, 800.0e-9),
            sampling_fwhm_m=0.12e-9,
            intrinsic_gaussian_sigma_pm=20.0,
            source_grid_points=201,
        )
    acq_ok = TransientSR430Acquisition(
        setpoints=sp,
        time_bins=TimeBinSpec(bin_width_s=10.0e-6, bin_count=2, time_zero_s=0.0),
        acquired_windows=(10,),
        configuration=cfg,
        calibration=cal,
        synthetic_test_only=True,
    )
    obs_a = observe_transient_sr430(
        zero_sol,
        atomic,
        acq_ok,
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.12e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=201,
    )
    obs_b = observe_transient_sr430(
        zero_sol,
        atomic,
        acq_ok,
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.12e-9,
        intrinsic_gaussian_sigma_pm=30.0,
        source_grid_points=201,
    )
    assert obs_a.configuration_sha256 != obs_b.configuration_sha256
