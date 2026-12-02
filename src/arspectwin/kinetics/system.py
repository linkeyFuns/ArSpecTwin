"""Assembly and reference solution of reduced rate equations.

The matrix convention is ``dn/dt = M @ n + source``. A process from state i to state j removes
``rate * n[i]`` from i and adds it to j. A process with no target is an explicit loss.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.linalg import qr

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class RateProcess:
    process_id: str
    from_state: str
    to_state: str | None
    rate_s: float
    process_group: str = "unspecified"
    process_type: str = "unspecified"

    def __post_init__(self) -> None:
        identity = (self.process_id, self.from_state, self.process_group, self.process_type)
        if any(not value for value in identity):
            raise ValueError("process identity, source, group, and type are required")
        if self.to_state == self.from_state:
            raise ValueError("a process cannot have the same source and target state")
        if not np.isfinite(self.rate_s) or self.rate_s < 0.0:
            raise ValueError("process rate must be non-negative and finite")


@dataclass(frozen=True)
class RateSystem:
    state_ids: tuple[str, ...]
    matrix_s: FloatArray
    source_m3_s: FloatArray

    def __post_init__(self) -> None:
        size = len(self.state_ids)
        matrix = np.asarray(self.matrix_s, dtype=np.float64)
        source = np.asarray(self.source_m3_s, dtype=np.float64)
        if size == 0 or len(set(self.state_ids)) != size:
            raise ValueError("state IDs must be non-empty and unique")
        if matrix.shape != (size, size) or source.shape != (size,):
            raise ValueError("rate-system matrix or source has an invalid shape")
        if not np.all(np.isfinite(matrix)) or not np.all(np.isfinite(source)):
            raise ValueError("rate-system values must be finite")
        if np.any(source < 0.0):
            raise ValueError("external source must be non-negative")
        object.__setattr__(self, "matrix_s", matrix)
        object.__setattr__(self, "source_m3_s", source)


@dataclass(frozen=True)
class PopulationConstraint:
    total_density_m3: float
    weights: FloatArray | None = None

    def __post_init__(self) -> None:
        if not np.isfinite(self.total_density_m3) or self.total_density_m3 <= 0.0:
            raise ValueError("total density must be positive and finite")
        if self.weights is not None:
            weights = np.asarray(self.weights, dtype=np.float64)
            if weights.ndim != 1 or not np.all(np.isfinite(weights)):
                raise ValueError("constraint weights must be a finite one-dimensional array")
            if np.all(weights == 0.0):
                raise ValueError("at least one constraint weight must be non-zero")
            object.__setattr__(self, "weights", weights)


@dataclass(frozen=True)
class PopulationSolution:
    population_m3: FloatArray
    residual_m3_s: FloatArray
    relative_residual: float
    condition_number: float
    rank: int


def assemble_rate_matrix(
    state_ids: tuple[str, ...],
    processes: tuple[RateProcess, ...],
    source_m3_s: ArrayLike | None = None,
) -> RateSystem:
    """Assemble a rate matrix using a column-population convention."""

    if len(state_ids) == 0 or len(set(state_ids)) != len(state_ids):
        raise ValueError("state IDs must be non-empty and unique")
    index = {state_id: position for position, state_id in enumerate(state_ids)}
    matrix = np.zeros((len(state_ids), len(state_ids)), dtype=np.float64)
    process_ids: set[str] = set()
    for process in processes:
        if process.process_id in process_ids:
            raise ValueError(f"duplicate process ID: {process.process_id}")
        process_ids.add(process.process_id)
        if process.from_state not in index:
            raise ValueError(f"unknown process source state: {process.from_state}")
        if process.to_state is not None and process.to_state not in index:
            raise ValueError(f"unknown process target state: {process.to_state}")
        source_index = index[process.from_state]
        matrix[source_index, source_index] -= process.rate_s
        if process.to_state is not None:
            target_index = index[process.to_state]
            matrix[target_index, source_index] += process.rate_s

    source = (
        np.zeros(len(state_ids), dtype=np.float64)
        if source_m3_s is None
        else np.asarray(source_m3_s, dtype=np.float64)
    )
    return RateSystem(state_ids=state_ids, matrix_s=matrix, source_m3_s=source)


def steady_state_residual(system: RateSystem, population_m3: ArrayLike) -> FloatArray:
    """Return ``M @ n + source`` for a proposed steady state."""

    population = np.asarray(population_m3, dtype=np.float64)
    if population.shape != (len(system.state_ids),) or not np.all(np.isfinite(population)):
        raise ValueError("population has an invalid shape or non-finite values")
    return np.asarray(system.matrix_s @ population + system.source_m3_s, dtype=np.float64)


def solve_population(
    system: RateSystem,
    constraint: PopulationConstraint | None = None,
    *,
    negative_tolerance: float = 1e-12,
) -> PopulationSolution:
    """Solve a steady rate system with an optional density constraint.

    A density constraint is primarily intended for a closed, rank-deficient population system.
    It replaces one linearly dependent rate equation. Rows are equilibrated before solving to
    avoid mixing the numerical scales of rates and density normalization.
    """

    matrix = system.matrix_s
    right_hand_side = -system.source_m3_s
    if constraint is None:
        if np.linalg.matrix_rank(matrix) < matrix.shape[0]:
            raise ValueError("rate matrix is singular; supply an explicit population constraint")
        population = np.linalg.solve(matrix, right_hand_side)
        rank = matrix.shape[0]
        solved_matrix = matrix
    else:
        matrix_rank = int(np.linalg.matrix_rank(matrix))
        if matrix_rank != matrix.shape[0] - 1:
            raise ValueError("one population constraint requires a rate matrix of rank N-1")
        weights = (
            np.ones(len(system.state_ids), dtype=np.float64)
            if constraint.weights is None
            else constraint.weights
        )
        if weights.shape != (len(system.state_ids),):
            raise ValueError("constraint weights must match the state count")
        _, _, row_pivots = qr(matrix.T, pivoting=True, mode="economic")
        dependent_row = int(row_pivots[matrix_rank])
        constrained_matrix = matrix.copy()
        constrained_rhs = right_hand_side.copy()
        constrained_matrix[dependent_row, :] = weights
        constrained_rhs[dependent_row] = constraint.total_density_m3
        row_scale = np.linalg.norm(constrained_matrix, axis=1)
        if np.any(row_scale == 0.0):
            raise ValueError("constrained rate system still contains an empty equation")
        solved_matrix = constrained_matrix / row_scale[:, np.newaxis]
        solved_rhs = constrained_rhs / row_scale
        if np.linalg.matrix_rank(solved_matrix) < solved_matrix.shape[0]:
            raise ValueError("population constraint does not make the rate system unique")
        population = np.linalg.solve(solved_matrix, solved_rhs)
        rank = solved_matrix.shape[0]

    scale = max(
        float(np.linalg.norm(system.source_m3_s)),
        float(np.linalg.norm(matrix, ord=2) * np.linalg.norm(population)),
        np.finfo(np.float64).tiny,
    )
    residual = steady_state_residual(system, population)
    relative_residual = float(np.linalg.norm(residual) / scale)
    population_scale = max(float(np.max(np.abs(population))), 1.0)
    if np.any(population < -negative_tolerance * population_scale):
        raise ValueError("steady-state solution contains materially negative populations")
    population = np.maximum(population, 0.0)
    return PopulationSolution(
        population_m3=np.asarray(population, dtype=np.float64),
        residual_m3_s=residual,
        relative_residual=relative_residual,
        condition_number=float(np.linalg.cond(solved_matrix)),
        rank=int(rank),
    )
