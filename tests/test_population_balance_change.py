import numpy as np
import pytest

from arspectwin.kinetics.population_balance_change import compare_population_balances
from arspectwin.kinetics.system import RateProcess


def test_two_state_stationary_endpoints_show_compensating_components():
    p = (RateProcess("up", "a", "b", 1), RateProcess("down", "b", "a", 3))
    q = (RateProcess("down", "b", "a", 3), RateProcess("up", "a", "b", 3))
    result = compare_population_balances(("a", "b"), [0.75, 0.25], p, [0.5, 0.5], q)
    # Upward flux: .75 -> 1.5; rate part = .625*2, population part = 2*(-.25).
    up = next(r.change for r in result.processes if r.process_id == "up")
    assert (up.delta_flux, up.rate_component, up.population_component) == (0.75, 1.25, -0.5)
    for state in result.states:
        assert state.net_before_s == state.net_after_s == 0
        assert state.rate_component_s == -state.population_component_s
        assert state.decomposition_error_s == 0


def test_external_loss_and_nonstationary_endpoints_are_retained():
    p = (RateProcess("loss", "a", None, 2),)
    q = (RateProcess("loss", "a", None, 4),)
    state = compare_population_balances(("a",), [1], p, [1], q).states[0]
    assert (state.net_before_s, state.net_after_s, state.rate_component_s) == (-2, -4, -2)
    assert state.population_component_s == state.decomposition_error_s == 0


@pytest.mark.parametrize("after", [(), (RateProcess("p", "b", "a", 2),)])
def test_missing_or_changed_topology_rejected(after):
    with pytest.raises(ValueError, match="matching process"):
        compare_population_balances(
            ("a", "b"), [1, 0], (RateProcess("p", "a", "b", 1),), [1, 0], after
        )


@pytest.mark.parametrize("pop", [[-1, 2], [np.nan, 0], [1], [np.inf, 0]])
def test_invalid_populations_rejected(pop):
    with pytest.raises(ValueError):
        compare_population_balances(("a", "b"), pop, (), [1, 0], ())


def test_flux_overflow_on_process_disconnected_from_first_state_rejected():
    p = (RateProcess("p", "b", "c", 1e308),)
    with pytest.raises(ValueError, match="finite products"):
        compare_population_balances(("a", "b", "c"), [0, 2, 0], p, [0, 2, 0], p)
