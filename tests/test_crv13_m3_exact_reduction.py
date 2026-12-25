# ruff: noqa: E501
"""Data-independent acceptance tests for exact steady-state block elimination (CR v1.3 M3-03)."""

from __future__ import annotations

import numpy as np
import pytest

from arspectwin.kinetics.exact_reduction import (
    ExactReductionError,
    exact_steady_state_elimination,
    solve_exact_steady_state,
)
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    RateSystem,
    assemble_rate_matrix,
    solve_population,
)


def _three_state_system() -> tuple[tuple[str, ...], np.ndarray]:
    state_ids = ("L", "H", "I")
    processes = (
        RateProcess("L_to_H", "L", "H", 2.0, "test", "reaction"),
        RateProcess("H_to_L", "H", "L", 3.0, "test", "reaction"),
        RateProcess("H_to_I", "H", "I", 5.0, "test", "reaction"),
        RateProcess("I_to_H", "I", "H", 7.0, "test", "reaction"),
        RateProcess("L_to_I", "L", "I", 11.0, "test", "reaction"),
        RateProcess("I_to_L", "I", "L", 13.0, "test", "reaction"),
    )
    return state_ids, np.asarray(assemble_rate_matrix(state_ids, processes).matrix_s, dtype=np.float64)


def test_reference_steady_state_and_branching() -> None:
    state_ids, matrix = _three_state_system()
    solved = solve_population(RateSystem(state_ids, matrix, np.zeros(3)), PopulationConstraint(1.0))
    expected = np.asarray([125.0, 117.0, 98.0]) / 340.0
    assert np.allclose(solved.population_m3, expected, rtol=1e-12, atol=1e-15)
    # Tagged H outflow: 3/8 to L and 5/8 to I.
    h_index = state_ids.index("H")
    total_outflow = float(-matrix[h_index, h_index])
    assert total_outflow == pytest.approx(8.0)
    assert float(matrix[state_ids.index("L"), h_index]) / total_outflow == pytest.approx(3.0 / 8.0)
    assert float(matrix[state_ids.index("I"), h_index]) / total_outflow == pytest.approx(5.0 / 8.0)


@pytest.mark.parametrize("retained", [("L", "I"), ("L",), ("I",)])
def test_exact_elimination_reconstructs_all_populations(retained: tuple[str, ...]) -> None:
    state_ids, matrix = _three_state_system()
    result = solve_exact_steady_state(matrix, state_ids, retained, 1.0)
    population = np.asarray(result["population_array_m3"], dtype=np.float64)
    expected = np.asarray([125.0, 117.0, 98.0]) / 340.0
    assert np.allclose(population, expected, rtol=1e-11, atol=1e-13)
    # Normalization explicitly includes reconstructed eliminated-state populations.
    assert float(population.sum()) == pytest.approx(1.0, rel=1e-11)
    assert float(result["total_density_relative_error"]) < 1e-10
    assert float(result["full_matrix_normalized_residual"]) < 1e-10
    reduction = result["reduction"]
    assert reduction.eliminated_ids == tuple(sid for sid in state_ids if sid not in retained)
    # n_H = X n_L for the eliminated block; check elimination matrix against direct values.
    if retained == ("L", "I"):
        # n_H = (2 n_L + 7 n_I) / 8 from the H balance row.
        assert np.allclose(reduction.elimination_matrix, np.asarray([[2.0 / 8.0, 7.0 / 8.0]]), atol=1e-12)
    if retained == ("L",):
        assert np.allclose(reduction.elimination_matrix[:, 0], np.asarray([117.0 / 125.0, 98.0 / 125.0]), atol=1e-12)


def test_exact_elimination_matches_full_solve_at_arbitrary_total() -> None:
    state_ids, matrix = _three_state_system()
    total = 3.7e18
    full = solve_population(RateSystem(state_ids, matrix, np.zeros(3)), PopulationConstraint(total))
    reduced = solve_exact_steady_state(matrix, state_ids, ("L", "I"), total)
    assert np.allclose(np.asarray(reduced["population_array_m3"]), full.population_m3, rtol=1e-11, atol=1e-6)


def test_singular_eliminated_block_is_rejected() -> None:
    matrix = np.asarray([[-2.0, 0.0], [0.0, 0.0]], dtype=np.float64)
    with pytest.raises(ExactReductionError):
        exact_steady_state_elimination(matrix, ("L", "H"), ("L",))
    with pytest.raises(ExactReductionError):
        exact_steady_state_elimination(matrix, ("L", "H"), ("X",))
