from dataclasses import replace
from math import exp, pi, sqrt

import pytest
from scipy.constants import elementary_charge, m_e

from arspectwin.atomic.lxcat import LXCatCollisionType, LXCatCrossSectionProcess
from arspectwin.kinetics.ionization_average import average_ionization_maxwellian


def sample():
    return LXCatCrossSectionProcess(
        "fixture",
        LXCatCollisionType.IONIZATION,
        "fixture",
        2.0,
        (1.0, 2.0, 4.0, 100.0),
        (3e-20,) * 4,
        {"COLUMNS": "Energy (eV) | Cross section (m2)"},
    )


def test_constant_cross_section_has_analytic_truncated_maxwellian_integral():
    t = 3.0
    result = average_ionization_maxwellian(sample(), t, onset_policy="clipped_table")
    expected = (
        3e-20
        * sqrt(8 * elementary_charge / (pi * m_e))
        * sqrt(t)
        * ((1 + 2 / t) * exp(-2 / t) - (1 + 100 / t) * exp(-100 / t))
    )
    assert result.rate_coefficient_m3_s == pytest.approx(expected, rel=1e-12)
    assert not result.tail_rate_error_bounded


def test_onset_choices_are_explicit_and_input_unchanged():
    p = sample()
    a = average_ionization_maxwellian(p, 3, onset_policy="zero_onset")
    b = average_ionization_maxwellian(p, 3, onset_policy="clipped_table")
    assert 0 < a.rate_coefficient_m3_s < b.rate_coefficient_m3_s
    assert p == sample()


@pytest.mark.parametrize(
    "change",
    [
        dict(collision_type=LXCatCollisionType.EXCITATION),
        dict(threshold_eV=0.5),
        dict(energy_eV=(1.0, 2.0, 2.0, 100.0)),
        dict(cross_section_m2=(float("nan"),) * 4),
        dict(metadata={}),
    ],
)
def test_invalid_processes_rejected(change):
    with pytest.raises(ValueError):
        average_ionization_maxwellian(replace(sample(), **change), 3, onset_policy="zero_onset")


@pytest.mark.parametrize("t", [True, 0, -1, float("nan"), float("inf"), 200])
def test_invalid_temperature_or_uncovered_tail_rejected(t):
    with pytest.raises(ValueError):
        average_ionization_maxwellian(sample(), t, onset_policy="zero_onset")
