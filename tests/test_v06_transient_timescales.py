"""V06-11 tests: CR rate-matrix relaxation timescales, stiffness, and HiPIMS QSS assessment."""

from __future__ import annotations

import numpy as np
import pytest

from arspectwin.kinetics.relaxation_timescales import (
    analyze_kinetic_relaxation_timescales,
    assess_quasi_steady_validity,
)
from arspectwin.kinetics.system import RateProcess, RateSystem, assemble_rate_matrix
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.m2_forward import M2SourceInput, calculate_m2_source
from tests.test_v06_m2_eedf_scenes import _synthetic_15_state_inputs


def test_analytic_two_state_relaxation_timescale() -> None:
    # Closed 2-state system: dn1/dt = -k12 n1 + k21 n2 -> exact decay rate = k12 + k21.
    k12 = 1.0e4
    k21 = 4.0e7
    system = assemble_rate_matrix(
        ("s1", "s2"),
        (
            RateProcess("p12", "s1", "s2", k12, "up", "test"),
            RateProcess("p21", "s2", "s1", k21, "down", "test"),
        ),
    )
    diag = analyze_kinetic_relaxation_timescales(system)
    assert diag.state_count == 2
    assert diag.asymptotically_stable is True
    assert diag.zero_mode_magnitude_s < 1e-8
    expected_tau = 1.0 / (k12 + k21)
    assert diag.fastest_relaxation_time_s == pytest.approx(expected_tau, rel=1e-12)
    assert diag.slowest_relaxation_time_s == pytest.approx(expected_tau, rel=1e-12)
    assert diag.stiffness_ratio == pytest.approx(1.0, rel=1e-12)
    assert diag.recommended_integrator == "explicit_non_stiff_acceptable"


def test_m2_15_state_stiffness_and_hipims_qss_breakdown() -> None:
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    src = calculate_m2_source(
        M2SourceInput(
            atomic=atomic,
            resonance=resonance,
            resonance_1s4_id="ar-i-1s4",
            resonance_1s2_id="ar-i-1s2",
            ground_mapped=ground,
            stepwise_mapped=stepwise,
            mixing_mapped=mixing,
            electron_temperature_eV=2.5,
            electron_density_m3=1.0e16,
            neutral_argon_density_m3=1.0e21,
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
    )
    diag = analyze_kinetic_relaxation_timescales(src.network.system)
    assert diag.state_count == 15
    assert diag.asymptotically_stable is True
    assert diag.stiffness_ratio > 100.0
    assert diag.recommended_integrator == "implicit_stiff_bdf_or_radau"
    # Fastest 4p radiative mode is tens of nanoseconds; slowest 4s metastable is microseconds+.
    assert 1e-9 < diag.fastest_relaxation_time_s < 1e-6
    assert diag.slowest_relaxation_time_s > 1e-5

    # For a 5 us HiPIMS pulse rise time, quasi-steady-state FAILS!
    hipims_front = assess_quasi_steady_validity(
        diag, pulse_timescale_s=5.0e-6, gate_width_s=1.0e-6
    )
    assert hipims_front.quasi_steady_valid is False
    assert hipims_front.gate_smearing_detected is True
    assert "FAILS" in hipims_front.assessment_note

    # Wide SR430 gate relative to pulse also flags gate smearing even when kinetics are fast.
    gate_smeared = assess_quasi_steady_validity(diag, pulse_timescale_s=10.0, gate_width_s=5.0)
    assert gate_smeared.gate_smearing_detected is True
    assert gate_smeared.quasi_steady_valid is False

    # For a 10 s DC steady discharge with a 1 ms gate, quasi-steady-state holds.
    dc_steady = assess_quasi_steady_validity(diag, pulse_timescale_s=10.0, gate_width_s=1.0e-3)
    assert dc_steady.gate_smearing_detected is False
    assert dc_steady.quasi_steady_valid is True


def test_relaxation_timescales_rejects_invalid_and_reducible_rate_matrices() -> None:
    # 1. Small-rate pure-loss open matrix must NOT bypass column-conservation check (C3).
    small_loss = RateSystem(
        state_ids=("a", "b"),
        matrix_s=np.array([[-1e-11, 0.0], [0.0, -1e-11]], dtype=np.float64),
        source_m3_s=np.zeros(2, dtype=np.float64),
    )
    with pytest.raises(ValueError, match="not column-conserved"):
        analyze_kinetic_relaxation_timescales(small_loss)

    # 2. Disconnected / reducible 4-state network at realistic 1.1e8 s^-1 scale (C3).
    r = 1.1e8
    disconnected = RateSystem(
        state_ids=("a1", "a2", "b1", "b2"),
        matrix_s=np.array(
            [
                [-1e4, r, 0.0, 0.0],
                [1e4, -r, 0.0, 0.0],
                [0.0, 0.0, -2e4, r],
                [0.0, 0.0, 2e4, -r],
            ],
            dtype=np.float64,
        ),
        source_m3_s=np.zeros(4, dtype=np.float64),
    )
    with pytest.raises(ValueError, match="closed communicating components"):
        analyze_kinetic_relaxation_timescales(disconnected)

    # 3. Non-Metzler negative off-diagonal matrix (C3).
    non_metzler = RateSystem(
        state_ids=("a", "b", "c"),
        matrix_s=np.array(
            [
                [-2.0, 1.0, -1.0],
                [1.0, -2.0, 2.0],
                [1.0, 1.0, -1.0],
            ],
            dtype=np.float64,
        ),
        source_m3_s=np.zeros(3, dtype=np.float64),
    )
    with pytest.raises(ValueError, match="Metzler"):
        analyze_kinetic_relaxation_timescales(non_metzler)

    # 4. Non-zero external source (open system) must be rejected (C3).
    open_source = RateSystem(
        state_ids=("a", "b"),
        matrix_s=np.array([[-1.0, 2.0], [1.0, -2.0]], dtype=np.float64),
        source_m3_s=np.array([1.0, 0.0], dtype=np.float64),
    )
    with pytest.raises(ValueError, match="source_m3_s"):
        analyze_kinetic_relaxation_timescales(open_source)

    # 5. All-zero column (disconnected absorbing state) and 1x1 matrix rejected.
    zero_col = RateSystem(
        state_ids=("a", "b"),
        matrix_s=np.array([[-1.0, 0.0], [1.0, 0.0]], dtype=np.float64),
        source_m3_s=np.zeros(2, dtype=np.float64),
    )
    with pytest.raises(ValueError, match="all-zero column"):
        analyze_kinetic_relaxation_timescales(zero_col)

    one_state = RateSystem(
        state_ids=("a",),
        matrix_s=np.zeros((1, 1), dtype=np.float64),
        source_m3_s=np.zeros(1, dtype=np.float64),
    )
    with pytest.raises(ValueError, match="size >= 2"):
        analyze_kinetic_relaxation_timescales(one_state)

    # 6. Invalid tolerance & QSS arguments rejected.
    valid_sys = assemble_rate_matrix(
        ("s1", "s2"),
        (
            RateProcess("p12", "s1", "s2", 1.0, "up", "test"),
            RateProcess("p21", "s2", "s1", 2.0, "down", "test"),
        ),
    )
    with pytest.raises(ValueError, match="column_conservation_tol"):
        analyze_kinetic_relaxation_timescales(valid_sys, column_conservation_tol=0.0)
    diag = analyze_kinetic_relaxation_timescales(valid_sys)
    with pytest.raises(ValueError, match="pulse_timescale_s"):
        assess_quasi_steady_validity(diag, pulse_timescale_s=0.0, gate_width_s=1e-3)
    with pytest.raises(ValueError, match="qss_ratio_limit"):
        assess_quasi_steady_validity(
            diag, pulse_timescale_s=1.0, gate_width_s=1e-3, qss_ratio_limit=1.0
        )
