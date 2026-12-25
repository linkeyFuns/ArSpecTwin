"""State-resolved solver adapter for AtomicKineticDataset (kinetics layer reuses atomic contracts)."""
# ruff: noqa: E501

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.optimize import brentq

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    RateSystem,
    assemble_rate_matrix,
    solve_population,
)


def _dataset_component_matrices(
    dataset: AtomicKineticDataset, te_eV: float
) -> tuple[tuple[str, ...], dict[str, np.ndarray]]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    state_ids = tuple(levels.keys())
    buckets: dict[str, list[RateProcess]] = {"s-1": [], "m3/s": [], "m6/s": []}
    for process in dataset.processes:
        if process.quantity == "effective_cr_rate":
            raise ValueError("effective CR coefficients must stay separate from state-resolved solver")
        if process.axis != "electron_temperature_eV":
            raise ValueError(f"unsupported non-thermal kinetic process: {process.process_id}")
        values_si = process.values_si()
        base_rate = (
            float(values_si[0])
            if len(process.grid_eV) == 1
            else float(np.interp(te_eV, np.asarray(process.grid_eV), np.asarray(values_si)))
        )
        unit = str(process.unit)
        if process.kind == "recombination" and process.recombination_mechanism == "three_body":
            unit = "m6/s"
        if unit not in buckets:
            raise ValueError(f"unsupported kinetic rate unit for {process.process_id}: {unit}")
        buckets[unit].append(
            RateProcess(
                process_id=process.process_id,
                from_state=process.from_level_id,
                to_state=process.to_level_id,
                rate_s=base_rate,
                process_group="atomic_kinetic_dataset",
                process_type=process.kind,
            )
        )
    for transition in dataset.snapshot.transitions:
        buckets["s-1"].append(
            RateProcess(
                process_id=transition.transition_id,
                from_state=transition.upper_level_id,
                to_state=transition.lower_level_id,
                rate_s=float(transition.einstein_a_s),
                process_group="atomic_kinetic_dataset_radiative",
                process_type="radiative",
            )
        )
    zero = np.zeros((len(state_ids), len(state_ids)), dtype=np.float64)
    matrices = {
        unit: assemble_rate_matrix(state_ids, tuple(items)).matrix_s if items else zero.copy()
        for unit, items in buckets.items()
    }
    return state_ids, matrices


def _dataset_matrix(components: dict[str, np.ndarray], ne_m3: float) -> np.ndarray:
    return (
        components["s-1"]
        + float(ne_m3) * components["m3/s"]
        + float(ne_m3) * float(ne_m3) * components["m6/s"]
    )


def _solve_dataset_matrix(
    matrix: np.ndarray, state_ids: tuple[str, ...], total_ar_m3: float
) -> dict[str, Any]:
    system = RateSystem(
        state_ids=state_ids,
        matrix_s=matrix,
        source_m3_s=np.zeros(len(state_ids), dtype=np.float64),
    )
    solved = solve_population(system, PopulationConstraint(total_ar_m3))
    population = np.asarray(solved.population_m3, dtype=np.float64)
    return {
        "population_array_m3": population,
        "relative_residual": float(solved.relative_residual),
        "rank": int(solved.rank),
        "finite_nonnegative": bool(np.all(np.isfinite(population)) and np.all(population >= 0.0)),
        "solver_path": "population_constraint_qr",
    }


def _solve_dataset_matrix_direct(
    matrix: np.ndarray, state_ids: tuple[str, ...], total_ar_m3: float
) -> dict[str, Any]:
    n = matrix.shape[0]
    last_error = "direct constrained solve failed"
    for dropped in range(n - 1, -1, -1):
        constrained = matrix.copy()
        rhs = np.zeros(n, dtype=np.float64)
        constrained[dropped, :] = 1.0
        rhs[dropped] = total_ar_m3
        scale = np.linalg.norm(constrained, axis=1)
        if np.any(scale == 0.0):
            continue
        try:
            population = np.linalg.solve(constrained / scale[:, np.newaxis], rhs / scale)
        except np.linalg.LinAlgError as exc:
            last_error = str(exc)
            continue
        if not np.all(np.isfinite(population)) or np.any(population < -1e-12 * total_ar_m3):
            continue
        residual = matrix @ population
        residual[dropped] = 0.0
        matrix_scale = max(float(np.max(np.abs(matrix))), 1e-300)
        population_scale = max(float(np.max(np.abs(population))), 1e-300)
        relative_residual = (
            float(np.max(np.abs(residual))) / (matrix_scale * population_scale)
            if n > 1
            else float(np.max(np.abs(residual)))
        )
        return {
            "population_array_m3": np.asarray(population, dtype=np.float64),
            "relative_residual": relative_residual,
            "rank": n,
            "finite_nonnegative": bool(np.all(population >= 0.0)),
            "solver_path": "direct_constrained_row_fallback",
            "dropped_row": int(dropped),
        }
    raise ValueError(f"direct constrained solve failed: {last_error}")


def _solve_condition_matrix(
    matrix: np.ndarray, state_ids: tuple[str, ...], total_ar_m3: float
) -> dict[str, Any]:
    try:
        return _solve_dataset_matrix(matrix, state_ids, total_ar_m3)
    except ValueError:
        return _solve_dataset_matrix_direct(matrix, state_ids, total_ar_m3)


def _charge_density(dataset: AtomicKineticDataset, population: np.ndarray) -> float:
    levels = list(dataset.snapshot.levels)
    species_charge = {item.species_id: float(item.charge) for item in dataset.species}
    return float(
        sum(
            population[i] * species_charge.get(levels[i].species, 0.0)
            for i in range(len(levels))
        )
    )


def _package_solution(
    dataset: AtomicKineticDataset,
    state_ids: tuple[str, ...],
    matrix: np.ndarray,
    solved: dict[str, Any],
    *,
    te_eV: float,
    ne_m3: float,
    total_ar_m3: float,
    mode: str,
    charge_neutrality_relative_error: float | None,
) -> dict[str, Any]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    population = np.asarray(solved["population_array_m3"], dtype=np.float64)
    fractions = {
        species: float(
            sum(
                population[i]
                for i, sid in enumerate(state_ids)
                if levels[sid].species == species
            )
            / total_ar_m3
        )
        for species in ("ArI", "ArII", "ArIII")
    }
    return {
        "mode": mode,
        "te_eV": te_eV,
        "ne_m3": ne_m3,
        "total_ar_m3": total_ar_m3,
        "population_m3": {sid: float(population[i]) for i, sid in enumerate(state_ids)},
        "population_array_m3": population,
        "fractions": fractions,
        "relative_residual": float(solved["relative_residual"]),
        "rank": int(solved["rank"]),
        "finite_nonnegative": bool(solved["finite_nonnegative"]),
        "total_density_relative_error": abs(float(population.sum()) - total_ar_m3) / total_ar_m3,
        "charge_neutrality_relative_error": charge_neutrality_relative_error,
        "matrix": matrix,
        "state_ids": state_ids,
        "solver_path": str(solved.get("solver_path", "unknown")),
    }


def solve_atomic_kinetic_dataset(
    dataset: AtomicKineticDataset,
    *,
    te_eV: float,
    ne_m3: float,
    total_ar_m3: float,
) -> dict[str, Any]:
    """Solve populations using existing RateProcess/assemble_rate_matrix/solve_population."""
    state_ids, components = _dataset_component_matrices(dataset, te_eV)
    matrix = _dataset_matrix(components, ne_m3)
    solved = _solve_condition_matrix(matrix, state_ids, total_ar_m3)
    packaged = _package_solution(
        dataset, state_ids, matrix, solved, te_eV=te_eV, ne_m3=ne_m3, total_ar_m3=total_ar_m3, mode="fixed_ne", charge_neutrality_relative_error=None
    )
    return packaged


def solve_atomic_kinetic_dataset_quasineutral(
    dataset: AtomicKineticDataset,
    *,
    te_eV: float,
    total_ar_m3: float,
    log_scan_points: int = 240,
) -> dict[str, Any]:
    """Solve quasi-neutral steady state with extended log scan and constrained-row fallback."""
    state_ids, components = _dataset_component_matrices(dataset, te_eV)

    def evaluate(ne_m3: float) -> tuple[float, np.ndarray, dict[str, Any]]:
        matrix = _dataset_matrix(components, ne_m3)
        solved = _solve_condition_matrix(matrix, state_ids, total_ar_m3)
        charge = _charge_density(dataset, solved["population_array_m3"])
        return charge - ne_m3, matrix, solved

    lo = 1e12
    hi = max(2.0 * float(total_ar_m3), 1e15)
    grid = np.geomspace(lo, hi, log_scan_points)
    previous: tuple[float, float] | None = None
    bracket: tuple[float, float] | None = None
    for ne in grid:
        try:
            value, _matrix, _solved = evaluate(float(ne))
        except ValueError:
            continue
        if previous is not None and previous[1] * value <= 0.0:
            bracket = (previous[0], float(ne))
            break
        previous = (float(ne), float(value))
    if bracket is None:
        raise ValueError("quasineutral bracket failed within extended scan")

    def root_fn(log_ne: float) -> float:
        return evaluate(float(np.exp(log_ne)))[0]

    root = float(
        np.exp(
            brentq(
                root_fn,
                float(np.log(bracket[0])),
                float(np.log(bracket[1])),
                xtol=1e-12,
                rtol=1e-12,
                maxiter=200,
            )
        )
    )
    _value, matrix, solved = evaluate(root)
    charge = _charge_density(dataset, solved["population_array_m3"])
    charge_error = abs(charge - root) / max(root, 1e-300)
    return _package_solution(
        dataset,
        state_ids,
        matrix,
        solved,
        te_eV=te_eV,
        ne_m3=root,
        total_ar_m3=total_ar_m3,
        mode="quasineutral",
        charge_neutrality_relative_error=charge_error,
    )


def solve_cr_condition(
    dataset: AtomicKineticDataset,
    *,
    mode: str,
    te_eV: float,
    total_ar_m3: float,
    ne_m3: float | None = None,
) -> dict[str, Any]:
    """Unified research/CLI condition solver: fixed_ne or quasineutral."""
    if mode == "fixed_ne":
        if ne_m3 is None:
            raise ValueError("ne_m3 is required for fixed_ne mode")
        return solve_atomic_kinetic_dataset(dataset, te_eV=te_eV, ne_m3=ne_m3, total_ar_m3=total_ar_m3)
    if mode == "quasineutral":
        return solve_atomic_kinetic_dataset_quasineutral(dataset, te_eV=te_eV, total_ar_m3=total_ar_m3)
    raise ValueError(f"unsupported CR condition mode: {mode}")
