from dataclasses import replace

import pytest

from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.kinetics.wall_edge_flux import EdgeFluxInput
from arspectwin.kinetics.wall_edge_processes import edge_wall_processes
from arspectwin.kinetics.wall_recycling import frozen_wall_processes


def example():
    return EdgeFluxInput("wall", 0.3, 1e16, 0.4, 500, 0.75, (("g", 1.0),), "synthetic")


def test_adapter_matches_explicit_old_path():
    edge = example()
    actual = edge_wall_processes(("g", "ion"), ion_state_id="ion", volume_m3=0.01, edge=edge)
    expected = frozen_wall_processes(
        ("g", "ion"),
        ion_state_id="ion",
        volume_m3=0.01,
        reference_ion_density_m3=edge.volume_mean_ion_density_m3,
        patches=(edge.to_wall_patch(),),
    )
    assert actual == expected
    assert sum(p.rate_s for p in actual) == pytest.approx(6000)


def test_fixed_ratio_and_speed_frequency_is_independent_of_reference_density():
    edge = example()

    def rates(value):
        return edge_wall_processes(("g", "ion"), ion_state_id="ion", volume_m3=0.01, edge=value)

    assert [p.rate_s for p in rates(edge)] == pytest.approx(
        [p.rate_s for p in rates(replace(edge, volume_mean_ion_density_m3=2e16))]
    )


def test_zero_density_rejected_but_zero_speed_allowed():
    edge = example()
    with pytest.raises(ValueError):
        edge_wall_processes(
            ("g", "ion"),
            ion_state_id="ion",
            volume_m3=0.01,
            edge=replace(edge, volume_mean_ion_density_m3=0),
        )
    result = edge_wall_processes(
        ("g", "ion"),
        ion_state_id="ion",
        volume_m3=0.01,
        edge=replace(edge, outward_edge_speed_m_s=0),
    )
    assert all(p.rate_s == 0 for p in result)


def test_wrong_neutral_target_is_rejected():
    with pytest.raises(ValueError):
        edge_wall_processes(
            ("g", "ion"),
            ion_state_id="ion",
            volume_m3=0.01,
            edge=replace(example(), neutral_branches=(("ion", 1.0),)),
        )


def test_closed_two_state_population_against_analytic_solution():
    edge = replace(example(), recycling_fraction=1.0)
    wall = edge_wall_processes(("g", "ion"), ion_state_id="ion", volume_m3=0.01, edge=edge)
    process = (RateProcess("ionization", "g", "ion", 2.0), *wall)
    system = assemble_rate_matrix(("g", "ion"), process)
    result = solve_population(system, PopulationConstraint(6002.0))
    assert result.population_m3 == pytest.approx([6000.0, 2.0])
