from dataclasses import replace
from math import pi

import pytest

from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.kinetics.wall_edge_flux import EdgeFluxInput
from arspectwin.kinetics.wall_edge_patches import edge_patch_processes


def patches():
    r, length, density = 0.1, 0.2, 1e16
    radial = EdgeFluxInput(
        "radial", 2 * pi * r * length, density, 0.4, 500, 1, (("g", 1),), "synthetic radial"
    )
    axial = EdgeFluxInput(
        "axial", 2 * pi * r * r, density, 0.2, 250, 1, (("g", 1),), "synthetic axial"
    )
    return radial, axial


def test_area_weighted_frequency_and_closed_population():
    r, length = 0.1, 0.2
    volume = pi * r * r * length
    processes = edge_patch_processes(
        ("g", "ion"), ion_state_id="ion", volume_m3=volume, edges=patches()
    )
    expected = (2 * pi * r * length * 0.4 * 500 + 2 * pi * r * r * 0.2 * 250) / volume
    assert sum(p.rate_s for p in processes) == pytest.approx(expected)
    assert expected == pytest.approx(4500)
    matrix = assemble_rate_matrix(
        ("g", "ion"), (RateProcess("ionization", "g", "ion", 2), *processes)
    )
    result = solve_population(matrix, PopulationConstraint(4502))
    assert result.population_m3 == pytest.approx([4500, 2])


def test_rejects_inconsistent_density_duplicate_patch_and_empty():
    radial, axial = patches()
    for edges in ((), (radial, replace(axial, volume_mean_ion_density_m3=2e16)), (radial, radial)):
        with pytest.raises(ValueError):
            edge_patch_processes(("g", "ion"), ion_state_id="ion", volume_m3=1, edges=edges)


def test_zero_speed_one_patch_keeps_other_contribution():
    radial, axial = patches()
    processes = edge_patch_processes(
        ("g", "ion"),
        ion_state_id="ion",
        volume_m3=1,
        edges=(replace(radial, outward_edge_speed_m_s=0), axial),
    )
    assert sum(p.rate_s for p in processes) == pytest.approx(axial.area_m2 * 0.2 * 250)
