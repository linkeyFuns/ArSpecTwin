"""Change only two sourced resonance-ground returns; no transport solution is implied."""

from __future__ import annotations

import numpy as np

from arspectwin.kinetics.maxwellian_network import MaxwellianReferenceNetwork
from arspectwin.kinetics.resonance_4s import add_resonance_losses
from arspectwin.kinetics.system import assemble_rate_matrix
from arspectwin.schemas import AtomicSnapshot

_GROUP = "4s_resonance_ground_radiation"


def reweight_resonance_escape(
    base: MaxwellianReferenceNetwork,
    atomic: AtomicSnapshot,
    resonance: AtomicSnapshot,
    *,
    baseline_escape_factors: dict[str, float],
    escape_factors: dict[str, float],
) -> MaxwellianReferenceNetwork:
    """Verify the declared baseline beta*A, replace those processes in-place in order.

    The source-bound caller must validate raw-file identity before supplying the
    atomic snapshots. The frozen resonance assembler validates branch definitions,
    source labels, ground identity and beta range. No collision rates are changed.
    """
    if np.any(base.system.source_m3_s != 0) or not np.array_equal(
        assemble_rate_matrix(base.system.state_ids, base.active_processes).matrix_s,
        base.system.matrix_s,
    ):
        raise ValueError("base process/matrix/source identity mismatch")
    old = {p.process_id: p for p in base.active_processes if p.process_group == _GROUP}
    if len(old) != 2 or any(p.process_group == _GROUP for p in base.disabled_processes):
        raise ValueError(
            "two explicit active resonance returns required,including zero-rate records"
        )
    retained = tuple(p for p in base.active_processes if p.process_group != _GROUP)
    bare = MaxwellianReferenceNetwork(
        assemble_rate_matrix(base.system.state_ids, retained),
        retained,
        base.disabled_processes,
        base.collision_pairs,
    )
    baseline = add_resonance_losses(
        bare,
        atomic,
        resonance,
        ground_state_id=base.system.state_ids[0],
        escape_factors=baseline_escape_factors,
    )
    expected = {p.process_id: p for p in baseline.active_processes if p.process_group == _GROUP}
    if old != expected:
        raise ValueError("baseline declared escape factors do not match sourced beta*A")
    replaced = add_resonance_losses(
        bare,
        atomic,
        resonance,
        ground_state_id=base.system.state_ids[0],
        escape_factors=escape_factors,
    )
    new = {p.process_id: p for p in replaced.active_processes if p.process_group == _GROUP}
    if baseline_escape_factors == escape_factors:
        return base
    active = tuple(new.get(p.process_id, p) for p in base.active_processes)
    return MaxwellianReferenceNetwork(
        assemble_rate_matrix(base.system.state_ids, active),
        active,
        base.disabled_processes,
        base.collision_pairs,
    )
