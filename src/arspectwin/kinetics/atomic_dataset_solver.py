"""State-resolved solver adapter for AtomicKineticDataset (kinetics layer reuses atomic contracts)."""
# ruff: noqa: E501

from __future__ import annotations

from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)


def solve_atomic_kinetic_dataset(
    dataset: AtomicKineticDataset,
    *,
    te_eV: float,
    ne_m3: float,
    total_ar_m3: float,
) -> dict[str, Any]:
    """Solve populations using existing RateProcess/assemble_rate_matrix/solve_population."""
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    state_ids = tuple(levels.keys())
    rate_processes: list[RateProcess] = []
    for process in dataset.processes:
        if process.quantity == "effective_cr_rate":
            raise ValueError("effective CR coefficients must stay separate from state-resolved solver")
        if process.axis != "electron_temperature_eV":
            raise ValueError(f"unsupported non-thermal kinetic process: {process.process_id}")
        values_si = process.values_si()
        if len(process.grid_eV) == 1:
            base_rate = values_si[0]
        else:
            base_rate = float(np.interp(te_eV, np.asarray(process.grid_eV), np.asarray(values_si)))
        if process.kind == "recombination" and process.recombination_mechanism == "three_body":
            rate_s = base_rate * ne_m3 * ne_m3
        else:
            rate_s = base_rate * ne_m3
        rate_processes.append(
            RateProcess(
                process_id=process.process_id,
                from_state=process.from_level_id,
                to_state=process.to_level_id,
                rate_s=rate_s,
                process_group="atomic_kinetic_dataset",
                process_type=process.kind,
            )
        )
    for transition in dataset.snapshot.transitions:
        rate_processes.append(
            RateProcess(
                process_id=transition.transition_id,
                from_state=transition.upper_level_id,
                to_state=transition.lower_level_id,
                rate_s=float(transition.einstein_a_s),
                process_group="atomic_kinetic_dataset_radiative",
                process_type="radiative",
            )
        )
    system = assemble_rate_matrix(state_ids, tuple(rate_processes))
    solved = solve_population(system, PopulationConstraint(total_ar_m3))
    population = np.asarray(solved.population_m3, dtype=np.float64)
    fractions = {
        species: float(
            sum(population[i] for i, sid in enumerate(state_ids) if levels[sid].species == species)
            / total_ar_m3
        )
        for species in ("ArI", "ArII", "ArIII")
    }
    return {
        "te_eV": te_eV,
        "ne_m3": ne_m3,
        "total_ar_m3": total_ar_m3,
        "population_m3": {sid: float(population[i]) for i, sid in enumerate(state_ids)},
        "fractions": fractions,
        "relative_residual": float(solved.relative_residual),
        "rank": int(solved.rank),
        "finite_nonnegative": bool(np.all(np.isfinite(population)) and np.all(population >= 0.0)),
    }
