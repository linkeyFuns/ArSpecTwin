"""Analytic expectations catch missing velocity, units, thresholds and silent tails."""

from dataclasses import replace
from importlib import import_module
from math import exp, pi, sqrt

import pytest

from arspectwin.atomic.lxcat import MappedGroundExcitation


def module():
    return import_module("arspectwin.kinetics.electron_average")


def process(energy=(0.0, 4.0), sigma=(2e-20, 2e-20), threshold=0.0):
    return MappedGroundExcitation(
        "synthetic-process",
        "synthetic-level",
        "electron_ground_to_4p",
        threshold,
        energy,
        sigma,
        "synthetic-only",
    )


def uniform(end=4.0):
    return module().EnergyProbabilityDensity((0.0, end), (1 / end, 1 / end), 0.0, "uniform")


def test_uniform_constant_cross_section_has_analytic_mean_velocity():
    result = module().average_excitation_rate(process(), uniform())
    # E~Uniform(0,4): <sqrt(E)>=4/3. CODATA electron mass, SI elementary charge.
    expected = 2e-20 * sqrt(2 * 1.602176634e-19 / 9.1093837139e-31) * 4 / 3
    assert result.rate_coefficient_m3_s == pytest.approx(expected, rel=2e-12)
    assert result.uncovered_probability == 0
    assert result.tail_rate_error_bounded is False


def test_joined_grids_integrate_piecewise_linear_sigma_and_probability():
    # P=E/2 on[0,2], sigma=s*E below1, s above1. Two analytic power integrals.
    density = module().EnergyProbabilityDensity((0.0, 0.3, 2.0), (0.0, 0.15, 1.0), 0, "ramp")
    result = module().average_excitation_rate(
        process((0.0, 1.0, 2.0), (0.0, 1e-20, 1e-20)), density
    )
    integral = 0.5 * (2 / 7 + 2 / 5 * (2**2.5 - 1))
    assert result.rate_coefficient_m3_s == pytest.approx(
        sqrt(2 * 1.602176634e-19 / 9.1093837139e-31) * 1e-20 * integral, rel=2e-12
    )


def test_threshold_region_is_zero_not_endpoint_extrapolation():
    result = module().average_excitation_rate(process((2.0, 4.0), (0.0, 2e-20), 2.0), uniform())
    integral = 0.25 * (2 / 5 * (4**2.5 - 2**2.5) - 4 / 3 * (4**1.5 - 2**1.5))
    assert result.rate_coefficient_m3_s == pytest.approx(
        sqrt(2 * 1.602176634e-19 / 9.1093837139e-31) * 1e-20 * integral, rel=2e-12
    )


def test_distribution_below_threshold_gives_zero_without_sigma_extrapolation():
    result = module().average_excitation_rate(process((2.0, 4.0), (0.0, 2e-20), 2.0), uniform(1.0))
    assert result.rate_coefficient_m3_s == 0


def test_maxwellian_linear_threshold_cross_section_matches_analytic_integral():
    density = module().maxwellian_reference(2.0, max_energy_eV=80.0, points=4001)
    result = module().average_excitation_rate(process((2.0, 80.0), (0.0, 78e-20), 2.0), density)
    expected = sqrt(2 * 1.602176634e-19 / 9.1093837139e-31) * 2 / sqrt(pi)
    expected *= 1e-20 * sqrt(2.0) * (2.0 + 2 * 2.0) * exp(-1)
    assert result.rate_coefficient_m3_s == pytest.approx(expected, rel=2e-5)
    assert density.description == "Maxwellian reference; temperature_eV=2"
    assert density.omitted_probability < 1e-15


@pytest.mark.parametrize(
    "energy,density,omitted",
    [
        ((0.0, 1.0), (1.0, 2.0), 0.0),  # wrong normalization
        ((0.0, 1.0), (0.5, 0.5), 0.0),  # missing mass is not renormalized
        ((0.0, 1.0), (-1.0, 3.0), 0.0),
        ((0.0, 1.0), (float("nan"), 1.0), 0.0),
        ((0.0, 0.0), (1.0, 1.0), 0.0),
        ((1.0, 2.0), (1.0, 1.0), 0.0),  # missing low-energy domain
        ((0.0, 1.0), (1.0,), 0.0),
        ((0.0, float("inf")), (0.0, 0.0), 0.0),
        ((0.0, 1.0), (1.0, 1.0), -1.0),
    ],
)
def test_invalid_density_is_rejected_without_repair(energy, density, omitted):
    with pytest.raises(ValueError):
        module().EnergyProbabilityDensity(energy, density, omitted, "invalid")


def test_material_probability_above_cross_section_support_is_rejected():
    with pytest.raises(ValueError, match="uncovered"):
        module().average_excitation_rate(process(), uniform(5.0))


def test_declared_omitted_mass_is_not_erased_by_normalization():
    density = module().EnergyProbabilityDensity((0.0, 4.0), (0.249, 0.249), 0.004, "truncated")
    assert density.represented_probability == pytest.approx(0.996)
    with pytest.raises(ValueError, match="uncovered"):
        module().average_excitation_rate(process(), density)


def test_small_uncovered_tail_is_recorded_not_claimed_as_rate_error():
    density = module().maxwellian_reference(5.0, max_energy_eV=200.0, points=4001)
    result = module().average_excitation_rate(process((0.0, 100.0), (1e-20, 1e-20)), density)
    assert result.uncovered_probability == pytest.approx(1.065509e-8, rel=5e-4)
    assert result.integration_max_eV == 100
    assert result.tail_rate_error_bounded is False


def test_hot_maxwellian_rejected_when_100ev_cross_sections_are_inadequate():
    density = module().maxwellian_reference(10.0, max_energy_eV=400.0, points=4001)
    with pytest.raises(ValueError, match="uncovered"):
        module().average_excitation_rate(process((0.0, 100.0), (1e-20, 1e-20)), density)


@pytest.mark.parametrize(
    "change",
    [
        {"cross_section_m2": (1e-20,)},
        {"cross_section_m2": (-1e-20, 0.0)},
        {"cross_section_m2": (float("inf"), 0.0)},
        {"energy_eV": (1.0, 0.0)},
        {"energy_eV": (1.0, 4.0)},  # gap between threshold0 and first sample
        {"threshold_eV": float("nan")},
        {"threshold_eV": 1.0},  # nonzero subthreshold sigma
    ],
)
def test_invalid_cross_section_or_threshold_is_rejected(change):
    with pytest.raises(ValueError):
        module().average_excitation_rate(replace(process(), **change), uniform())


@pytest.mark.parametrize(
    "temperature,end,points",
    [(0.0, 80.0, 100), (2.0, -1.0, 100), (2.0, 80.0, 1), (float("nan"), 80.0, 100)],
)
def test_invalid_maxwellian_parameters_rejected(temperature, end, points):
    with pytest.raises(ValueError):
        module().maxwellian_reference(temperature, max_energy_eV=end, points=points)
