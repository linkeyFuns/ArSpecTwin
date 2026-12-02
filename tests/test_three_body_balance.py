import math

import pytest
from scipy.constants import elementary_charge, h, m_e

from arspectwin.kinetics.three_body_balance import three_body_from_ionization


def test_matches_independent_saha_density_ratio_and_event_balance():
    k, t, chi, gn, gi = 2e-15, 2.0, 3.0, 3, 4
    beta = three_body_from_ionization(
        k, t, ionization_energy_eV=chi, neutral_statistical_weight=gn, ion_statistical_weight=gi
    )
    saha_m3 = (
        2 * gi / gn * (2 * math.pi * m_e * elementary_charge * t / h**2) ** 1.5 * math.exp(-chi / t)
    )
    assert beta == pytest.approx(k / saha_m3, rel=1e-13)
    ne, neutral = 2e16, 1e12
    ion = saha_m3 * neutral / ne
    assert k * ne * neutral == pytest.approx(beta * ne**2 * ion, rel=1e-13)


def test_explicit_statistical_weights_change_coefficient_without_hidden_default():
    a = three_body_from_ionization(
        1e-15, 3, ionization_energy_eV=4, neutral_statistical_weight=1, ion_statistical_weight=2
    )
    b = three_body_from_ionization(
        1e-15, 3, ionization_energy_eV=4, neutral_statistical_weight=1, ion_statistical_weight=6
    )
    assert a == pytest.approx(3 * b, rel=1e-13)


def test_logarithmic_evaluation_avoids_intermediate_exponential_overflow():
    result = three_body_from_ionization(
        1e-300, 1, ionization_energy_eV=1000, neutral_statistical_weight=1, ion_statistical_weight=1
    )
    assert result > 0 and math.isfinite(result)


def test_exact_zero_rate_is_preserved():
    assert (
        three_body_from_ionization(
            0, 2, ionization_energy_eV=3, neutral_statistical_weight=1, ion_statistical_weight=4
        )
        == 0
    )


@pytest.mark.parametrize(
    "change",
    [
        dict(ionization_coefficient_m3_s=-1),
        dict(temperature_eV=0),
        dict(temperature_eV=True),
        dict(ionization_energy_eV=float("nan")),
        dict(neutral_statistical_weight=1.5),
        dict(ion_statistical_weight=True),
        dict(ion_statistical_weight=0),
        dict(ionization_energy_eV=1e308),
    ],
)
def test_invalid_input_or_overflow_rejected(change):
    inputs = dict(
        ionization_coefficient_m3_s=1e-15,
        temperature_eV=2,
        ionization_energy_eV=3,
        neutral_statistical_weight=1,
        ion_statistical_weight=4,
    )
    inputs.update(change)
    with pytest.raises(ValueError):
        three_body_from_ionization(**inputs)
