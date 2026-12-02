"""State-resolved resonance losses must conserve atoms and preserve metastables."""

from importlib import import_module
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.kinetics.maxwellian_network import (
    GroundExcitationCoefficient,
    assemble_maxwellian_network,
)
from arspectwin.kinetics.system import PopulationConstraint, solve_population

ROOT = Path(__file__).resolve().parents[1]
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
RAW = ROOT / "data/raw/nist_asd_ArI_nist_export_20260911.txt"


pytestmark = [pytest.mark.local_raw_data, pytest.mark.local_reports]


def module():
    return import_module("arspectwin.kinetics.resonance_4s")


def inputs():
    atomic = load_atomic_snapshot(ATOMIC).snapshot
    resonance = module().extract_resonance_snapshot(RAW, atomic)
    coefficients = tuple(
        GroundExcitationCoefficient(str(i), level.level_id, level.energy_eV, 1e-16)
        for i, level in enumerate(atomic.levels)
    )
    base = assemble_maxwellian_network(
        atomic,
        coefficients,
        electron_temperature_eV=3.0,
        electron_density_m3=1e16,
        ground_state_id="ar-i-ground",
        ground_degeneracy=1,
        distribution_model="Maxwellian",
        include_deexcitation=True,
        include_radiation=True,
    )
    beta = {t.upper_level_id: 1.0 for t in resonance.transitions}
    return atomic, resonance, base, beta


def attach(atomic, resonance, base, beta):
    return module().add_resonance_losses(
        base, atomic, resonance, ground_state_id="ar-i-ground", escape_factors=beta
    )


def test_extracts_two_ground_branches_with_nm_and_si_rate_units():
    atomic, resonance, _, _ = inputs()
    assert [t.wavelength_nm for t in resonance.transitions] == [104.822, 106.666]
    assert [t.einstein_a_s for t in resonance.transitions] == [5.32e8, 1.32e8]
    assert all(t.wavelength_medium.value == "vacuum" for t in resonance.transitions)
    assert all(t.transition_probability_reference == "T7574" for t in resonance.transitions)
    assert resonance.sources == atomic.sources


def test_classifies_exact_quartet_without_assigning_allowed_decay_to_metastables():
    atomic, resonance, _, _ = inputs()
    roles = module().classify_4s_levels(atomic)
    assert len(roles) == 4
    assert list(roles.values()).count("metastable") == 2
    assert {k for k, v in roles.items() if v == "resonance"} == {
        t.upper_level_id for t in resonance.transitions
    }


def test_adds_two_A_rates_to_ground_without_mutating_base_or_scaling_by_ne():
    atomic, resonance, base, beta = inputs()
    original = base.system.matrix_s.copy()
    result = attach(atomic, resonance, base, beta)
    assert len(result.active_processes) == 59
    assert np.array_equal(base.system.matrix_s, original)
    added = result.active_processes[-2:]
    assert [p.rate_s for p in added] == [5.32e8, 1.32e8]
    assert all(p.to_state == "ar-i-ground" for p in added)
    assert np.max(abs(result.system.matrix_s.sum(axis=0))) < 1e-6
    for t in resonance.transitions:
        j = result.system.state_ids.index(t.upper_level_id)
        assert result.system.matrix_s[0, j] - original[0, j] == pytest.approx(t.einstein_a_s)


def test_zero_escape_is_exact_baseline_and_half_escape_scales_only_new_processes():
    atomic, resonance, base, beta = inputs()
    zero = attach(atomic, resonance, base, dict.fromkeys(beta, 0.0))
    half = attach(atomic, resonance, base, dict.fromkeys(beta, 0.5))
    assert np.array_equal(zero.system.matrix_s, base.system.matrix_s)
    assert [p.rate_s for p in half.active_processes[-2:]] == [2.66e8, 6.6e7]


def test_resonance_loss_changes_population_but_not_4p_ratios_without_stepwise_feed():
    atomic, resonance, base, beta = inputs()
    old = solve_population(base.system, PopulationConstraint(1.0)).population_m3
    new = solve_population(
        attach(atomic, resonance, base, beta).system, PopulationConstraint(1.0)
    ).population_m3
    assert new[0] > old[0]
    for state in beta:
        i = base.system.state_ids.index(state)
        assert new[i] < old[i] * 1e-6
    indices = [i + 1 for i, level in enumerate(atomic.levels) if ".4p" in level.configuration]
    assert np.allclose(new[indices] / old[indices], new[0] / old[0], rtol=1e-10)


@pytest.mark.parametrize("value", [-0.01, 1.01, float("inf"), float("nan"), True])
def test_escape_factor_outside_explicit_probability_contract_rejected(value):
    atomic, resonance, base, beta = inputs()
    beta[next(iter(beta))] = value
    with pytest.raises(ValueError):
        attach(atomic, resonance, base, beta)


@pytest.mark.parametrize("change", ["missing", "extra", "repeat", "ground", "level", "source"])
def test_incomplete_or_mismatched_source_and_state_identity_rejected(change):
    atomic, resonance, base, beta = inputs()
    if change == "missing":
        beta.pop(next(iter(beta)))
    elif change == "extra":
        beta["other"] = 1.0
    elif change == "repeat":
        base = attach(atomic, resonance, base, beta)
    elif change == "ground":
        base = type(base)(
            type(base.system)(
                ("wrong-ground", *base.system.state_ids[1:]),
                base.system.matrix_s,
                base.system.source_m3_s,
            ),
            base.active_processes,
            base.disabled_processes,
            base.collision_pairs,
        )
    elif change == "level":
        levels = list(resonance.levels)
        levels[-1] = levels[-1].model_copy(update={"energy_eV": 12.0})
        resonance = resonance.model_copy(update={"levels": tuple(levels)})
    else:
        source = resonance.sources[0].model_copy(update={"source_hash": "sha256:" + "0" * 64})
        resonance = resonance.model_copy(update={"sources": (source,)})
    with pytest.raises(ValueError):
        attach(atomic, resonance, base, beta)


def test_raw_bytes_must_match_bound_atomic_source(tmp_path):
    atomic = load_atomic_snapshot(ATOMIC).snapshot
    raw = tmp_path / "changed.txt"
    raw.write_bytes(RAW.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="source"):
        module().extract_resonance_snapshot(raw, atomic)
