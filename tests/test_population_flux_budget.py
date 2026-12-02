"""Population-times-rate accounts without solving or inventing missing channels."""

import numpy as np
import pytest

from arspectwin.kinetics.population_flux_budget import population_flux_budget
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix


def processes():
    return (
        RateProcess("ground", "g", "u", 2, "ground"),
        RateProcess("step", "m", "u", 4, "stepwise"),
        RateProcess("radiation", "u", "m", 6, "radiative"),
        RateProcess("reverse", "u", "g", 2, "deexcitation"),
    )


def test_flux_uses_donor_population_and_separate_direction_shares():
    result = population_flux_budget(("g", "m", "u"), [0.5, 0.25, 0.25], processes(), "u")
    assert result.incoming_s == 2 and result.outgoing_s == 2
    assert result.net_s == 0 and result.relative_imbalance == 0
    assert result.outgoing_rate_sum_s == 8
    values = {r.process_id: (r.normalized_flux_s, r.direction_share) for r in result.contributions}
    assert values == {
        "ground": (1, 0.5),
        "step": (1, 0.5),
        "radiation": (1.5, 0.75),
        "reverse": (0.5, 0.25),
    }


def test_net_equals_saved_matrix_population_component():
    pop = np.array([0.4, 0.1, 0.5])
    network = assemble_rate_matrix(("g", "m", "u"), processes())
    result = population_flux_budget(network.state_ids, pop, processes(), "u")
    assert result.net_s == pytest.approx((network.matrix_s @ pop)[2])
    assert result.incoming_s == pytest.approx(1.2)
    assert result.outgoing_s == 4


def test_external_loss_and_unconnected_state_are_explicit():
    loss = (RateProcess("loss", "u", None, 2, "loss"),)
    result = population_flux_budget(("g", "u"), [0.75, 0.25], loss, "u")
    assert result.incoming_s == 0 and result.outgoing_s == 0.5
    assert result.relative_imbalance == -1
    empty = population_flux_budget(("g", "u"), [1, 0], loss, "g")
    assert empty.contributions == () and empty.relative_imbalance == 0


@pytest.mark.parametrize(
    "states,pop,ps,target",
    [
        (("g", "u"), [0.5], (), "u"),
        (("g", "g"), [0.5, 0.5], (), "g"),
        (("g",), [1], (), "u"),
        (("g",), [-1], (), "g"),
        (("g",), [np.nan], (), "g"),
        (("g",), [[1]], (), "g"),
        (("g", "u"), [0.5, 0.5], (RateProcess("x", "other", "u", 1),), "u"),
        (("g", "u"), [0.5, 0.5], (RateProcess("x", "g", "other", 1),), "u"),
        (("g", "u"), [0.5, 0.5], (RateProcess("x", "g", "u", 1),) * 2, "u"),
        (("g", "u"), [1e308, 1], (RateProcess("x", "g", "u", 1e308),), "u"),
    ],
)
def test_invalid_population_or_topology_rejected(states, pop, ps, target):
    with pytest.raises(ValueError):
        population_flux_budget(states, pop, ps, target)
