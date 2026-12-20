from math import log

import numpy as np
import pytest
from scipy.linalg import expm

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


@pytest.mark.parametrize(
    ("ionization_s", "return_s"), [(4.0, 1.0), (4.0, 0.0), (0.0, 1.0), (0.0, 0.0)],
)
def test_two_charge_state_reference_transient_and_steady_state(
    ionization_s: float, return_s: float,
) -> None:
    # Synthetic frequencies for the algebraic reference, not measured argon rates.
    total_density = 1.0e18
    electron_density = 2.0e18
    initial_fraction = 0.2
    system = assemble_neutral_ion_network(
        ("neutral",), (),
        ion_state_id="ion",
        electron_density_m3=electron_density,
        ionization_channels=(
            IonizationChannel("i", "neutral", ionization_s / electron_density, "synthetic"),
        ),
        return_channels=(IonReturnChannel("r", "neutral", return_s, "synthetic"),),
    ).system
    start = total_density * np.array([1.0 - initial_fraction, initial_fraction])
    frequency = ionization_s + return_s
    np.testing.assert_array_equal(system.matrix_s.sum(axis=0), 0)

    if frequency:
        steady_fraction = ionization_s / frequency
        steady = solve_population(system, PopulationConstraint(total_density))
        np.testing.assert_allclose(
            steady.population_m3 / total_density, [1.0 - steady_fraction, steady_fraction],
            rtol=1e-14, atol=1e-14,
        )
        times = (0.0, 0.1 / frequency, 1.0 / frequency, 30.0 / frequency)
    else:
        steady_fraction = initial_fraction
        with pytest.raises(ValueError, match="rank N-1"):
            solve_population(system, PopulationConstraint(total_density))
        times = (0.0, 10.0)
    for time in times:
        advanced = expm(system.matrix_s * time) @ start
        deviation = (initial_fraction - steady_fraction) * np.exp(-frequency * time)
        fraction = steady_fraction + deviation
        assert np.all(advanced >= 0.0)
        assert advanced.sum() == pytest.approx(total_density, rel=1e-14)
        np.testing.assert_allclose(
            advanced / total_density, [1.0 - fraction, fraction], rtol=1e-14, atol=1e-14,
        )


def test_two_charge_state_pulsed_reference_preserves_inventory_at_drive_changes() -> None:
    total_density = 1e18
    start = total_density * np.array([0.8, 0.2])
    # Independent of line tables and calibrated rates. Drives change both the
    # electron density and the balance between ionization and explicit return.
    segments = [
        (3e18, 1e-18, 1.0, log(2.0) / 4),
        (0.0, 1e-18, 0.0, 0.1),
        (1e18, 1e-18, 3.0, log(2.0) / 2),
    ]
    expected_fractions = [0.475, 0.475, 0.30625]
    propagators = []
    population = start
    for (electron_density, coefficient, return_s, duration), expected in zip(
        segments, expected_fractions, strict=True,
    ):
        network = assemble_neutral_ion_network(
            ("neutral",), (), ion_state_id="ion", electron_density_m3=electron_density,
            ionization_channels=(IonizationChannel("i", "neutral", coefficient, "synthetic"),),
            return_channels=(IonReturnChannel("r", "neutral", return_s, "synthetic"),),
        )
        matrix = network.system.matrix_s
        propagator = expm(matrix * duration)
        propagators.append(propagator)
        half_step = expm(matrix * (duration / 2))
        split = half_step @ (half_step @ population)
        population = propagator @ population
        np.testing.assert_allclose(
            split / total_density, population / total_density, rtol=0.0, atol=1e-14,
        )
        np.testing.assert_allclose(
            population / total_density, [1 - expected, expected], rtol=0.0, atol=1e-14,
        )
        assert np.all(population >= 0.0)
        assert population.sum() == pytest.approx(total_density, rel=1e-14)

    reverse_order = propagators[0] @ propagators[1] @ propagators[2] @ start
    assert reverse_order[1] / total_density == pytest.approx(0.49375, rel=1e-14)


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
