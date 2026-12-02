"""Account for saved rate*donor-population fluxes, without solving rate equations."""

from dataclasses import dataclass
from math import fsum
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike

from arspectwin.kinetics.system import RateProcess


@dataclass(frozen=True)
class ProcessFlux:
    process_id: str
    from_state: str
    to_state: str | None
    process_group: str
    process_type: str
    direction: Literal["in", "out"]
    rate_s: float
    donor_population_fraction: float
    normalized_flux_s: float
    direction_share: float


@dataclass(frozen=True)
class PopulationFluxBudget:
    state_id: str
    incoming_s: float
    outgoing_s: float
    net_s: float
    relative_imbalance: float
    outgoing_rate_sum_s: float
    contributions: tuple[ProcessFlux, ...]


def population_flux_budget(
    state_ids: tuple[str, ...],
    population_fraction: ArrayLike,
    processes: tuple[RateProcess, ...],
    state_id: str,
) -> PopulationFluxBudget:
    """For each connected process i->j, flux is rate_s*f_i in s^-1 per total Ar.

    Net is incoming minus outgoing. External source vectors are excluded; explicit
    losses to None are included. The caller checks normalization and provenance.
    Missing channels are not invented. Empty directional accounts have zero shares.
    """
    pop = np.asarray(population_fraction, dtype=np.float64)
    if (
        not state_ids
        or len(set(state_ids)) != len(state_ids)
        or state_id not in state_ids
        or pop.shape != (len(state_ids),)
        or not np.isfinite(pop).all()
        or np.any(pop < 0)
        or len({p.process_id for p in processes}) != len(processes)
    ):
        raise ValueError(
            "unique states/processes and matching finite nonnegative populations required"
        )
    index = {s: i for i, s in enumerate(state_ids)}
    entries: list[tuple[RateProcess, Literal["in", "out"], float]] = []
    for p in processes:
        if p.from_state not in index or (p.to_state is not None and p.to_state not in index):
            raise ValueError("every process must reference known states or an explicit loss")
        if p.from_state != state_id and p.to_state != state_id:
            continue
        with np.errstate(over="ignore", invalid="ignore"):
            flux = float(p.rate_s * pop[index[p.from_state]])
        if not np.isfinite(flux):
            raise ValueError("finite process flux required")
        entries.append((p, "out" if p.from_state == state_id else "in", flux))
    try:
        incoming = fsum(f for _, direction, f in entries if direction == "in")
        outgoing = fsum(f for _, direction, f in entries if direction == "out")
        outgoing_rate = fsum(p.rate_s for p, direction, _ in entries if direction == "out")
    except OverflowError as error:
        raise ValueError("finite directional flux/rate totals required") from error
    rows = tuple(
        ProcessFlux(
            p.process_id,
            p.from_state,
            p.to_state,
            p.process_group,
            p.process_type,
            direction,
            p.rate_s,
            float(pop[index[p.from_state]]),
            flux,
            flux / total if (total := incoming if direction == "in" else outgoing) > 0 else 0.0,
        )
        for p, direction, flux in entries
    )
    scale = max(incoming, outgoing)
    return PopulationFluxBudget(
        state_id,
        incoming,
        outgoing,
        incoming - outgoing,
        (incoming - outgoing) / scale if scale > 0 else 0.0,
        outgoing_rate,
        rows,
    )
