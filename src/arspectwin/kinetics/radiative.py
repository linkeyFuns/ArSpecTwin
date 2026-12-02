"""Convert validated atomic transitions into spontaneous radiative rate processes."""

from __future__ import annotations

from arspectwin.kinetics.system import RateProcess
from arspectwin.schemas import AtomicSnapshot


def radiative_processes(snapshot: AtomicSnapshot) -> tuple[RateProcess, ...]:
    """Return one first-order spontaneous-emission process for every snapshot transition."""

    return tuple(
        RateProcess(
            process_id=f"radiative:{transition.transition_id}",
            from_state=transition.upper_level_id,
            to_state=transition.lower_level_id,
            rate_s=transition.einstein_a_s,
            process_group="radiative_4p_to_4s",
            process_type="spontaneous_emission",
        )
        for transition in snapshot.transitions
    )
