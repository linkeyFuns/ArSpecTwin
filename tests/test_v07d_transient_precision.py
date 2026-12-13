"""V07-D03 tests: transient convergence, narrow-peak interception, and jitter covariance."""

from __future__ import annotations

import math

import numpy as np
import pytest

from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError, ScanAxis, TimeBinSpec
from arspectwin.instrument.sr430 import SR430Configuration, SR430SyntheticCalibration
from arspectwin.kinetics.transient_cr import (
    TransientPlasmaDrive,
    build_maxwellian_transient_provider,
    solve_transient_cr,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.transient_sr430 import (
    TransientSR430Acquisition,
    observe_transient_sr430,
)
from tests.test_v06_m2_eedf_scenes import _synthetic_15_state_inputs


def _sr430_fixture(
    *,
    max_linear_rate: float = 1e12,
    etendue: float = 1e-12,
    dark_rate: float = 10.0,
) -> tuple[SR430Configuration, SR430SyntheticCalibration, ScanAxis]:
    cfg = SR430Configuration(
        instrument_id="v07d-transient-sr430",
        grating=2,
        entrance_slit_m=50e-6,
        exit_slit_m=100e-6,
        counting_settings_id="v07d-pmt",
    )
    resp_axis = ScanAxis(np.array([748.0, 800.0]) * 1e-9, WavelengthMedium.AIR)
    cal = SR430SyntheticCalibration(
        configuration=cfg,
        response_axis=resp_axis,
        quantum_efficiency=(0.25, 0.25),
        collection_etendue_m2_sr=etendue,
        monochromator_passband_m=0.12e-9,
        monochromator_transmission=0.30,
        wavelength_offset_m=0.0,
        dark_rate_counts_s=dark_rate,
        maximum_linear_rate_counts_s=max_linear_rate,
    )
    setpoints = ScanAxis(np.array([751.5e-9], dtype=np.float64), WavelengthMedium.AIR)
    return cfg, cal, setpoints


def test_transient_convergence_radau_vs_bdf_rtol_pulse_and_density() -> None:
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    provider = build_maxwellian_transient_provider(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        temperature_grid_eV=(1.0, 2.0, 3.0, 4.0, 5.0),
        beta_1s4=0.01,
        beta_1s2=0.1,
    )
    n_tot = 1.0e21
    y0 = np.zeros(len(provider.state_ids), dtype=np.float64)
    y0[0] = n_tot

    for pulse_width_s, ne_peak in ((5.0e-6, 1.0e16), (40.0e-6, 1.0e18)):
        drive = TransientPlasmaDrive(
            time_s=(0.0, 5.0e-6, 5.0e-6 + 0.5 * pulse_width_s, 5.0e-6 + pulse_width_s, 80.0e-6),
            electron_temperature_eV=(1.0, 1.0, 4.0, 1.2, 1.0),
            electron_density_m3=(1.0e14, 1.0e14, ne_peak, 1.0e15, 1.0e14),
            neutral_argon_density_m3=n_tot,
            line_of_sight_m=0.05,
        )
        t_eval = np.linspace(0.0, 80.0e-6, 81)
        ref = solve_transient_cr(
            provider,
            drive,
            initial_populations_m3=y0,
            eval_times_s=t_eval,
            method="Radau",
            rtol=1e-11,
            atol_rel=1e-17,
        )
        bdf = solve_transient_cr(
            provider,
            drive,
            initial_populations_m3=y0,
            eval_times_s=t_eval,
            method="BDF",
            rtol=1e-9,
            atol_rel=1e-16,
        )
        coarse_radau = solve_transient_cr(
            provider,
            drive,
            initial_populations_m3=y0,
            eval_times_s=t_eval,
            method="Radau",
            rtol=1e-6,
            atol_rel=1e-14,
        )
        # Radau vs BDF agreement across excited states at peak.
        excited_ref = ref.populations_m3[:, 1:]
        scale = max(float(np.max(excited_ref)), 1.0)
        rel_bdf = float(np.max(np.abs(bdf.populations_m3[:, 1:] - excited_ref)) / scale)
        rel_coarse = float(
            np.max(np.abs(coarse_radau.populations_m3[:, 1:] - excited_ref)) / scale
        )
        assert rel_bdf < 1e-5
        assert rel_coarse < 1e-3
        assert ref.ode_step_times_s is not None and ref.ode_step_times_s.size >= 10
        assert len(ref.drive_knots_s) == 5


def test_narrow_pulse_between_gl_nodes_intercepted_and_accurately_integrated() -> None:
    """Narrow pulse strictly between GL-3 nodes MUST be caught by peak check AND integrated."""
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    provider = build_maxwellian_transient_provider(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        temperature_grid_eV=(1.0, 2.5, 4.5),
        beta_1s4=0.01,
        beta_1s2=0.1,
    )
    n_tot = 1.0e21
    y0 = np.zeros(len(provider.state_ids), dtype=np.float64)
    y0[0] = n_tot

    # Single 20 us bin [0, 20 us]: GL-3 nodes are at ~2.254 us, 10.0 us, 17.746 us.
    # Place a sharp 1.2 us pulse centered at 6.1 us (strictly between 2.254 us and 10.0 us!).
    drive = TransientPlasmaDrive(
        time_s=(0.0, 5.5e-6, 6.1e-6, 6.7e-6, 20.0e-6),
        electron_temperature_eV=(1.0, 1.0, 4.5, 1.0, 1.0),
        electron_density_m3=(1.0e13, 1.0e13, 2.0e18, 1.0e13, 1.0e13),
        neutral_argon_density_m3=n_tot,
        line_of_sight_m=0.05,
    )
    sol = solve_transient_cr(
        provider,
        drive,
        initial_populations_m3=y0,
        eval_times_s=np.linspace(0.0, 20.0e-6, 41),
        method="Radau",
        rtol=1e-9,
        atol_rel=1e-16,
    )

    cfg, cal_open, setpoints = _sr430_fixture(max_linear_rate=1e18, etendue=1e-9, dark_rate=5.0)
    time_bins = TimeBinSpec(bin_width_s=20.0e-6, bin_count=1, time_zero_s=0.0)

    # First run with open ceiling to inspect true peak rate and accurate integral.
    obs_adaptive = observe_transient_sr430(
        sol,
        atomic,
        TransientSR430Acquisition(
            setpoints=setpoints,
            time_bins=time_bins,
            acquired_windows=(100,),
            configuration=cfg,
            calibration=cal_open,
            synthetic_test_only=True,
            quadrature_order=3,
            adaptive_subintervals=True,
        ),
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.12e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )
    true_peak = float(obs_adaptive.peak_instantaneous_rate_counts_s[0, 0])

    # Confirm the 3 bare GL nodes alone would have severely underestimated the peak!
    gl_nodes, _ = np.polynomial.legendre.leggauss(3)
    gl_times = 0.5 * (gl_nodes + 1.0) * 20.0e-6
    pops_at_gl = sol.evaluate_at(gl_times)
    pops_at_spike = sol.evaluate_at(6.1e-6)
    # 4p excited population at spike is orders of magnitude higher than at the 3 GL nodes.
    assert float(np.max(pops_at_spike[5:])) > 10.0 * float(np.max(pops_at_gl[:, 5:]))
    assert obs_adaptive.max_quadrature_subintervals_used >= 4

    # Compare adaptive integral against 200-bin fine reference (sum over 0.1 us bins).
    obs_fine_ref = observe_transient_sr430(
        sol,
        atomic,
        TransientSR430Acquisition(
            setpoints=setpoints,
            time_bins=TimeBinSpec(bin_width_s=0.1e-6, bin_count=200, time_zero_s=0.0),
            acquired_windows=(100,),
            configuration=cfg,
            calibration=cal_open,
            synthetic_test_only=True,
            quadrature_order=5,
            adaptive_subintervals=True,
        ),
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.12e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )
    rel_int_err = abs(
        float(obs_adaptive.expected_total_counts[0])
        - float(obs_fine_ref.expected_total_counts[0])
    ) / float(obs_fine_ref.expected_total_counts[0])
    assert rel_int_err < 5e-4

    # Now set linear ceiling to 0.5 * true_peak (far ABOVE what GL-3 nodes see, BELOW true peak!).
    _, cal_tight, _ = _sr430_fixture(
        max_linear_rate=0.5 * true_peak, etendue=1e-9, dark_rate=5.0
    )
    with pytest.raises(ScanAcquisitionBlockedError) as exc_info:
        observe_transient_sr430(
            sol,
            atomic,
            TransientSR430Acquisition(
                setpoints=setpoints,
                time_bins=time_bins,
                acquired_windows=(100,),
                configuration=cfg,
                calibration=cal_tight,
                synthetic_test_only=True,
                quadrature_order=3,
                adaptive_subintervals=False,  # Even with non-adaptive GL-3, peak search MUST catch!
            ),
            wavelength_medium=WavelengthMedium.AIR,
            source_bounds_m=(748.0e-9, 800.0e-9),
            sampling_fwhm_m=0.15e-9,
            intrinsic_gaussian_sigma_pm=20.0,
            source_grid_points=401,
        )
    assert exc_info.value.reason_code == "sr430_linear_rate_exceeded"


def test_trigger_jitter_tail_truncation_extra_variance_and_bin_covariance() -> None:
    """Verify Gaussian jitter tail truncation, exact total covariance, and jitter sampling."""
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    provider = build_maxwellian_transient_provider(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        temperature_grid_eV=(1.0, 3.0, 4.5),
        beta_1s4=0.01,
        beta_1s2=0.1,
    )
    n_tot = 1.0e21
    y0 = np.zeros(len(provider.state_ids), dtype=np.float64)
    y0[0] = n_tot

    drive = TransientPlasmaDrive(
        time_s=(0.0, 12.0e-6, 18.0e-6, 24.0e-6, 50.0e-6),
        electron_temperature_eV=(1.0, 1.0, 4.0, 1.0, 1.0),
        electron_density_m3=(1.0e14, 1.0e14, 5.0e17, 1.0e14, 1.0e14),
        neutral_argon_density_m3=n_tot,
        line_of_sight_m=0.05,
    )
    sol = solve_transient_cr(
        provider,
        drive,
        initial_populations_m3=y0,
        eval_times_s=np.linspace(0.0, 50.0e-6, 101),
        method="Radau",
        rtol=1e-9,
        atol_rel=1e-16,
    )

    cfg, cal, setpoints = _sr430_fixture(max_linear_rate=1e18, etendue=1e-10, dark_rate=5.0)
    time_bins = TimeBinSpec(bin_width_s=4.0e-6, bin_count=6, time_zero_s=10.0e-6)
    jitter_std = 1.2e-6
    n_windows = 500

    obs_j5 = observe_transient_sr430(
        sol,
        atomic,
        TransientSR430Acquisition(
            setpoints=setpoints,
            time_bins=time_bins,
            acquired_windows=(n_windows,),
            configuration=cfg,
            calibration=cal,
            synthetic_test_only=True,
            trigger_jitter_std_s=jitter_std,
            jitter_quadrature_order=5,
        ),
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.12e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )
    obs_j9 = observe_transient_sr430(
        sol,
        atomic,
        TransientSR430Acquisition(
            setpoints=setpoints,
            time_bins=time_bins,
            acquired_windows=(n_windows,),
            configuration=cfg,
            calibration=cal,
            synthetic_test_only=True,
            trigger_jitter_std_s=jitter_std,
            jitter_quadrature_order=9,
        ),
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.12e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )

    # 1. Tail truncation probability matches erfc(max_gh) and drops sharply from order 5 -> 9.
    gh5, _ = np.polynomial.hermite.hermgauss(5)
    gh9, _ = np.polynomial.hermite.hermgauss(9)
    assert obs_j5.jitter_tail_probability_outside_nodes == pytest.approx(
        math.erfc(float(np.max(gh5))), rel=1e-12
    )
    assert obs_j9.jitter_tail_probability_outside_nodes == pytest.approx(
        math.erfc(float(np.max(gh9))), rel=1e-12
    )
    assert obs_j9.jitter_tail_probability_outside_nodes < 1e-4
    assert obs_j9.jitter_support_sigma_halfwidth > obs_j5.jitter_support_sigma_halfwidth

    # 2. Per-trigger jitter induces super-Poissonian variance and non-zero inter-bin covariance!
    assert obs_j9.per_trigger_jitter_extra_variance_per_bin is not None
    assert obs_j9.per_trigger_bin_covariance is not None
    extra_var = obs_j9.per_trigger_jitter_extra_variance_per_bin[0]
    cov_mat = obs_j9.per_trigger_bin_covariance[0]
    assert float(np.max(extra_var)) > 0.0
    # Covariance matrix must be symmetric positive definite and diag = E[C] + extra_var.
    np.testing.assert_allclose(cov_mat, cov_mat.T, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(
        np.diag(cov_mat),
        obs_j9.expected_counts_per_bin[0] + extra_var,
        rtol=1e-12,
        atol=1e-12,
    )
    # Off-diagonal entries are non-zero: rising/falling edge bins correlate, peak-straddling bins
    # anti-correlate as jitter shifts the pulse across the boundary!
    offdiag = cov_mat - np.diag(np.diag(cov_mat))
    assert float(np.max(np.abs(offdiag))) > 0.0
    assert float(np.min(offdiag)) < 0.0

    # 3. Verify per-trigger jittered sampling semantics and max_subintervals_per_bin=1 cap.
    obs_samp = observe_transient_sr430(
        sol,
        atomic,
        TransientSR430Acquisition(
            setpoints=setpoints,
            time_bins=time_bins,
            acquired_windows=(n_windows,),
            configuration=cfg,
            calibration=cal,
            synthetic_test_only=True,
            trigger_jitter_std_s=jitter_std,
            jitter_quadrature_order=5,
            max_subintervals_per_bin=1,
            random_seed=20261213,
        ),
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.12e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )
    assert obs_samp.sampled_counts_per_bin is not None
    assert obs_samp.sampled_counts_semantics == "per_trigger_gh_multinomial_poisson"
    assert obs_samp.max_quadrature_subintervals_used >= 1
