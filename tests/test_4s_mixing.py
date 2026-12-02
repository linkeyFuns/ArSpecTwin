"""State-resolved4s mixing; synthetic coefficients are software fixtures only."""

import importlib.util
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.atomic.lxcat import parse_lxcat_cross_sections
from arspectwin.kinetics.maxwellian_network import MaxwellianReferenceNetwork
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)

ROOT = Path(__file__).resolve().parents[1]
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
RAW = ROOT / "data/raw/lxcat_ngfsrdw_4s_mixing_1s3_20261022.txt"


pytestmark = [pytest.mark.local_raw_data, pytest.mark.local_reports]


def api():
    assert importlib.util.find_spec("arspectwin.kinetics.mixing_4s") is not None, (
        "4s mixing reader, mapper and paired assembly are not implemented"
    )
    from arspectwin.kinetics import mixing_4s

    return mixing_4s


def test_conflicting_duplicate_is_rejected_by_default_and_explicit_choices_are_audited():
    a = api()
    text = RAW.read_text()
    with pytest.raises(ValueError, match="duplicate"):
        a.read_mixing_export(text)
    first = a.read_mixing_export(text, duplicate_policy="keep_first")
    last = a.read_mixing_export(text, duplicate_policy="keep_last")
    assert len(first.conflicts) == 1
    assert first.conflicts[0]["energy_eV"] == 5.0
    assert first.conflicts[0]["first_sigma_m2"] == 6.34e-20
    assert first.conflicts[0]["last_sigma_m2"] == 6.34425e-20
    p = first.dataset.processes[0]
    q = last.dataset.processes[0]
    assert len(p.energy_eV) == 34
    j = p.energy_eV.index(5.0)
    assert p.cross_section_m2[j] == 6.34e-20
    assert q.cross_section_m2[j] == 6.34425e-20
    assert p.energy_eV == q.energy_eV and p.process_id == q.process_id
    with pytest.raises(ValueError):
        a.read_mixing_export(text, duplicate_policy="average")


def test_decreasing_axis_is_not_sorted_by_duplicate_policy():
    text = RAW.read_text().replace("1.000000e+1", "4.000000e+0", 1)
    with pytest.raises(ValueError):
        api().read_mixing_export(text, duplicate_policy="keep_first")


def test_all_six_state_pairs_map_with_nominal_and_atomic_gaps_kept_distinct():
    a = api()
    ps = tuple(
        p
        for f in sorted((ROOT / "data/raw").glob("lxcat_ngfsrdw_4s_mixing_*"))
        for p in a.read_mixing_export(
            f.read_text(), duplicate_policy="keep_first"
        ).dataset.processes
    )
    mapped = a.map_4s_mixing(ps, load_atomic_snapshot(ATOMIC).snapshot)
    assert len(mapped) == 6
    assert len({(m.lower_level_id, m.upper_level_id) for m in mapped}) == 6
    m = next(m for m in mapped if m.lower_paschen == "1s5" and m.upper_paschen == "1s4")
    assert m.atomic_gap_eV == pytest.approx(0.07523830, abs=1e-9)
    assert m.process.threshold_eV == 0.075


@pytest.mark.parametrize(
    "target",
    [
        "Ar(3p5 4s J = 1 1s4) -> Ar(3p5 4s J = 2 1s5)",
        "Ar(3p5 4s J = 0 1s5) -> Ar(3p5 4s J = 1 1s4)",
        "Ar(3p5 4s J = 2 1s5) -> Ar(3p5 4p J = 1 2p10)",
    ],
)
def test_mapping_rejects_reverse_wrong_J_and_wrong_shell(target):
    p = parse_lxcat_cross_sections(
        (ROOT / "data/raw/lxcat_ngfsrdw_4s_mixing_1s5_20261022.txt").read_text()
    ).processes[0]
    with pytest.raises(ValueError):
        api().map_4s_mixing((replace(p, target=target),), load_atomic_snapshot(ATOMIC).snapshot)


def base_and_record():
    a = api()
    atomic = load_atomic_snapshot(ATOMIC).snapshot
    states = ("ground", *(level.level_id for level in atomic.levels))
    base = MaxwellianReferenceNetwork(assemble_rate_matrix(states, ()), (), (), ())
    lower, upper = atomic.levels[:2]
    record = a.MixingCoefficient(
        "synthetic", lower.level_id, upper.level_id, upper.energy_eV - lower.energy_eV, 2e-14
    )
    return atomic, base, record


def attach(base, atomic, records, **kwargs):
    settings = dict(
        electron_temperature_eV=2.0,
        electron_density_m3=1e16,
        distribution_model="Maxwellian",
        coverage_mode="declared_subset",
        include_excitation=True,
        include_deexcitation=True,
    )
    settings.update(kwargs)
    return api().add_4s_mixing_pairs(base, atomic, records, **settings)


def test_weights_ne_once_conservation_and_switches():
    atomic, base, r = base_and_record()
    full = attach(base, atomic, (r,))
    up, down = full.network.active_processes
    assert up.rate_s == 200.0
    assert down.rate_s == pytest.approx(200 * 5 / 3 * math.exp(r.atomic_gap_eV / 2), rel=1e-12)
    assert np.allclose(full.network.system.matrix_s.sum(axis=0), 0, rtol=0, atol=1e-12)
    assert len(full.missing_pairs) == 5
    off = attach(base, atomic, (r,), include_excitation=False, include_deexcitation=False)
    assert np.array_equal(off.network.system.matrix_s, base.system.matrix_s)
    assert len(off.network.disabled_processes) == 2
    up_only = attach(base, atomic, (r,), include_deexcitation=False)
    assert len(up_only.network.active_processes) == len(up_only.network.disabled_processes) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"rate_coefficient_m3_s": 0.0},
        {"rate_coefficient_m3_s": float("nan")},
        {"atomic_gap_eV": 0.1},
        {"lower_level_id": "ground"},
    ],
)
def test_assembly_rejects_invalid_coefficients(change):
    atomic, base, r = base_and_record()
    with pytest.raises(ValueError):
        attach(base, atomic, (replace(r, **change),))


def test_duplicate_coverage_condition_and_matrix_contracts():
    atomic, base, r = base_and_record()
    full = attach(base, atomic, (r,))
    for records in [(), (r, r)]:
        with pytest.raises(ValueError):
            attach(base, atomic, records)
    with pytest.raises(ValueError):
        attach(base, atomic, (r,), coverage_mode="complete_4s_pairs")
    with pytest.raises(ValueError):
        attach(full.network, atomic, (replace(r, process_id="other"),))
    with pytest.raises(ValueError):
        attach(base, atomic, (r,), distribution_model="arbitrary_EEDF")
    bad = replace(
        base,
        active_processes=(RateProcess("extra", base.system.state_ids[0], r.lower_level_id, 1.0),),
    )
    with pytest.raises(ValueError):
        attach(bad, atomic, (r,))


def test_six_pair_collision_equilibrium_recovers_4s_boltzmann_ratios():
    a = api()
    atomic = load_atomic_snapshot(ATOMIC).snapshot
    # Only4s subsystem for this independent physical equilibrium check.
    atomic = atomic.model_copy(update={"levels": atomic.levels[:4], "transitions": ()})
    states = ("ground", *(level.level_id for level in atomic.levels))
    base = MaxwellianReferenceNetwork(assemble_rate_matrix(states, ()), (), (), ())
    records = tuple(
        a.MixingCoefficient(
            f"synthetic-{i}-{j}",
            lo.level_id,
            hi.level_id,
            hi.energy_eV - lo.energy_eV,
            2e-14 * (i + j + 1),
        )
        for i, lo in enumerate(atomic.levels)
        for j, hi in enumerate(atomic.levels)
        if j > i
    )
    full = attach(base, atomic, records, coverage_mode="complete_4s_pairs")
    subsystem = assemble_rate_matrix(states[1:], full.network.active_processes)
    pop = solve_population(subsystem, PopulationConstraint(1.0)).population_m3
    expected = np.array([5.0, 3.0, 1.0, 3.0]) * np.exp(
        -np.array([0.0, 0.07523830, 0.17480597, 0.27971674]) / 2.0
    )
    expected /= expected.sum()
    assert np.allclose(pop, expected, rtol=1e-12, atol=0.0)
