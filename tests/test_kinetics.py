from __future__ import annotations

import numpy as np
import pytest

from arspectwin.kinetics import (
    PopulationConstraint,
    RateProcess,
    RateTable,
    assemble_rate_matrix,
    interpolate_rate_table,
    solve_population,
)


def test_closed_two_state_system_conserves_population_and_reaches_ratio() -> None:
    system = assemble_rate_matrix(
        ("lower", "upper"),
        (
            RateProcess("up", "lower", "upper", 2.0),
            RateProcess("down", "upper", "lower", 1.0),
        ),
    )
    np.testing.assert_allclose(system.matrix_s.sum(axis=0), 0.0, atol=1e-15)
    solution = solve_population(system, PopulationConstraint(total_density_m3=3.0))
    np.testing.assert_allclose(solution.population_m3, [1.0, 2.0], rtol=1e-12)
    assert solution.population_m3.sum() == pytest.approx(3.0)
    assert solution.relative_residual < 1e-12


def test_constrained_solution_is_stable_across_large_rate_scale() -> None:
    system = assemble_rate_matrix(
        ("lower", "upper"),
        (
            RateProcess("up", "lower", "upper", 2e9),
            RateProcess("down", "upper", "lower", 1e9),
        ),
    )
    solution = solve_population(system, PopulationConstraint(total_density_m3=3e20))
    np.testing.assert_allclose(solution.population_m3, [1e20, 2e20], rtol=1e-12)
    assert solution.relative_residual < 1e-12


def test_open_source_loss_system_has_expected_steady_state() -> None:
    system = assemble_rate_matrix(
        ("state",),
        (RateProcess("loss", "state", None, 2.0),),
        source_m3_s=[10.0],
    )
    solution = solve_population(system)
    np.testing.assert_allclose(solution.population_m3, [5.0])
    assert solution.relative_residual < 1e-14


def test_singular_system_requires_constraint() -> None:
    system = assemble_rate_matrix(
        ("lower", "upper"),
        (
            RateProcess("up", "lower", "upper", 2.0),
            RateProcess("down", "upper", "lower", 1.0),
        ),
    )
    with pytest.raises(ValueError, match="singular"):
        solve_population(system)


def test_one_constraint_rejects_more_than_one_missing_rank() -> None:
    system = assemble_rate_matrix(("a", "b", "c"), ())
    with pytest.raises(ValueError, match="rank N-1"):
        solve_population(system, PopulationConstraint(total_density_m3=1.0))


def test_rate_matrix_uses_documented_column_convention() -> None:
    system = assemble_rate_matrix(
        ("a", "b"),
        (RateProcess("a-to-b", "a", "b", 4.0),),
    )
    np.testing.assert_array_equal(system.matrix_s, [[-4.0, 0.0], [4.0, 0.0]])


def test_rate_table_interpolates_log_log_and_reproduces_nodes() -> None:
    table = RateTable(
        reduced_field_Td=np.array([1.0, 10.0, 100.0]),
        rate_coefficient_m3_s=np.array([1e-16, 1e-14, 1e-12]),
        process_id="synthetic-excitation",
        source_id="synthetic-test-source",
    )
    np.testing.assert_allclose(
        interpolate_rate_table(table, [1.0, 10.0, 100.0]),
        table.rate_coefficient_m3_s,
        rtol=1e-14,
    )
    assert interpolate_rate_table(table, 10.0**0.5) == pytest.approx(1e-15)


def test_rate_table_refuses_extrapolation() -> None:
    table = RateTable(
        reduced_field_Td=np.array([1.0, 10.0]),
        rate_coefficient_m3_s=np.array([1e-16, 1e-14]),
        process_id="synthetic-excitation",
        source_id="synthetic-test-source",
    )
    with pytest.raises(ValueError, match="outside"):
        interpolate_rate_table(table, 0.5)
