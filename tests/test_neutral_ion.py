import numpy as np
import pytest

from arspectwin.kinetics.neutral_ion import (
    IonizationChannel,
    IonReturnChannel,
    assemble_neutral_ion_network,
    neutral_ion_balance,
)
from arspectwin.kinetics.system import PopulationConstraint, RateProcess, solve_population


def network(returns=()):
    return assemble_neutral_ion_network(
        ("g", "e"),
        (RateProcess("up", "g", "e", 2), RateProcess("down", "e", "g", 1)),
        ion_state_id="ion",
        electron_density_m3=2,
        ionization_channels=(IonizationChannel("ionize", "g", 0.5, "test-only"),),
        return_channels=returns,
    )


def test_transfer_conserves_nuclei_and_tracks_both_sides():
    n = network()
    np.testing.assert_array_equal(n.system.matrix_s.sum(axis=0), 0)
    b = neutral_ion_balance(n, [1, 2, 0])
    assert b.ionization_events_m3_s == b.ion_derivative_m3_s == 1
    assert b.neutral_derivative_m3_s == -1
    assert b.nuclei_derivative_m3_s == b.accounting_error_m3_s == 0


def test_irreversible_ionization_has_only_ion_absorbing_steady_state():
    n = network()
    s = solve_population(n.system, PopulationConstraint(10))
    np.testing.assert_allclose(s.population_m3, [0, 0, 10], atol=1e-14)
    assert n.return_channels == ()


def test_explicit_return_has_analytic_neutral_and_ion_stationary_populations():
    n = network((IonReturnChannel("return", "g", 3, "test-only"),))
    s = solve_population(n.system, PopulationConstraint(10))
    np.testing.assert_allclose(s.population_m3, [3, 6, 1], rtol=1e-14)
    b = neutral_ion_balance(n, s.population_m3)
    assert b.ionization_events_m3_s == pytest.approx(3)
    assert b.ion_return_events_m3_s == pytest.approx(3)
    assert abs(b.nuclei_derivative_m3_s) < 1e-14


@pytest.mark.parametrize("value", [True, -1, float("nan"), float("inf")])
def test_bad_channel_coefficient_rejected(value):
    with pytest.raises(ValueError):
        IonizationChannel("i", "g", value, "ref")


@pytest.mark.parametrize("defect", ["loss", "unknown", "duplicate", "ion_id", "ne", "overflow"])
def test_incompatible_boundary_or_channels_rejected(defect):
    base = (RateProcess("p", "g", "e", 1),)
    channels = (IonizationChannel("i", "g", 1, "ref"),)
    kwargs = dict(ion_state_id="ion", electron_density_m3=2, ionization_channels=channels)
    if defect == "loss":
        base = (RateProcess("loss", "g", None, 1),)
    elif defect == "unknown":
        kwargs["ionization_channels"] = (IonizationChannel("i", "unknown", 1, "ref"),)
    elif defect == "duplicate":
        kwargs["return_channels"] = (IonReturnChannel("i", "g", 1, "ref"),)
    elif defect == "ion_id":
        kwargs["ion_state_id"] = "g"
    elif defect == "ne":
        kwargs["electron_density_m3"] = -1
    else:
        kwargs["electron_density_m3"] = 1e308
        kwargs["ionization_channels"] = (IonizationChannel("i", "g", 2, "ref"),)
    with pytest.raises(ValueError):
        assemble_neutral_ion_network(("g", "e"), base, **kwargs)


def test_no_source_approval_or_return_is_implicitly_supplied():
    with pytest.raises(ValueError):
        IonReturnChannel("r", "g", 2, " ")
    n = network()
    assert len(n.processes) == 3
    np.testing.assert_array_equal(n.system.source_m3_s, 0)
