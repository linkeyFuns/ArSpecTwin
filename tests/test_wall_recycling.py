from dataclasses import replace
from math import pi

import numpy as np
import pytest

from arspectwin.kinetics.neutral_ion import IonizationChannel, assemble_neutral_ion_network
from arspectwin.kinetics.particle_balance import particle_balance
from arspectwin.kinetics.system import assemble_rate_matrix, solve_population
from arspectwin.kinetics.wall_recycling import (
    WallPatchFlux,
    frozen_wall_processes,
    wall_flux_budget,
)


def patch(**kwargs):
    p = WallPatchFlux("wall", 2.0, 3.0, 0.75, (("g", 0.8), ("e", 0.2)), "synthetic fixture")
    return replace(p, **kwargs)


def test_cylinder_geometry_and_partial_recycling_match_absolute_boundary_accounts():
    r, length, flux = 0.1, 0.2, 2e18
    volume = pi * r * r * length
    p = patch(area_m2=2 * pi * r * r + 2 * pi * r * length, outward_ion_flux_m2_s=flux)
    b = wall_flux_budget(volume, (p,))
    assert b.ion_loss_m3_s == pytest.approx(30 * flux)
    assert b.nuclei_derivative_m3_s == pytest.approx(-0.25 * 30 * flux)
    rates = frozen_wall_processes(
        ("g", "e", "ion"),
        ion_state_id="ion",
        reference_ion_density_m3=1e16,
        volume_m3=volume,
        patches=(p,),
    )
    assert sum(x.rate_s for x in rates) == pytest.approx(6000)
    ledger = particle_balance(("g", "e", "ion"), [0, 0, 1e16], rates)
    np.testing.assert_allclose(
        [s.derivative_m3_s for s in ledger.states], [3.6e19, 9e18, -6e19], rtol=1e-14
    )
    assert ledger.total_derivative_m3_s == pytest.approx(b.nuclei_derivative_m3_s)


@pytest.mark.parametrize("recycling", [0.0, 1.0])
def test_no_recycling_and_full_recycling_endpoints(recycling):
    p = patch(recycling_fraction=recycling)
    b = wall_flux_budget(3.0, (p,))
    assert b.returned_neutrals_s == 6 * recycling
    assert b.nuclei_derivative_m3_s == -2 * (1 - recycling)


def test_multiple_patches_add_without_counting_full_loss_twice():
    ps = (patch(), patch(patch_id="second", recycling_fraction=0.5))
    b = wall_flux_budget(3, ps)
    assert b.incident_ions_s == 12 and b.returned_neutrals_s == 7.5
    assert b.nonreturned_nuclei_s == 4.5
    rates = frozen_wall_processes(
        ("g", "e", "ion"), ion_state_id="ion", reference_ion_density_m3=2, volume_m3=3, patches=ps
    )
    assert sum(p.rate_s for p in rates) == pytest.approx(2)


@pytest.mark.parametrize(
    "bad",
    [
        dict(area_m2=0),
        dict(outward_ion_flux_m2_s=-1),
        dict(recycling_fraction=1.1),
        dict(recycling_fraction=True),
        dict(neutral_branches=()),
        dict(neutral_branches=(("g", 0.2),)),
        dict(neutral_branches=(("g", 0.5), ("g", 0.5))),
        dict(source_reference=" "),
    ],
)
def test_invalid_patch_rejected(bad):
    with pytest.raises(ValueError):
        patch(**bad)


def test_missing_reference_density_and_unknown_targets_rejected():
    for density, ps in ((0, (patch(),)), (1, (patch(neutral_branches=(("unknown", 1.0),)),))):
        with pytest.raises(ValueError):
            frozen_wall_processes(
                ("g", "e", "ion"),
                ion_state_id="ion",
                reference_ion_density_m3=density,
                volume_m3=1,
                patches=ps,
            )


def test_duplicate_patches_and_overflow_rejected():
    for ps in ((patch(), patch()), (patch(area_m2=1e308, outward_ion_flux_m2_s=1e308),)):
        with pytest.raises(ValueError):
            wall_flux_budget(1, ps)


def test_open_ionization_wall_network_matches_analytic_steady_state():
    # Synthetic units only: ionization frequency 2/s, frozen wall frequency 4/s.
    network = assemble_neutral_ion_network(
        ("g",),
        (),
        ion_state_id="ion",
        electron_density_m3=2,
        ionization_channels=(IonizationChannel("ionize", "g", 1, "synthetic fixture"),),
    )
    wall = frozen_wall_processes(
        network.system.state_ids,
        ion_state_id="ion",
        reference_ion_density_m3=1,
        volume_m3=1,
        patches=(
            patch(
                area_m2=1,
                outward_ion_flux_m2_s=4,
                recycling_fraction=0.5,
                neutral_branches=(("g", 1.0),),
            ),
        ),
    )
    processes = network.processes + wall
    source = [6.0, 0.0]
    system = assemble_rate_matrix(network.system.state_ids, processes, source)
    np.testing.assert_allclose(system.matrix_s, [[-2, 2], [2, -4]], rtol=0, atol=0)
    solution = solve_population(system)
    np.testing.assert_allclose(solution.population_m3, [6, 3], rtol=1e-14)
    ledger = particle_balance(network.system.state_ids, solution.population_m3, processes, source)
    assert ledger.total_source_m3_s == pytest.approx(6)
    assert ledger.total_loss_m3_s == pytest.approx(6)
    assert ledger.total_derivative_m3_s == pytest.approx(0, abs=1e-14)
