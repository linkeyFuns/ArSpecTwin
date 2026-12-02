"""Absolute-density source/loss accounts for a prescribed linear neutral network."""

from dataclasses import dataclass
from math import fsum

import numpy as np
from numpy.typing import ArrayLike

from arspectwin.kinetics.system import RateProcess, assemble_rate_matrix


@dataclass(frozen=True)
class StateParticleBalance:
    state_id: str
    density_m3: float
    internal_in_m3_s: float
    internal_out_m3_s: float
    external_source_m3_s: float
    external_loss_m3_s: float
    derivative_m3_s: float


@dataclass(frozen=True)
class ParticleBalance:
    states: tuple[StateParticleBalance, ...]
    total_density_m3: float
    total_source_m3_s: float
    total_loss_m3_s: float
    total_derivative_m3_s: float
    boundary_net_m3_s: float
    accounting_error_m3_s: float
    explicit_loss_processes: int


def particle_balance(
    state_ids: tuple[str, ...],
    density_m3: ArrayLike,
    processes: tuple[RateProcess, ...],
    source_m3_s: ArrayLike | None = None,
) -> ParticleBalance:
    """Report dn/dt = M@n+S without solving or imposing normalization.

    Densities must be absolute m^-3 and sources m^-3 s^-1; process rates include
    any prescribed collider density and have units s^-1. Targets of None remove
    particles from the represented network. All other transfers cancel in its
    total particle balance. In an Ar I-only network, ionization may be a neutral
    loss, but this account does not track ions/electrons, charge or energy.

    Positive source and loss terms are kept separate even when they cancel.
    Sources may depend on externally prescribed densities; this function does
    not make nonlinear recombination or charge balance self-consistent.
    Nonstationary states are permitted and reported, not silently normalized.
    """
    system = assemble_rate_matrix(state_ids, processes, source_m3_s)
    density = np.asarray(density_m3, dtype=np.float64)
    if density.shape != (len(state_ids),) or not np.isfinite(density).all() or (density < 0).any():
        raise ValueError("matching finite nonnegative absolute densities required")
    index = {state: i for i, state in enumerate(state_ids)}
    incoming: list[list[float]] = [[] for _ in state_ids]
    outgoing: list[list[float]] = [[] for _ in state_ids]
    losses: list[list[float]] = [[] for _ in state_ids]
    for process in processes:
        j = index[process.from_state]
        with np.errstate(over="ignore", invalid="ignore"):
            flux = float(process.rate_s * density[j])
        if not np.isfinite(flux):
            raise ValueError("finite density-rate products required")
        if process.to_state is None:
            losses[j].append(flux)
        else:
            outgoing[j].append(flux)
            incoming[index[process.to_state]].append(flux)
    try:
        states = []
        for i, state in enumerate(state_ids):
            inc, out, loss = fsum(incoming[i]), fsum(outgoing[i]), fsum(losses[i])
            source = float(system.source_m3_s[i])
            derivative = fsum((inc, -out, source, -loss))
            states.append(
                StateParticleBalance(state, float(density[i]), inc, out, source, loss, derivative)
            )
        total_source = fsum(s.external_source_m3_s for s in states)
        total_loss = fsum(s.external_loss_m3_s for s in states)
        derivative = fsum(s.derivative_m3_s for s in states)
        boundary_net = total_source - total_loss
        result = ParticleBalance(
            tuple(states),
            fsum(density),
            total_source,
            total_loss,
            derivative,
            boundary_net,
            derivative - boundary_net,
            sum(p.to_state is None for p in processes),
        )
    except OverflowError as exc:
        raise ValueError("finite particle balance totals required") from exc
    totals = [
        result.total_density_m3,
        total_source,
        total_loss,
        derivative,
        boundary_net,
        result.accounting_error_m3_s,
    ]
    if not np.isfinite(totals).all():
        raise ValueError("finite particle balance totals required")
    return result
