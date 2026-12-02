import math

import pytest

from arspectwin.kinetics.bohm_reference import ELEMENTARY_CHARGE_J_PER_EV, cold_ion_bohm_speed
from arspectwin.kinetics.wall_edge_flux import EdgeFluxInput


def test_analytic_speed_and_edge_flux():
    mass = 39.948 * 1.66053906660e-27
    speed = cold_ion_bohm_speed(2.5, mass)
    assert speed == pytest.approx(math.sqrt(ELEMENTARY_CHARGE_J_PER_EV * 2.5 / mass))
    ratio = 200 / speed
    edge = EdgeFluxInput("wall", 0.3, 1e16, ratio, speed, 1, (("g", 1),), "synthetic")
    assert edge.to_wall_patch().outward_ion_flux_m2_s == pytest.approx(2e18)


@pytest.mark.parametrize(
    "temperature,mass",
    [(0, 1), (-1, 1), (1, 0), (1, -1), (True, 1), (1, float("nan")), (float("inf"), 1)],
)
def test_invalid_inputs(temperature, mass):
    with pytest.raises(ValueError):
        cold_ion_bohm_speed(temperature, mass)
