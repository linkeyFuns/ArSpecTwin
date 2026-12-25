# ruff: noqa: E501
"""Detailed-balance-consistent evaluation of paired collisional excitation/deexcitation processes.

The canonical solver interpolates tabulated excitation and deexcitation rates independently
at the evaluation temperature. Because the deexcitation table follows k_deexc(T) ~ exp(gap/T) k_exc(T),
linear interpolation between grid nodes breaks detailed balance at temperatures between nodes.
This module provides a verification/evaluation reference that identifies excitation/deexcitation
process pairs whose tabulated values satisfy detailed balance on every grid node and reconstructs
the reverse coefficient at the actual evaluation temperature from the forward coefficient:

    k_deexc(T) = (g_low / g_up) * exp(gap / T) * k_exc(T)

Only node-consistent pairs are reconstructed; aggregated/effective processes (e.g. statistical-weight
superlevel reduction channels) that do not satisfy pairwise detailed balance on the grid are left
unchanged and reported. This module is a verification reference; the production solver is unchanged.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import brentq

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import (
    _charge_density,
    _dataset_matrix,
    _package_solution,
    _solve_condition_matrix,
)
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process, evaluate_radiative_rate
from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix


@dataclass(frozen=True)
class DetailedBalancePair:
    """A verified excitation/deexcitation pair whose tabulated rates satisfy node detailed balance."""

    excitation_process_id: str
    deexcitation_process_id: str
    low_state: str
    high_state: str
    gap_eV: float
    low_degeneracy: int
    high_degeneracy: int
    grid_max_relative_error: float


def find_detailed_balance_pairs(dataset: AtomicKineticDataset, *, rel_tol: float = 1e-8) -> tuple[tuple[DetailedBalancePair, ...], dict[str, Any]]:
    """Return node-consistent excitation/deexcitation pairs and exclusion diagnostics."""
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    excitations: dict[tuple[str, str], Any] = {}
    deexcitations: dict[tuple[str, str], Any] = {}
    for proc in dataset.processes:
        if proc.kind == "excitation":
            excitations.setdefault((proc.from_level_id, proc.to_level_id), proc)
        elif proc.kind == "deexcitation":
            deexcitations.setdefault((proc.from_level_id, proc.to_level_id), proc)
    pairs: list[DetailedBalancePair] = []
    excluded: list[dict[str, Any]] = []
    max_consistent_error = 0.0

    def _category(deexc: Any) -> str:
        return "aggregated_superlevel_effective" if deexc.process_id.startswith("crv13_super_reduced") else "pre_existing_pair"

    for (low_id, high_id), exc in excitations.items():
        deexc = deexcitations.get((high_id, low_id))
        if deexc is None:
            continue
        gap = float(levels[high_id].energy_eV) - float(levels[low_id].energy_eV)
        g_low, g_up = int(levels[low_id].degeneracy), int(levels[high_id].degeneracy)
        base_record = {"low": low_id, "high": high_id, "deexcitation_process_id": deexc.process_id, "category": _category(deexc)}
        if gap <= 0 or g_low <= 0 or g_up <= 0:
            excluded.append({**base_record, "reason": "non_positive_gap_or_degeneracy"})
            continue
        grid_exc = np.asarray(exc.grid_eV, dtype=np.float64)
        grid_deexc = np.asarray(deexc.grid_eV, dtype=np.float64)
        if grid_exc.shape != grid_deexc.shape or not np.allclose(grid_exc, grid_deexc, rtol=0.0, atol=1e-12):
            excluded.append({**base_record, "reason": "grid_mismatch"})
            continue
        k_exc = np.asarray(exc.values_si(), dtype=np.float64)
        k_deexc = np.asarray(deexc.values_si(), dtype=np.float64)
        if np.any(k_exc < 0) or np.any(k_deexc < 0):
            excluded.append({**base_record, "reason": "negative_rate"})
            continue
        expected = (g_low / g_up) * np.exp(gap / grid_exc) * k_exc
        positive = expected > 0
        if np.any(positive & (k_deexc <= 0)) or np.any((~positive) & (k_deexc > 0)):
            excluded.append({**base_record, "reason": "zero_pattern_mismatch"})
            continue
        rel_error = float(np.max(np.abs(k_deexc[positive] - expected[positive]) / expected[positive])) if np.any(positive) else 0.0
        if rel_error <= rel_tol:
            pairs.append(DetailedBalancePair(
                excitation_process_id=exc.process_id, deexcitation_process_id=deexc.process_id,
                low_state=low_id, high_state=high_id, gap_eV=gap, low_degeneracy=g_low, high_degeneracy=g_up,
                grid_max_relative_error=rel_error,
            ))
            max_consistent_error = max(max_consistent_error, rel_error)
        else:
            excluded.append({**base_record, "reason": "node_detailed_balance_deviation", "max_relative_error": rel_error})
    excluded_categories = sorted({item["category"] for item in excluded})
    aggregated_reconstructed = sum(1 for pair in pairs if pair.deexcitation_process_id.startswith("crv13_super_reduced"))
    info = {
        "consistent_pair_count": len(pairs),
        "excluded_pair_count": len(excluded),
        "excluded_reasons": {
            reason: sum(1 for item in excluded if item["reason"] == reason)
            for reason in sorted({item["reason"] for item in excluded})
        },
        "excluded_by_category": {
            category: sum(1 for item in excluded if item["category"] == category) for category in excluded_categories
        },
        "excluded_aggregated_superlevel_effective_pair_count": sum(1 for item in excluded if item["category"] == "aggregated_superlevel_effective"),
        "excluded_pre_existing_pair_count": sum(1 for item in excluded if item["category"] == "pre_existing_pair"),
        "aggregated_superlevel_pairs_reconstructed": aggregated_reconstructed,
        "max_grid_relative_error_of_consistent_pairs": max_consistent_error,
        "rel_tol": rel_tol,
        "excluded_examples": excluded[:5],
    }
    return tuple(pairs), info


def _components_with_detailed_balance(
    dataset: AtomicKineticDataset,
    te_eV: float,
    *,
    rel_tol: float = 1e-8,
) -> tuple[tuple[str, ...], dict[str, NDArray[np.float64]], dict[str, Any]]:
    state_ids = tuple(level.level_id for level in dataset.snapshot.levels)
    pairs, info = find_detailed_balance_pairs(dataset, rel_tol=rel_tol)
    pair_by_deexc = {pair.deexcitation_process_id: pair for pair in pairs}
    processes_by_id = {proc.process_id: proc for proc in dataset.processes}
    buckets: dict[str, list[RateProcess]] = {"s-1": [], "m3/s": [], "m6/s": []}
    reconstructed = 0
    for proc in dataset.processes:
        evaluation = evaluate_kinetic_process(proc, te_eV)
        unit = evaluation.canonical_unit
        if unit not in buckets:
            raise ValueError(f"unsupported canonical kinetic rate unit: {unit}")
        coefficient = evaluation.coefficient_si
        pair = pair_by_deexc.get(proc.process_id)
        if pair is not None:
            excitation = processes_by_id[pair.excitation_process_id]
            k_exc_te = evaluate_kinetic_process(excitation, te_eV).coefficient_si
            coefficient = (pair.low_degeneracy / pair.high_degeneracy) * math.exp(pair.gap_eV / float(te_eV)) * k_exc_te
            reconstructed += 1
        buckets[unit].append(RateProcess(
            process_id=proc.process_id, from_state=proc.from_level_id, to_state=proc.to_level_id,
            rate_s=float(coefficient), process_group="detailed_balance_evaluation", process_type=proc.kind,
        ))
    for transition in dataset.snapshot.transitions:
        evaluation = evaluate_radiative_rate(transition)
        buckets["s-1"].append(RateProcess(
            process_id=transition.transition_id, from_state=transition.upper_level_id, to_state=transition.lower_level_id,
            rate_s=evaluation.coefficient_si, process_group="detailed_balance_evaluation_radiative", process_type="radiative",
        ))
    zero = np.zeros((len(state_ids), len(state_ids)), dtype=np.float64)
    matrices = {unit: assemble_rate_matrix(state_ids, tuple(items)).matrix_s if items else zero.copy() for unit, items in buckets.items()}
    info = dict(info)
    info["reconstructed_deexcitation_processes_at_Te"] = reconstructed
    return state_ids, matrices, info


def solve_cr_condition_detailed_balance(
    dataset: AtomicKineticDataset,
    *,
    mode: str,
    te_eV: float,
    total_ar_m3: float,
    ne_m3: float | None = None,
    rel_tol: float = 1e-8,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Solve a CR condition with evaluation-temperature detailed-balance reconstruction.

    Returns the packaged solution dict (same structure as the canonical solver output) and the
    detailed-balance pairing diagnostics.
    """
    state_ids, components, info = _components_with_detailed_balance(dataset, te_eV, rel_tol=rel_tol)
    if mode == "fixed_ne":
        if ne_m3 is None:
            raise ValueError("ne_m3 is required for fixed_ne mode")
        matrix = _dataset_matrix(components, ne_m3)
        solved = _solve_condition_matrix(matrix, state_ids, total_ar_m3)
        packaged = _package_solution(dataset, state_ids, matrix, solved, te_eV=te_eV, ne_m3=ne_m3, total_ar_m3=total_ar_m3, mode=mode, charge_neutrality_relative_error=None)
        return packaged, info
    if mode != "quasineutral":
        raise ValueError(f"unsupported CR condition mode: {mode}")

    def evaluate(ne_value: float) -> tuple[float, np.ndarray, dict[str, Any]]:
        matrix = _dataset_matrix(components, ne_value)
        solved = _solve_condition_matrix(matrix, state_ids, total_ar_m3)
        charge = _charge_density(dataset, solved["population_array_m3"])
        return charge - ne_value, matrix, solved

    lo, hi = 1e12, max(2.0 * float(total_ar_m3), 1e15)
    grid = np.geomspace(lo, hi, 240)
    previous: tuple[float, float] | None = None
    bracket: tuple[float, float] | None = None
    for ne_value in grid:
        try:
            value, _matrix, _solved = evaluate(float(ne_value))
        except ValueError:
            continue
        if previous is not None and previous[1] * value <= 0.0:
            bracket = (previous[0], float(ne_value))
            break
        previous = (float(ne_value), value)
    if bracket is None:
        raise ValueError("detailed-balance quasineutral bracket failed")
    root = float(np.exp(brentq(lambda x: evaluate(float(np.exp(x)))[0], float(np.log(bracket[0])), float(np.log(bracket[1])), xtol=1e-12, rtol=1e-12, maxiter=200)))
    _value, matrix, solved = evaluate(root)
    charge = _charge_density(dataset, solved["population_array_m3"])
    charge_error = abs(charge - root) / max(root, 1e-300)
    packaged = _package_solution(dataset, state_ids, matrix, solved, te_eV=te_eV, ne_m3=root, total_ar_m3=total_ar_m3, mode=mode, charge_neutrality_relative_error=charge_error)
    return packaged, info
