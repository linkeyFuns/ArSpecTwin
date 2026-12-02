import math

import pytest
from scipy.constants import electron_mass, elementary_charge
from scipy.integrate import quad

from arspectwin.kinetics.maxwell_interval_bound import maxwell_interval_rate_upper_bound


def test_constant_cross_section_matches_independent_velocity_integral():
    cap, temp, lo, hi = 6e-19, 2.5, 1.079, 1.1

    def integrand(energy):
        density = 2 / math.sqrt(math.pi) * math.sqrt(energy) / temp**1.5 * math.exp(-energy / temp)
        speed = math.sqrt(2 * elementary_charge * energy / electron_mass)
        return density * speed

    weighted_speed, _ = quad(integrand, lo, hi)
    actual = maxwell_interval_rate_upper_bound(
        lower_eV=lo, upper_eV=hi, electron_temperature_eV=temp, sigma_upper_m2=cap
    )
    assert actual == pytest.approx(cap * weighted_speed, rel=1e-12)


@pytest.mark.parametrize(
    "lo,hi,temp,cap",
    [(-1, 1, 2, 1), (1, 0, 2, 1), (0, 1, 0, 1), (0, 1, 2, -1), (0, 1, 2, float("nan"))],
)
def test_rejects_invalid_values(lo, hi, temp, cap):
    with pytest.raises(ValueError):
        maxwell_interval_rate_upper_bound(
            lower_eV=lo, upper_eV=hi, electron_temperature_eV=temp, sigma_upper_m2=cap
        )


def test_zero_cap_or_empty_interval():
    assert (
        maxwell_interval_rate_upper_bound(
            lower_eV=1, upper_eV=1, electron_temperature_eV=2, sigma_upper_m2=1
        )
        == 0
    )
    assert (
        maxwell_interval_rate_upper_bound(
            lower_eV=1, upper_eV=2, electron_temperature_eV=2, sigma_upper_m2=0
        )
        == 0
    )
