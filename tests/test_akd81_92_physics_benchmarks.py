# ruff: noqa: E501
"""Independent physics benchmarks for the AKD-81..92 research closure (no pinned summary numbers)."""

from __future__ import annotations

import math

import numpy as np
from scipy.sparse.linalg import expm_multiply

from arspectwin.atomic.data_hub.cross_section_rates import maxwellian_rate_from_cross_section
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    RateSystem,
    assemble_rate_matrix,
    solve_population,
)
from scripts.ar_cr_rate_conversion import (
    maxwellian_deexcitation_rate_from_effective_strength,
    maxwellian_excitation_rate_from_effective_strength,
)
from scripts.run_akd69_rr_definition_audit import _analytic_constant_threshold, _robust_maxwell


def _cs(e_ev: np.ndarray, sigma: np.ndarray, threshold: float) -> tuple[np.ndarray, np.ndarray]:
    return e_ev, np.where(e_ev >= threshold, sigma, 0.0)


def test_constant_threshold_cross_section_matches_analytic_maxwell_rate() -> None:
    threshold = 10.0
    sigma0 = 2.0e-20
    temp = 2.0
    grid = np.unique(np.concatenate(([0.0, 5.0, 9.0], np.geomspace(threshold, 200.0, 80))))
    _e, sigma = _cs(grid, sigma0, threshold)
    cs = type("CS", (), {"energy_grid_eV": tuple(grid), "cross_section_m2": tuple(sigma)})()
    shared = maxwellian_rate_from_cross_section(cs, temp)
    robust = _robust_maxwell(grid, sigma, temp, threshold_eV=threshold, cap_eV=200.0)
    analytic = _analytic_constant_threshold(sigma0, threshold, temp)
    assert analytic > 0.0
    assert abs(shared - analytic) / analytic < 2e-4
    assert abs(robust - analytic) / analytic < 2e-4


def test_independent_segment_integrator_does_not_bridge_internal_zero_gap() -> None:
    grid = np.asarray([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 10.0])
    sigma = np.asarray([1e-20, 1e-20, 0.0, 1e-20, 1e-20, 1e-20, 1e-20])
    robust = _robust_maxwell(grid, sigma, 2.0, threshold_eV=0.0, cap_eV=10.0)
    shared = maxwellian_rate_from_cross_section(type("CS", (), {"energy_grid_eV": tuple(grid), "cross_section_m2": tuple(sigma)})(), 2.0)
    assert robust > 0.0
    assert shared > robust * 1.1  # shared positive-only log interpolation bridges the explicit zero gap
    # Removing the zero gap must increase the robust integral.
    sigma_no_gap = np.ones_like(sigma) * 1e-20
    robust_no_gap = _robust_maxwell(grid, sigma_no_gap, 2.0, threshold_eV=0.0, cap_eV=10.0)
    assert robust_no_gap > robust


def test_adf04_upsilon_conversion_obeys_detailed_balance() -> None:
    te = np.asarray([1.0, 1.5, 2.0, 2.5, 3.0, 4.5])
    ups = np.ones_like(te)
    gap = 1.75
    g_lower, g_upper = 4, 6
    k_exc = maxwellian_excitation_rate_from_effective_strength(ups, te, lower_degeneracy=g_lower, gap_adf_eV=gap)
    k_deexc = maxwellian_deexcitation_rate_from_effective_strength(ups, te, upper_degeneracy=g_upper)
    expected = k_exc * (g_lower / g_upper) * np.exp(gap / te)
    assert np.all(k_exc > 0.0) and np.all(k_deexc > 0.0)
    assert np.allclose(k_deexc, expected, rtol=1e-12, atol=0.0)


def test_constant_threshold_rate_scales_with_threshold_factor_when_energy_axis_is_shifted() -> None:
    # If the same physical cross-section is shifted together with threshold (E_abs = E_kin + threshold),
    # the Maxwell rate acquires exp(-(threshold2-threshold1)/T) for equal kinetic-energy grid shapes.
    e_kin = np.geomspace(1e-3, 200.0, 400)
    sigma = np.full_like(e_kin, 1e-20)
    t1, t2 = 15.0, 16.0
    grid1 = e_kin + t1
    grid2 = e_kin + t2
    r1 = maxwellian_rate_from_cross_section(type("CS", (), {"energy_grid_eV": tuple(grid1), "cross_section_m2": tuple(sigma)})(), 2.0)
    r2 = maxwellian_rate_from_cross_section(type("CS", (), {"energy_grid_eV": tuple(grid2), "cross_section_m2": tuple(sigma)})(), 2.0)
    ratio = r2 / r1
    # For a threshold-shifted constant cross-section the exact Maxwell ratio includes both the
    # Boltzmann factor exp(-dt/T) and the (1 + threshold/T) phase-space factor.
    expected = _analytic_constant_threshold(1e-20, t2, 2.0) / _analytic_constant_threshold(1e-20, t1, 2.0)
    assert abs(ratio - expected) / expected < 5e-3
    boltzmann_only = math.exp(-(t2 - t1) / 2.0)
    assert abs(expected / boltzmann_only - (1.0 + t2 / 2.0) / (1.0 + t1 / 2.0)) < 1e-12


def test_qssa_elimination_reproduces_slow_manifold_and_particle_conservation() -> None:
    ids = ("slow_A", "slow_B", "fast_1", "fast_2")
    rates = [
        RateProcess("a_to_b", "slow_A", "slow_B", 1.0, "test", "slow"),
        RateProcess("b_to_a", "slow_B", "slow_A", 0.4, "test", "slow"),
        RateProcess("a_to_f1", "slow_A", "fast_1", 20.0, "test", "slow"),
        RateProcess("f1_to_a", "fast_1", "slow_A", 5.0, "test", "fast"),
        RateProcess("b_to_f2", "slow_B", "fast_2", 12.0, "test", "slow"),
        RateProcess("f2_to_b", "fast_2", "slow_B", 4.0, "test", "fast"),
        RateProcess("f1_to_f2", "fast_1", "fast_2", 8.0, "test", "fast"),
        RateProcess("f2_to_f1", "fast_2", "fast_1", 3.0, "test", "fast"),
    ]
    M = assemble_rate_matrix(ids, tuple(rates)).matrix_s
    slow = [0, 1]
    fast = [2, 3]
    M_ss = M[np.ix_(slow, slow)]
    M_sf = M[np.ix_(slow, fast)]
    M_fs = M[np.ix_(fast, slow)]
    M_ff = M[np.ix_(fast, fast)]
    Q = -np.linalg.solve(M_ff, M_fs)
    M_eff = M_ss + M_sf @ Q
    weights = np.ones(len(slow)) + np.sum(Q, axis=0)
    system = RateSystem(tuple(ids[i] for i in slow), M_eff, np.zeros(len(slow)))
    solved = solve_population(system, PopulationConstraint(1.0, weights=weights))
    n_s = np.asarray(solved.population_m3)
    n_f = Q @ n_s
    slow_residual = np.linalg.norm(M_eff @ n_s)
    fast_residual = np.linalg.norm(M_ff @ n_f + M_fs @ n_s)
    assert slow_residual < 1e-10
    assert fast_residual < 1e-10
    assert abs(float(n_s.sum() + n_f.sum()) - 1.0) < 1e-10
    assert np.all(n_s >= 0.0) and np.all(n_f >= 0.0)


def test_synthetic_transient_expm_preserves_mass_and_nonnegativity() -> None:
    ids = ("ArI", "ArII")
    rates = (
        RateProcess("ion", "ArI", "ArII", 2.0, "test", "ionization"),
        RateProcess("rec", "ArII", "ArI", 0.7, "test", "recombination"),
    )
    M = assemble_rate_matrix(ids, rates).matrix_s
    y0 = np.asarray([1.0, 0.0])
    times = np.asarray([0.0, 1e-3, 0.1, 1.0, 10.0])
    ys = [y0 if t == 0.0 else np.asarray(expm_multiply(M * t, y0), dtype=np.float64) for t in times]
    for y in ys:
        assert np.all(np.isfinite(y))
        assert abs(float(y.sum()) - 1.0) < 1e-12
        assert np.all(y >= -1e-12)
    # Analytical equilibrium is proportional to (rec, ion) for this two-state system.
    steady = ys[-1]
    assert abs(steady[1] / steady[0] - 2.0 / 0.7) < 1e-8
