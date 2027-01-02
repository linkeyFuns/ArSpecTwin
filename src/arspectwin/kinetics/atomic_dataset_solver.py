"""State-resolved solver adapter for AtomicKineticDataset (kinetics layer reuses atomic contracts)."""
# ruff: noqa: E501

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

import numpy as np
from scipy.optimize import brentq

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.continuous_temperature import (
    TemperatureEvaluationPolicy,
    evaluate_dataset_processes,
)
from arspectwin.kinetics.rate_evaluation import evaluate_radiative_rate
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    RateSystem,
    assemble_rate_matrix,
    solve_population,
)


def require_solution_acceptance(
    acceptance: Mapping[str, object], *, mode: Literal["fixed_ne", "quasineutral", "specified_state"],
) -> None:
    """Require explicit results for every applicable steady-state check."""
    required = (
        "full_matrix_residual_ok",
        "nonnegative_ok",
        "particle_number_conservation_ok",
        "charge_neutrality_ok",
    )
    failed = []
    for name in required:
        if name not in acceptance:
            failed.append(f"{name} (missing)")
        elif acceptance[name] is not True and not (
            name == "charge_neutrality_ok"
            and mode in ("fixed_ne", "specified_state")
            and acceptance[name] is None
        ):
            failed.append(name)
    failed.extend(name for name, value in acceptance.items() if name not in required and value is False)
    if failed:
        raise ValueError(f"CR numerical solution failed validation: {', '.join(failed)}")


def _dataset_component_matrices(
    dataset: AtomicKineticDataset,
    te_eV: float,
    *,
    temperature_policy: TemperatureEvaluationPolicy = "frozen_default",
) -> tuple[tuple[str, ...], dict[str, np.ndarray]]:
    state_ids, matrices, _diag, _evals = _dataset_component_matrices_with_diagnostics(
        dataset, te_eV, temperature_policy=temperature_policy,
    )
    return state_ids, matrices


def _assemble_radiative_matrix(
    dataset: AtomicKineticDataset,
    state_ids: tuple[str, ...],
    escape_factors: Mapping[str, float] | None = None,
) -> np.ndarray:
    items: list[RateProcess] = []
    for transition in dataset.snapshot.transitions:
        evaluation = evaluate_radiative_rate(transition)
        rate_s = evaluation.coefficient_si
        if escape_factors is not None and transition.transition_id in escape_factors:
            factor = float(escape_factors[transition.transition_id])
            if not np.isfinite(factor) or not 0.0 < factor <= 1.0:
                raise ValueError(
                    f"escape factor for {transition.transition_id} must be in (0, 1]: {factor}"
                )
            rate_s *= factor
        items.append(
            RateProcess(
                process_id=transition.transition_id,
                from_state=transition.upper_level_id,
                to_state=transition.lower_level_id,
                rate_s=rate_s,
                process_group="atomic_kinetic_dataset_radiative",
                process_type="radiative",
            )
        )
    if not items:
        return np.zeros((len(state_ids), len(state_ids)), dtype=np.float64)
    return assemble_rate_matrix(state_ids, tuple(items)).matrix_s


def _dataset_component_matrices_with_diagnostics(
    dataset: AtomicKineticDataset,
    te_eV: float,
    *,
    temperature_policy: TemperatureEvaluationPolicy = "frozen_default",
    include_radiative: bool = True,
) -> tuple[tuple[str, ...], dict[str, np.ndarray], dict[str, Any], list[Any]]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    state_ids = tuple(levels.keys())
    buckets: dict[str, list[RateProcess]] = {"s-1": [], "m3/s": [], "m6/s": []}
    evaluations, eval_diagnostics = evaluate_dataset_processes(
        dataset, te_eV, policy=temperature_policy,
    )
    for process, evaluation in zip(dataset.processes, evaluations, strict=True):
        unit = evaluation.canonical_unit
        if unit not in buckets:
            raise ValueError(f"unsupported canonical kinetic rate unit: {unit}")
        buckets[unit].append(
            RateProcess(
                process_id=process.process_id,
                from_state=process.from_level_id,
                to_state=process.to_level_id,
                rate_s=evaluation.coefficient_si,
                process_group="atomic_kinetic_dataset",
                process_type=process.kind,
            )
        )
    zero = np.zeros((len(state_ids), len(state_ids)), dtype=np.float64)
    matrices = {
        unit: assemble_rate_matrix(state_ids, tuple(items)).matrix_s if items else zero.copy()
        for unit, items in buckets.items()
    }
    if include_radiative and dataset.snapshot.transitions:
        matrices["s-1"] = matrices["s-1"] + _assemble_radiative_matrix(dataset, state_ids)
    return state_ids, matrices, eval_diagnostics, evaluations


def _dataset_matrix(components: dict[str, np.ndarray], ne_m3: float) -> np.ndarray:
    return (
        components["s-1"]
        + float(ne_m3) * components["m3/s"]
        + float(ne_m3) * float(ne_m3) * components["m6/s"]
    )


def _matrix_residual_diagnostics(matrix: np.ndarray, population: np.ndarray) -> dict[str, Any]:
    residual = matrix @ population
    max_abs = float(np.max(np.abs(residual))) if residual.size else 0.0
    l2 = float(np.linalg.norm(residual))
    matrix_scale = max(float(np.max(np.abs(matrix))) if matrix.size else 0.0, 1e-300)
    population_scale = max(float(np.max(np.abs(population))) if population.size else 0.0, 1e-300)
    return {
        "residual": residual,
        "full_matrix_max_abs_residual_m-3_s-1": max_abs,
        "full_matrix_l2_residual_m-3_s-1": l2,
        "full_matrix_normalized_residual": max_abs / (matrix_scale * population_scale),
    }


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
    diagnostics = _matrix_residual_diagnostics(matrix, population)
    return {
        "population_array_m3": population,
        "relative_residual": float(diagnostics["full_matrix_normalized_residual"]),
        "solver_reported_relative_residual": float(solved.relative_residual),
        "full_matrix_max_abs_residual_m-3_s-1": float(diagnostics["full_matrix_max_abs_residual_m-3_s-1"]),
        "full_matrix_l2_residual_m-3_s-1": float(diagnostics["full_matrix_l2_residual_m-3_s-1"]),
        "rank": int(solved.rank),
        "condition_number": float(solved.condition_number),
        "finite_nonnegative": bool(np.all(np.isfinite(population)) and np.all(population >= 0.0)),
        "solver_path": "population_constraint_qr",
        "constraint_row_replaced": True,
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
        population = np.maximum(population, 0.0)
        diagnostics = _matrix_residual_diagnostics(matrix, population)
        normalized = float(diagnostics["full_matrix_normalized_residual"])
        if normalized > 1e-8:
            last_error = f"full-matrix residual too large for dropped_row={dropped}: {normalized:.3e}"
            continue
        scaled = constrained / scale[:, np.newaxis]
        return {
            "population_array_m3": np.asarray(population, dtype=np.float64),
            "relative_residual": normalized,
            "full_matrix_max_abs_residual_m-3_s-1": float(diagnostics["full_matrix_max_abs_residual_m-3_s-1"]),
            "full_matrix_l2_residual_m-3_s-1": float(diagnostics["full_matrix_l2_residual_m-3_s-1"]),
            "dropped_row_residual_m-3_s-1": float(abs((matrix @ population)[dropped])),
            "rank": n,
            "condition_number": float(np.linalg.cond(scaled)),
            "finite_nonnegative": bool(np.all(population >= 0.0)),
            "solver_path": "direct_constrained_row_fallback",
            "constraint_row_replaced": True,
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
    diagnostics = _matrix_residual_diagnostics(matrix, population)
    total_error = abs(float(population.sum()) - total_ar_m3) / total_ar_m3
    normalized_residual = float(diagnostics["full_matrix_normalized_residual"])
    residual_ok = normalized_residual <= 1e-8
    nonnegative_ok = bool(solved["finite_nonnegative"])
    total_ok = total_error <= 1e-10
    charge_ok = (
        None
        if charge_neutrality_relative_error is None
        else charge_neutrality_relative_error <= 1e-6
    )
    return {
        "mode": mode,
        "te_eV": te_eV,
        "ne_m3": ne_m3,
        "total_ar_m3": total_ar_m3,
        "population_m3": {sid: float(population[i]) for i, sid in enumerate(state_ids)},
        "population_array_m3": population,
        "fractions": fractions,
        "relative_residual": float(solved["relative_residual"]),
        "solver_reported_relative_residual": solved.get("solver_reported_relative_residual"),
        "full_matrix_max_abs_residual_m-3_s-1": float(diagnostics["full_matrix_max_abs_residual_m-3_s-1"]),
        "full_matrix_l2_residual_m-3_s-1": float(diagnostics["full_matrix_l2_residual_m-3_s-1"]),
        "full_matrix_normalized_residual": normalized_residual,
        "dropped_row": solved.get("dropped_row"),
        "dropped_row_residual_m-3_s-1": solved.get("dropped_row_residual_m-3_s-1"),
        "constraint_row_replaced": bool(solved.get("constraint_row_replaced", False)),
        "rank": int(solved["rank"]),
        "condition_number": solved.get("condition_number"),
        "finite_nonnegative": nonnegative_ok,
        "total_density_relative_error": total_error,
        "charge_neutrality_relative_error": charge_neutrality_relative_error,
        "matrix": matrix,
        "state_ids": state_ids,
        "solver_path": str(solved.get("solver_path", "unknown")),
        "solution_acceptance": {
            "full_matrix_residual_ok": residual_ok,
            "nonnegative_ok": nonnegative_ok,
            "particle_number_conservation_ok": total_ok,
            "charge_neutrality_ok": charge_ok,
        },
    }


def solve_atomic_kinetic_dataset(
    dataset: AtomicKineticDataset,
    *,
    te_eV: float,
    ne_m3: float,
    total_ar_m3: float,
    temperature_policy: TemperatureEvaluationPolicy = "frozen_default",
) -> dict[str, Any]:
    """Solve populations using existing RateProcess/assemble_rate_matrix/solve_population."""
    state_ids, components, eval_diagnostics, evaluations = _dataset_component_matrices_with_diagnostics(
        dataset, te_eV, temperature_policy=temperature_policy,
    )
    matrix = _dataset_matrix(components, ne_m3)
    solved = _solve_condition_matrix(matrix, state_ids, total_ar_m3)
    packaged = _package_solution(
        dataset, state_ids, matrix, solved, te_eV=te_eV, ne_m3=ne_m3, total_ar_m3=total_ar_m3, mode="fixed_ne", charge_neutrality_relative_error=None
    )
    packaged["temperature_evaluation_diagnostics"] = eval_diagnostics
    packaged["rate_evaluations"] = evaluations
    return packaged


def solve_atomic_kinetic_dataset_quasineutral(
    dataset: AtomicKineticDataset,
    *,
    te_eV: float,
    total_ar_m3: float,
    log_scan_points: int = 240,
    temperature_policy: TemperatureEvaluationPolicy = "frozen_default",
) -> dict[str, Any]:
    """Solve quasi-neutral steady state with extended log scan and constrained-row fallback."""
    state_ids, components, eval_diagnostics, evaluations = _dataset_component_matrices_with_diagnostics(
        dataset, te_eV, temperature_policy=temperature_policy,
    )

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
    packaged = _package_solution(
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
    packaged["temperature_evaluation_diagnostics"] = eval_diagnostics
    packaged["rate_evaluations"] = evaluations
    return packaged


def solve_cr_condition(
    dataset: AtomicKineticDataset,
    *,
    mode: str,
    te_eV: float,
    total_ar_m3: float,
    ne_m3: float | None = None,
    temperature_policy: TemperatureEvaluationPolicy = "frozen_default",
) -> dict[str, Any]:
    """Unified research/CLI condition solver: fixed_ne or quasineutral."""
    if mode == "fixed_ne":
        if ne_m3 is None:
            raise ValueError("ne_m3 is required for fixed_ne mode")
        return solve_atomic_kinetic_dataset(
            dataset, te_eV=te_eV, ne_m3=ne_m3, total_ar_m3=total_ar_m3,
            temperature_policy=temperature_policy,
        )
    if mode == "quasineutral":
        return solve_atomic_kinetic_dataset_quasineutral(
            dataset, te_eV=te_eV, total_ar_m3=total_ar_m3,
            temperature_policy=temperature_policy,
        )
    raise ValueError(f"unsupported CR condition mode: {mode}")
