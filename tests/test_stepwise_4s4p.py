"""Paired stepwise rates must use the excited lower weight and alter feed ratios."""

from importlib import import_module
from math import exp

import numpy as np
import pytest
from test_reduced_cr import _atomic_snapshot

from arspectwin.kinetics.maxwellian_network import (
    GroundExcitationCoefficient,
    assemble_maxwellian_network,
)
from arspectwin.kinetics.system import PopulationConstraint, solve_population


def module():
    return import_module("arspectwin.kinetics.stepwise_4s4p")


def inputs(radiation=True):
    atomic = _atomic_snapshot()
    extra = atomic.levels[1].model_copy(
        update={"level_id": "4p2", "energy_eV": 3.0, "degeneracy": 3}
    )
    branch = atomic.transitions[0].model_copy(
        update={
            "transition_id": "p2-s",
            "upper_level_id": "4p2",
            "einstein_a_s": 6.0,
            "wavelength_nm": 700.0,
        }
    )
    atomic = atomic.model_copy(
        update={"levels": (*atomic.levels, extra), "transitions": (*atomic.transitions, branch)}
    )
    base = assemble_maxwellian_network(
        atomic,
        (
            GroundExcitationCoefficient("g-s", "4s", 1.0, 2e-16),
            GroundExcitationCoefficient("g-p", "4p", 2.0, 4e-16),
            GroundExcitationCoefficient("g-p2", "4p2", 3.0, 1e-16),
        ),
        electron_temperature_eV=2.0,
        electron_density_m3=1e16,
        ground_state_id="ground",
        ground_degeneracy=1,
        distribution_model="Maxwellian",
        include_deexcitation=True,
        include_radiation=radiation,
    )
    return atomic, base


def record(**updates):
    data = dict(
        process_id="s-p",
        lower_level_id="4s",
        upper_level_id="4p",
        atomic_gap_eV=1.0,
        rate_coefficient_m3_s=1e-14,
    )
    data.update(updates)
    return module().StepwiseExcitationCoefficient(**data)


def add(atomic, base, records=None, **updates):
    args = dict(
        electron_temperature_eV=2.0,
        electron_density_m3=1e16,
        distribution_model="Maxwellian",
        coverage_mode="declared_subset",
        include_excitation=True,
        include_deexcitation=True,
    )
    args.update(updates)
    return module().add_stepwise_pairs(base, atomic, records or (record(),), **args)


def test_lower_excited_weight_and_gap_control_inverse_not_ground_weight():
    atomic, base = inputs()
    original = base.system.matrix_s.copy()
    result = add(atomic, base)
    up, down = result.network.active_processes[-2:]
    assert up.rate_s == 100.0
    assert down.rate_s == pytest.approx(100 * 3 / 5 * exp(0.5), rel=1e-14)
    expected = original.copy()
    expected[1, 1] -= 100
    expected[2, 1] += 100
    expected[2, 2] -= 100 * 3 / 5 * exp(0.5)
    expected[1, 2] += 100 * 3 / 5 * exp(0.5)
    assert np.allclose(result.network.system.matrix_s, expected, rtol=1e-14, atol=1e-14)
    assert np.array_equal(base.system.matrix_s, original)
    assert result.missing_pairs == (("4s", "4p2"),)


def test_both_switches_off_exactly_preserve_base():
    atomic, base = inputs()
    result = add(atomic, base, include_excitation=False, include_deexcitation=False)
    assert np.array_equal(result.network.system.matrix_s, base.system.matrix_s)
    assert len(result.network.disabled_processes) == 2


def test_collision_only_pairs_keep_boltzmann_equilibrium_and_atom_conservation():
    atomic, base = inputs(False)
    result = add(atomic, base)
    pop = solve_population(result.network.system, PopulationConstraint(1.0)).population_m3
    expected = np.array([1, 3 * exp(-0.5), 5 * exp(-1), 3 * exp(-1.5)])
    expected /= expected.sum()
    assert np.allclose(pop, expected, rtol=1e-11)
    assert np.max(abs(result.network.system.matrix_s.sum(axis=0))) < 1e-12


def test_stepwise_feed_breaks_uniform_4p_scaling_in_radiative_network():
    atomic, base = inputs()
    old = solve_population(base.system, PopulationConstraint(1.0)).population_m3
    new = solve_population(
        add(atomic, base).network.system, PopulationConstraint(1.0)
    ).population_m3
    assert not np.isclose(new[2] / new[3], old[2] / old[3], rtol=1e-3)
    assert new[2] / new[3] > old[2] / old[3]


@pytest.mark.parametrize(
    "change",
    [
        {"lower_level_id": "ground"},
        {"lower_level_id": "4p2"},
        {"upper_level_id": "4s"},
        {"upper_level_id": "unknown"},
        {"atomic_gap_eV": 2.0},
        {"rate_coefficient_m3_s": 0.0},
        {"rate_coefficient_m3_s": float("nan")},
        {"process_id": ""},
    ],
)
def test_invalid_direction_mapping_gap_and_rate_rejected(change):
    atomic, base = inputs()
    with pytest.raises(ValueError):
        add(atomic, base, (record(**change),))


@pytest.mark.parametrize(
    "change",
    [
        {"electron_temperature_eV": 0.0},
        {"electron_density_m3": float("inf")},
        {"distribution_model": "BOLSIG"},
        {"coverage_mode": "complete_4s4p"},
        {"coverage_mode": "auto_fill"},
        {"include_deexcitation": 1},
    ],
)
def test_invalid_assumptions_and_false_complete_coverage_rejected(change):
    atomic, base = inputs()
    with pytest.raises(ValueError):
        add(atomic, base, **change)


def test_duplicate_pair_even_with_different_identifier_rejected():
    atomic, base = inputs()
    with pytest.raises(ValueError):
        add(atomic, base, (record(), record(process_id="different")))


def test_repeated_attachment_rejected_by_state_pair_not_just_identifier():
    atomic, base = inputs()
    first = add(atomic, base).network
    with pytest.raises(ValueError):
        add(atomic, first, (record(process_id="different"),))


def test_complete_coverage_accepts_only_all_declared_4s4p_pairs():
    atomic, base = inputs()
    records = (record(), record(process_id="s-p2", upper_level_id="4p2", atomic_gap_eV=2.0))
    result = add(atomic, base, records, coverage_mode="complete_4s4p")
    assert result.missing_pairs == ()


@pytest.mark.parametrize(
    "change", [{"electron_temperature_eV": 3.0}, {"electron_density_m3": 2e16}]
)
def test_existing_ground_pair_metadata_prevents_mixed_temperature_or_density(change):
    atomic, base = inputs()
    with pytest.raises(ValueError, match="base.*condition"):
        add(atomic, base, **change)


@pytest.mark.parametrize("change", [{"energy_eV": 1.25}, {"degeneracy": 9}])
def test_same_level_ids_cannot_mix_changed_atomic_energy_or_weight(change):
    atomic, base = inputs()
    lower = atomic.levels[0].model_copy(update=change)
    atomic = atomic.model_copy(update={"levels": (lower, *atomic.levels[1:])})
    with pytest.raises(ValueError, match="base.*atomic"):
        add(atomic, base, (record(atomic_gap_eV=2.0 - lower.energy_eV),))


def test_same_transition_id_cannot_mix_changed_radiative_A():
    atomic, base = inputs()
    first = atomic.transitions[0].model_copy(update={"einstein_a_s": 40.0})
    atomic = atomic.model_copy(update={"transitions": (first, *atomic.transitions[1:])})
    with pytest.raises(ValueError, match="base.*atomic"):
        add(atomic, base)
