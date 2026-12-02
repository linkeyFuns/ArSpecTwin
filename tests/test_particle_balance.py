import numpy as np
import pytest

from arspectwin.kinetics.particle_balance import particle_balance
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix, solve_population


def test_analytic_open_two_state_balance_keeps_absolute_source_and_loss():
    # 2*a -> b, b -> a, loss 3*b, source(a)=12: b=4,a=8.
    ps = (
        RateProcess("up", "a", "b", 2),
        RateProcess("back", "b", "a", 1),
        RateProcess("loss", "b", None, 3),
    )
    system = assemble_rate_matrix(("a", "b"), ps, [12, 0])
    solution = solve_population(system)
    np.testing.assert_allclose(solution.population_m3, [8, 4])
    budget = particle_balance(("a", "b"), solution.population_m3, ps, [12, 0])
    assert budget.total_density_m3 == pytest.approx(12)
    assert budget.total_source_m3_s == budget.total_loss_m3_s == pytest.approx(12)
    np.testing.assert_allclose([s.derivative_m3_s for s in budget.states], 0, atol=1e-14)
    assert budget.explicit_loss_processes == 1


def test_nonequilibrium_particle_change_and_internal_transfer_cancellation():
    ps = (RateProcess("up", "a", "b", 2), RateProcess("loss", "b", None, 3))
    budget = particle_balance(("a", "b"), [5, 2], ps, [4, 1])
    assert [s.derivative_m3_s for s in budget.states] == [-6, 5]
    assert budget.total_source_m3_s == 5
    assert budget.total_loss_m3_s == 6
    assert budget.total_derivative_m3_s == budget.boundary_net_m3_s == -1
    assert budget.accounting_error_m3_s == 0


def test_closed_network_with_positive_source_reports_growth_not_normalization():
    ps = (RateProcess("up", "a", "b", 2),)
    budget = particle_balance(("a", "b"), [1, 0], ps, [3, 0])
    assert budget.total_derivative_m3_s == 3
    assert budget.total_loss_m3_s == 0
    assert budget.explicit_loss_processes == 0


@pytest.mark.parametrize(
    "density,source", [([-1], [0]), ([np.nan], [0]), ([1, 2], [0]), ([1], [-1]), ([1], [np.inf])]
)
def test_bad_densities_and_sources_rejected(density, source):
    with pytest.raises(ValueError):
        particle_balance(("a",), density, (), source)


def test_overflow_rejected():
    with pytest.raises(ValueError, match="finite density-rate products"):
        particle_balance(("a",), [2], (RateProcess("loss", "a", None, 1e308),))


def test_multiple_boundary_channels_and_source_scaling():
    ps = (RateProcess("l1", "a", None, 2), RateProcess("l2", "a", None, 3))
    b = particle_balance(("a",), [4e18], ps, [2e19])
    assert b.explicit_loss_processes == 2
    assert b.total_source_m3_s == b.total_loss_m3_s == 2e19
    assert b.total_derivative_m3_s == 0
