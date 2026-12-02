from dataclasses import replace

import pytest

from arspectwin.kinetics.wall_edge_flux import EdgeFluxInput
from arspectwin.kinetics.wall_recycling import frozen_wall_processes, wall_flux_budget


def example():
    return EdgeFluxInput("wall", 0.3, 1e16, 0.4, 500, 0.75, (("g", 1.0),), "example only")


def test_edge_flux_and_existing_boundary_process_consistent():
    patch = example().to_wall_patch()
    assert patch.outward_ion_flux_m2_s == pytest.approx(2e18)
    budget = wall_flux_budget(0.01, (patch,))
    assert budget.ion_loss_m3_s == pytest.approx(6e19)
    processes = frozen_wall_processes(
        ("g", "ion"),
        ion_state_id="ion",
        reference_ion_density_m3=1e16,
        volume_m3=0.01,
        patches=(patch,),
    )
    assert sum(p.rate_s for p in processes) == pytest.approx(6000)


def test_zero_and_density_ratio_above_one_are_explicit():
    assert replace(example(), outward_edge_speed_m_s=0).to_wall_patch().outward_ion_flux_m2_s == 0
    assert replace(example(), edge_to_volume_ratio=2).to_wall_patch().outward_ion_flux_m2_s == 1e19


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf"), True])
@pytest.mark.parametrize(
    "field", ["volume_mean_ion_density_m3", "edge_to_volume_ratio", "outward_edge_speed_m_s"]
)
def test_invalid_physical_inputs_rejected(field, value):
    with pytest.raises(ValueError):
        replace(example(), **{field: value}).to_wall_patch()


def test_overflow_rejected():
    with pytest.raises(ValueError, match="finite edge flux"):
        replace(
            example(), volume_mean_ion_density_m3=1e308, outward_edge_speed_m_s=1e308
        ).to_wall_patch()
