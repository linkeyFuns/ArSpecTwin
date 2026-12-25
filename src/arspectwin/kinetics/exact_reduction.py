# ruff: noqa: E501
"""Exact steady-state elimination of a high-state block from a linear CR rate matrix.

For a steady-state rate matrix ``M n = 0`` (column-population convention, ``dn/dt = M n``)
partitioned into retained states ``L`` and eliminated states ``H``::

    M_LL n_L + M_LH n_H = 0
    M_HL n_L + M_HH n_H = 0  =>  n_H = -M_HH^{-1} M_HL n_L = X n_L

The reduced stationary system is ``(M_LL + M_LH X) n_L = 0`` with the exact normalization
constraint ``(1^T + 1^T X) n_L = N_total`` and reconstructed populations ``n_H = X n_L``.

No inverse of ``M_HH`` is formed: the elimination matrix ``X`` is obtained by a linear solve
with the right-hand side ``-M_HL``. The Schur complement is algebraically exact; no
timescale-separation or quasi-steady-state assumption is introduced. This module is a
verification reference and is not wired into the production solver path.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import _dataset_component_matrices, _dataset_matrix
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateSystem,
    solve_population,
)


def build_dataset_rate_components(
    dataset: AtomicKineticDataset, te_eV: float
) -> tuple[tuple[str, ...], dict[str, NDArray[np.float64]]]:
    """Reuse the canonical dataset rate-matrix assembly for exact-elimination checks."""
    return _dataset_component_matrices(dataset, te_eV)


def build_dataset_rate_matrix(
    components: dict[str, NDArray[np.float64]], ne_m3: float
) -> NDArray[np.float64]:
    """Return M(ne) = M_s-1 + ne M_m3/s + ne^2 M_m6/s using the canonical assembly."""
    return np.asarray(_dataset_matrix(components, float(ne_m3)), dtype=np.float64)


class ExactReductionError(ValueError):
    """Raised when the eliminated block cannot be eliminated by a linear solve."""


@dataclass(frozen=True)
class ExactSteadyStateReduction:
    """Block elimination data for one fixed rate matrix and state ordering."""

    state_ids: tuple[str, ...]
    retained_ids: tuple[str, ...]
    eliminated_ids: tuple[str, ...]
    retained_positions: NDArray[np.int_]
    eliminated_positions: NDArray[np.int_]
    elimination_matrix: NDArray[np.float64]
    reduced_matrix: NDArray[np.float64]
    solve_residual: float

    def reconstruct(self, retained_populations: NDArray[np.float64]) -> NDArray[np.float64]:
        """Return the full state vector ordered as ``state_ids`` with n_H = X n_L."""
        retained = np.asarray(retained_populations, dtype=np.float64)
        if retained.shape != (len(self.retained_ids),):
            raise ValueError("retained population vector has an invalid shape")
        eliminated = self.elimination_matrix @ retained
        full = np.empty(len(self.state_ids), dtype=np.float64)
        full[self.retained_positions] = retained
        full[self.eliminated_positions] = eliminated
        return full


def _partition(state_ids: tuple[str, ...], retained_ids: tuple[str, ...]) -> tuple[NDArray[np.int_], NDArray[np.int_]]:
    if not retained_ids:
        raise ExactReductionError("retained state set must not be empty")
    if len(set(retained_ids)) != len(retained_ids):
        raise ExactReductionError("retained state IDs must be unique")
    known = set(state_ids)
    unknown = [sid for sid in retained_ids if sid not in known]
    if unknown:
        raise ExactReductionError(f"unknown retained state IDs: {unknown[:5]}")
    retained_set = set(retained_ids)
    retained_positions = np.asarray([i for i, sid in enumerate(state_ids) if sid in retained_set], dtype=np.int_)
    eliminated_positions = np.asarray([i for i, sid in enumerate(state_ids) if sid not in retained_set], dtype=np.int_)
    if eliminated_positions.size == 0:
        raise ExactReductionError("eliminated state set must not be empty")
    return retained_positions, eliminated_positions


def exact_steady_state_elimination(
    matrix: NDArray[np.float64],
    state_ids: tuple[str, ...],
    retained_ids: tuple[str, ...],
) -> ExactSteadyStateReduction:
    """Compute the exact block elimination (Schur complement) of the eliminated states ``H``."""
    rate = np.asarray(matrix, dtype=np.float64)
    if rate.shape != (len(state_ids), len(state_ids)):
        raise ExactReductionError("rate matrix shape does not match state_ids")
    if not np.all(np.isfinite(rate)):
        raise ExactReductionError("rate matrix contains non-finite values")
    retained_positions, eliminated_positions = _partition(state_ids, retained_ids)
    retained_ordered = tuple(state_ids[i] for i in retained_positions)
    eliminated_ordered = tuple(state_ids[i] for i in eliminated_positions)
    m_ll = rate[np.ix_(retained_positions, retained_positions)]
    m_lh = rate[np.ix_(retained_positions, eliminated_positions)]
    m_hl = rate[np.ix_(eliminated_positions, retained_positions)]
    m_hh = rate[np.ix_(eliminated_positions, eliminated_positions)]
    try:
        elimination = np.linalg.solve(m_hh, -m_hl)
    except np.linalg.LinAlgError as exc:
        raise ExactReductionError(f"eliminated block M_HH is singular: {exc}") from exc
    if not np.all(np.isfinite(elimination)):
        raise ExactReductionError("elimination matrix contains non-finite values")
    reduced = m_ll + m_lh @ elimination
    residual = float(np.max(np.abs(m_hh @ elimination + m_hl))) if m_hl.size else 0.0
    return ExactSteadyStateReduction(
        state_ids=tuple(state_ids),
        retained_ids=retained_ordered,
        eliminated_ids=eliminated_ordered,
        retained_positions=retained_positions,
        eliminated_positions=eliminated_positions,
        elimination_matrix=elimination,
        reduced_matrix=reduced,
        solve_residual=residual,
    )


def solve_exact_steady_state(
    matrix: NDArray[np.float64],
    state_ids: tuple[str, ...],
    retained_ids: tuple[str, ...],
    total_density_m3: float,
) -> dict[str, object]:
    """Solve the reduced stationary system and reconstruct all populations.

    The normalization constraint includes the reconstructed eliminated-state populations:
    ``weights = 1 + X^T 1``. The returned populations use the original ``state_ids`` order.
    """
    reduction = exact_steady_state_elimination(matrix, state_ids, retained_ids)
    normalization_weights = 1.0 + np.sum(reduction.elimination_matrix, axis=0)
    system = RateSystem(
        state_ids=reduction.retained_ids,
        matrix_s=reduction.reduced_matrix,
        source_m3_s=np.zeros(len(reduction.retained_ids), dtype=np.float64),
    )
    solved = solve_population(system, PopulationConstraint(float(total_density_m3), normalization_weights))
    retained = np.asarray(solved.population_m3, dtype=np.float64)
    full = reduction.reconstruct(retained)
    full_residual = np.asarray(matrix, dtype=np.float64) @ full
    matrix_scale = max(float(np.max(np.abs(matrix))), 1e-300)
    population_scale = max(float(np.max(np.abs(full))), 1e-300)
    normalized_residual = float(np.max(np.abs(full_residual)) / (matrix_scale * population_scale))
    total_error = abs(float(full.sum()) - float(total_density_m3)) / float(total_density_m3)
    return {
        "reduction": reduction,
        "retained_populations_m3": retained,
        "population_array_m3": full,
        "reduced_relative_residual": float(solved.relative_residual),
        "full_matrix_normalized_residual": normalized_residual,
        "full_matrix_max_abs_residual_m-3_s-1": float(np.max(np.abs(full_residual))),
        "total_density_relative_error": total_error,
        "finite_nonnegative": bool(np.all(np.isfinite(full)) and np.all(full >= 0.0)),
        "elimination_solve_residual": reduction.solve_residual,
        "condition_number": float(solved.condition_number),
    }
