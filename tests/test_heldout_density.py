"""Fixed-temperature density scaling must preserve radiation and reject unknown physics."""

from dataclasses import replace

import numpy as np
import pytest

from arspectwin.kinetics.heldout_density import rescale_electron_density
from arspectwin.kinetics.maxwellian_network import MaxwellianReferenceNetwork
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)


def network():
    p = (
        RateProcess(
            "exc", "g", "e", 2.0, "electron_ground_to_4p", "Maxwellian_reference_excitation"
        ),
        RateProcess("rad", "e", "g", 4.0, "radiative_4p_to_4s", "spontaneous_emission"),
    )
    return MaxwellianReferenceNetwork(assemble_rate_matrix(("g", "e"), p), p, (), ())


def test_density_changes_electron_rates_not_radiation_and_resolves_population():
    base = network()
    changed = rescale_electron_density(base, 1e16, 3e16)
    assert [p.rate_s for p in changed.active_processes] == [6.0, 4.0]
    solved = solve_population(changed.system, PopulationConstraint(1.0))
    np.testing.assert_allclose(solved.population_m3, [0.4, 0.6], rtol=1e-12)
    np.testing.assert_array_equal(base.system.matrix_s, network().system.matrix_s)
    np.testing.assert_array_equal(
        rescale_electron_density(base, 1e16, 1e16).system.matrix_s, base.system.matrix_s
    )


def test_unknown_process_and_invalid_density_rejected():
    base = network()
    for density in (0.0, -1.0, np.nan, np.inf):
        with pytest.raises(ValueError):
            rescale_electron_density(base, 1e16, density)
    p = tuple(replace(r, process_type="unknown") for r in base.active_processes)
    unknown = replace(base, active_processes=p)
    with pytest.raises(ValueError, match="unknown density scaling"):
        rescale_electron_density(unknown, 1e16, 3e16)


def test_mismatched_matrix_rejected():
    base = network()
    broken = replace(base, system=replace(base.system, matrix_s=base.system.matrix_s * 2))
    with pytest.raises(ValueError, match="consistent closed"):
        rescale_electron_density(broken, 1e16, 3e16)


def test_twenty_query_conditions_are_off_density_and_beta_nodes():
    from arspectwin.kinetics.temperature_population_grid import BETA_AXIS, DENSITIES
    from workflows.build_m2_heldout_retrieval import query_conditions

    queries = query_conditions()
    assert len(queries) == len({q["query_id"] for q in queries}) == 20
    assert {q["temperature_eV"] for q in queries} == {1.0, 2.0, 3.0, 4.0, 5.0}
    for q in queries:
        assert q["density_m3"] not in DENSITIES
        assert all(0 < q[k] < 1 and q[k] not in BETA_AXIS for k in ("beta_1s4", "beta_1s2"))
