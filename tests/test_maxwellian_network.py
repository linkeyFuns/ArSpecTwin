"""Analytic pair balance and closed-network limits, not mock solver behavior."""

from dataclasses import replace
from importlib import import_module
from math import exp

import numpy as np
import pytest
from test_reduced_cr import _atomic_snapshot

from arspectwin.kinetics.system import PopulationConstraint, solve_population


def module():
    return import_module("arspectwin.kinetics.maxwellian_network")


def coefficients():
    cls = module().GroundExcitationCoefficient
    return (cls("source-4s", "4s", 1.0, 2e-16), cls("source-4p", "4p", 2.0, 4e-16))


def network(**changes):
    arguments = dict(
        electron_temperature_eV=2.0,
        electron_density_m3=1e16,
        ground_state_id="ground",
        ground_degeneracy=1,
        distribution_model="Maxwellian",
        include_deexcitation=True,
        include_radiation=True,
    )
    arguments.update(changes)
    return module().assemble_maxwellian_network(_atomic_snapshot(), coefficients(), **arguments)


def test_deexcitation_uses_correct_weight_ratio_and_positive_exponent():
    value = module().maxwellian_deexcitation_coefficient(
        2e-16,
        gap_eV=1.0,
        temperature_eV=2.0,
        lower_degeneracy=1,
        upper_degeneracy=3,
    )
    assert value == pytest.approx(2e-16 * exp(0.5) / 3, rel=1e-14)


def test_log_domain_avoids_intermediate_exponential_overflow():
    value = module().maxwellian_deexcitation_coefficient(
        1e-300,
        gap_eV=1000.0,
        temperature_eV=1.0,
        lower_degeneracy=1,
        upper_degeneracy=1,
    )
    assert value == pytest.approx(1.970071114017047e134, rel=2e-13)


@pytest.mark.parametrize(
    "change",
    [
        {"excitation_rate_m3_s": 0.0},
        {"excitation_rate_m3_s": float("nan")},
        {"gap_eV": -1.0},
        {"gap_eV": float("inf")},
        {"temperature_eV": 0.0},
        {"upper_degeneracy": 0},
        {"lower_degeneracy": 1.5},
        {"upper_degeneracy": True},
        {"gap_eV": 2000.0, "temperature_eV": 1.0},
    ],
)
def test_invalid_or_overflowed_detailed_balance_is_rejected(change):
    arguments = dict(
        excitation_rate_m3_s=1e-300,
        gap_eV=1.0,
        temperature_eV=2.0,
        lower_degeneracy=1,
        upper_degeneracy=3,
    )
    arguments.update(change)
    with pytest.raises(ValueError):
        module().maxwellian_deexcitation_coefficient(**arguments)


def test_network_has_ne_scaled_pairs_and_column_conservation():
    result = network()
    assert result.system.state_ids == ("ground", "4s", "4p")
    assert len(result.active_processes) == 5
    assert result.disabled_processes == ()
    assert np.allclose(result.system.matrix_s.sum(axis=0), 0.0, atol=1e-14)
    assert result.system.matrix_s[1, 0] == pytest.approx(2.0)
    assert result.system.matrix_s[2, 0] == pytest.approx(4.0)
    assert result.system.matrix_s[1, 2] == 4.0  # actual synthetic radiative A
    doubled = network(electron_density_m3=2e16)
    assert doubled.system.matrix_s[2, 0] == pytest.approx(8.0)
    assert doubled.system.matrix_s[1, 2] == 4.0  # photons do not scale with ne


def test_pure_collisions_recover_boltzmann_ratios_and_pair_flux_balance():
    result = network(include_radiation=False)
    solution = solve_population(result.system, PopulationConstraint(total_density_m3=1.0))
    expected = np.array([1.0, 3 * exp(-0.5), 5 * exp(-1.0)])
    expected /= expected.sum()
    assert np.allclose(solution.population_m3, expected, rtol=1e-12)
    assert len(result.disabled_processes) == 1
    for pair in result.collision_pairs:
        i = result.system.state_ids.index(pair.level_id)
        assert solution.population_m3[0] * pair.excitation_rate_m3_s == pytest.approx(
            solution.population_m3[i] * pair.deexcitation_rate_m3_s, rel=1e-12
        )


def test_radiative_network_matches_independent_star_cascade_solution():
    result = network()
    solution = solve_population(result.system, PopulationConstraint(total_density_m3=1.0))
    down_s = 2 * exp(0.5) / 3
    down_p = 4 * exp(1.0) / 5
    rp = 4 / (down_p + 4)
    rs = (2 + 4 * rp) / down_s
    expected = np.array([1.0, rs, rp]) / (1 + rs + rp)
    assert np.allclose(solution.population_m3, expected, rtol=1e-12)
    assert solution.relative_residual < 1e-12


def test_reverse_switch_disables_only_inferred_processes():
    result = network(include_deexcitation=False)
    assert len(result.active_processes) == 3
    assert len(result.disabled_processes) == 2
    assert all(p.process_type == "Maxwellian_detailed_balance" for p in result.disabled_processes)
    assert result.system.matrix_s[0, 1] == 0
    assert result.system.matrix_s[0, 2] == 0


def test_atomic_gap_is_used_and_nominal_threshold_offset_is_explicit():
    cls = module().GroundExcitationCoefficient
    values = (cls("source-4s", "4s", 1.002, 2e-16), coefficients()[1])
    result = module().assemble_maxwellian_network(
        _atomic_snapshot(),
        values,
        electron_temperature_eV=2.0,
        electron_density_m3=1e16,
        ground_state_id="ground",
        ground_degeneracy=1,
        distribution_model="Maxwellian",
        include_deexcitation=True,
        include_radiation=False,
    )
    pair = result.collision_pairs[0]
    assert pair.atomic_gap_eV == 1.0
    assert pair.nominal_threshold_eV == 1.002
    assert pair.threshold_minus_atomic_gap_eV == pytest.approx(0.002)
    assert pair.deexcitation_rate_m3_s == pytest.approx(2e-16 * exp(0.5) / 3)


@pytest.mark.parametrize(
    "change",
    [
        {"electron_temperature_eV": 0.0},
        {"electron_density_m3": float("inf")},
        {"ground_state_id": "4s"},
        {"ground_degeneracy": 0},
        {"distribution_model": "BOLSIG_E_over_N"},
        {"mapping_tolerance_eV": float("nan")},
    ],
)
def test_invalid_or_wrong_distribution_condition_is_rejected(change):
    with pytest.raises(ValueError):
        network(**change)


@pytest.mark.parametrize("kind", ["missing", "duplicate", "bad_threshold", "nonfinite_rate"])
def test_bad_coefficient_coverage_does_not_make_a_partial_network(kind):
    values = coefficients()
    if kind == "missing":
        values = values[:1]
    elif kind == "duplicate":
        values = (values[0], values[0])
    elif kind == "bad_threshold":
        values = (replace(values[0], nominal_threshold_eV=1.1), values[1])
    else:
        values = (replace(values[0], rate_coefficient_m3_s=float("nan")), values[1])
    with pytest.raises(ValueError):
        module().assemble_maxwellian_network(
            _atomic_snapshot(),
            values,
            electron_temperature_eV=2.0,
            electron_density_m3=1e16,
            ground_state_id="ground",
            ground_degeneracy=1,
            distribution_model="Maxwellian",
            include_deexcitation=True,
            include_radiation=True,
        )
