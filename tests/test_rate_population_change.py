"""Symmetric exact accounting of two-factor changes, including cancellation."""

import pytest

from arspectwin.kinetics.rate_population_change import split_rate_population_change


def test_both_factors_change_without_order_dependence():
    result = split_rate_population_change(2.0, 3.0, 4.0, 5.0)
    assert result.before_flux == 6 and result.after_flux == 20
    assert result.population_component == 6 and result.rate_component == 8
    assert result.delta_flux == 14
    reverse = split_rate_population_change(4.0, 5.0, 2.0, 3.0)
    assert reverse.population_component == -6 and reverse.rate_component == -8


def test_opposing_components_at_zero_net_change():
    result = split_rate_population_change(2.0, 4.0, 4.0, 2.0)
    assert result.delta_flux == 0
    assert result.population_component == -6 and result.rate_component == 6


def test_zero_factors_need_no_log_or_fraction():
    result = split_rate_population_change(0.0, 4.0, 2.0, 0.0)
    assert result.before_flux == result.after_flux == result.delta_flux == 0
    assert result.population_component == -4 and result.rate_component == 4


@pytest.mark.parametrize(
    "values",
    [
        (-1, 1, 1, 1),
        (1, -1, 1, 1),
        (1, 1, -1, 1),
        (1, 1, 1, -1),
        (float("nan"), 1, 1, 1),
        (1, float("inf"), 1, 1),
        (True, 1, 1, 1),
        (1e308, 1e308, 1, 1),
    ],
)
def test_invalid_or_overflowing_products_rejected(values):
    with pytest.raises(ValueError):
        split_rate_population_change(*values)
