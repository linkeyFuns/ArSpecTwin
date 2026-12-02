"""Separate modeled flux from missing data and use explicit share denominators."""

import numpy as np
import pytest

from arspectwin.kinetics.system import RateProcess


def api():
    from workflows import build_m2_751_donor_budget

    return build_m2_751_donor_budget


def fixture():
    states = ("g", "s5", "s4", "s3", "s2", "u")
    pop = np.array([0.5, 0.1, 0.1, 0.1, 0.1, 0.1])
    ps = (
        RateProcess("ground", "g", "u", 2, "electron_ground_to_4p"),
        RateProcess("s5", "s5", "u", 4, "electron_stepwise_4s_to_4p"),
        RateProcess("s3", "s3", "u", 2, "electron_stepwise_4s_to_4p"),
        RateProcess("s2", "s2", "u", 1, "electron_stepwise_4s_to_4p"),
    )
    kwargs = dict(
        upper_state="u",
        donors={"1s5": "s5", "1s4": "s4", "1s3": "s3", "1s2": "s2"},
        missing_donors=("s4",),
        electron_density_m3=10,
    )
    return states, pop, ps, kwargs


def test_products_denominators_and_missing_values():
    states, pop, ps, kwargs = fixture()
    records, summary = api().donor_accounts(states, pop, ps, **kwargs)
    by_label = {r["donor_paschen"]: r for r in records}
    s5, missing = by_label["1s5"], by_label["1s4"]
    assert s5["modeled_flux_s"] == pytest.approx(0.4)
    assert s5["included_stepwise_share"] == pytest.approx(4 / 7)
    assert s5["all_modeled_incoming_share"] == pytest.approx(0.4 / 1.7)
    assert s5["rate_coefficient_m3_s"] == pytest.approx(0.4)
    assert not missing["included_in_model"] and missing["modeled_flux_s"] == 0
    for key in (
        "rate_s",
        "rate_coefficient_m3_s",
        "physical_flux_s",
        "included_stepwise_share",
        "all_modeled_incoming_share",
    ):
        assert missing[key] is None
    assert summary["modeled_stepwise_incoming_s"] == pytest.approx(0.7)
    assert summary["modeled_ground_incoming_s"] == pytest.approx(1)
    assert summary["k_equal_modeled_stepwise_m3_s"] == pytest.approx(0.7)
    assert summary["k_equal_all_modeled_incoming_m3_s"] == pytest.approx(1.7)


def test_zero_missing_donor_population_leaves_comparators_unknown():
    states, pop, ps, kwargs = fixture()
    pop[0], pop[2] = 0.6, 0
    _, summary = api().donor_accounts(states, pop, ps, **kwargs)
    assert summary["k_equal_modeled_stepwise_m3_s"] is None
    assert summary["k_equal_all_modeled_incoming_m3_s"] is None


@pytest.mark.parametrize("density", [0, -1, float("inf"), float("nan")])
def test_invalid_density_rejected(density):
    states, pop, ps, kwargs = fixture()
    kwargs["electron_density_m3"] = density
    with pytest.raises(ValueError, match="density"):
        api().donor_accounts(states, pop, ps, **kwargs)


def test_undeclared_absence_and_duplicate_link_rejected():
    states, pop, ps, kwargs = fixture()
    with pytest.raises(ValueError, match="coverage"):
        api().donor_accounts(states, pop, ps[:-1], **kwargs)
    duplicate = RateProcess("extra", "s5", "u", 1, "electron_stepwise_4s_to_4p")
    with pytest.raises(ValueError, match="coverage"):
        api().donor_accounts(states, pop, (*ps, duplicate), **kwargs)
    supplied = RateProcess("s4", "s4", "u", 1, "electron_stepwise_4s_to_4p")
    with pytest.raises(ValueError, match="coverage"):
        api().donor_accounts(states, pop, (*ps, supplied), **kwargs)
