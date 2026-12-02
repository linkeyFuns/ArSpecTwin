import pytest

from arspectwin.kinetics.maxwell_interval_bound import maxwell_interval_rate_upper_bound
from arspectwin.kinetics.maxwell_sampled_interval import sampled_interval_rate


def test_constant_table_matches_constant_cap_integral():
    cap = 1e-19
    result = sampled_interval_rate([1.1, 2.0, 10.0], [cap, cap, cap], temperature_eV=2.5)
    expected = maxwell_interval_rate_upper_bound(
        lower_eV=1.1, upper_eV=10, electron_temperature_eV=2.5, sigma_upper_m2=cap
    )
    assert result == pytest.approx(expected, rel=1e-11)


@pytest.mark.parametrize(
    "energy,sigma,temp",
    [
        ([1, 1], [1, 1], 2),
        ([1, 2], [1], 2),
        ([1, 2], [1, -1], 2),
        ([1, 2], [1, 1], 0),
        ([1, float("nan")], [1, 1], 2),
    ],
)
def test_invalid_input_rejected(energy, sigma, temp):
    with pytest.raises(ValueError):
        sampled_interval_rate(energy, sigma, temperature_eV=temp)
