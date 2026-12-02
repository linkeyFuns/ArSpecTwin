"""Process-resolved algebraic changes of saved population balances."""

from dataclasses import dataclass
from math import fsum

import numpy as np
from numpy.typing import ArrayLike

from arspectwin.kinetics.population_flux_budget import population_flux_budget
from arspectwin.kinetics.rate_population_change import (
    RatePopulationChange,
    split_rate_population_change,
)
from arspectwin.kinetics.system import RateProcess


@dataclass(frozen=True)
class ProcessBalanceChange:
    process_id: str
    from_state: str
    to_state: str | None
    process_group: str
    process_type: str
    change: RatePopulationChange


@dataclass(frozen=True)
class StateBalanceChange:
    state_id: str
    net_before_s: float
    net_after_s: float
    delta_net_s: float
    rate_component_s: float
    population_component_s: float
    decomposition_error_s: float


@dataclass(frozen=True)
class PopulationBalanceChange:
    processes: tuple[ProcessBalanceChange, ...]
    states: tuple[StateBalanceChange, ...]


def compare_population_balances(
    state_ids: tuple[str, ...],
    population_before: ArrayLike,
    processes_before: tuple[RateProcess, ...],
    population_after: ArrayLike,
    processes_after: tuple[RateProcess, ...],
) -> PopulationBalanceChange:
    """Split each Δ(r*f) symmetrically and sum signed contributions per state.

    Units are s^-1 per total model population. Populations use the same reference
    normalization at both endpoints; normalization and provenance are the caller's
    responsibility. Explicit losses are included; external source vectors are not.
    Process IDs/topology/group/type must match, but input process order may differ.
    This is an exact endpoint accounting identity, not a causal intervention or a
    new steady-state solve. Nonstationary endpoints are allowed and reported.
    """
    if not state_ids:
        raise ValueError("nonempty state identities required")
    # Reuse the established validation, including finite fluxes and known states.
    population_flux_budget(state_ids, population_before, processes_before, state_ids[0])
    population_flux_budget(state_ids, population_after, processes_after, state_ids[0])
    before = {p.process_id: p for p in processes_before}
    after = {p.process_id: p for p in processes_after}
    if before.keys() != after.keys():
        raise ValueError("matching process identities required")
    index = {s: i for i, s in enumerate(state_ids)}
    pop0 = np.asarray(population_before, dtype=np.float64)
    pop1 = np.asarray(population_after, dtype=np.float64)
    rows = []
    for key in sorted(before):
        p, q = before[key], after[key]
        if (p.from_state, p.to_state, p.process_group, p.process_type) != (
            q.from_state,
            q.to_state,
            q.process_group,
            q.process_type,
        ):
            raise ValueError("matching process topology and classification required")
        change = split_rate_population_change(
            p.rate_s,
            float(pop0[index[p.from_state]]),
            q.rate_s,
            float(pop1[index[q.from_state]]),
        )
        rows.append(
            ProcessBalanceChange(
                key, p.from_state, p.to_state, p.process_group, p.process_type, change
            )
        )
    balances = []
    for state in state_ids:
        connected = [
            (r, 1 if r.to_state == state else -1)
            for r in rows
            if r.to_state == state or r.from_state == state
        ]
        try:
            b0 = fsum(sign * r.change.before_flux for r, sign in connected)
            b1 = fsum(sign * r.change.after_flux for r, sign in connected)
            rate = fsum(sign * r.change.rate_component for r, sign in connected)
            population = fsum(sign * r.change.population_component for r, sign in connected)
            delta = b1 - b0
            error = delta - rate - population
        except OverflowError as exc:
            raise ValueError("finite state balance totals required") from exc
        if not np.isfinite([b0, b1, rate, population, delta, error]).all():
            raise ValueError("finite state balance totals required")
        balances.append(StateBalanceChange(state, b0, b1, delta, rate, population, error))
    return PopulationBalanceChange(tuple(rows), tuple(balances))
