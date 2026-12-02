"""Scale declared reversible4s transfers without changing other process rates."""

import math
from dataclasses import replace
from itertools import combinations

from arspectwin.kinetics.system import RateProcess

_TYPE = "Maxwellian_4s_fine_structure_pair"
_UP = "4s-mixing-up:"
_DOWN = "4s-mixing-down:"


def scale_4s_mixing_pairs(
    processes: tuple[RateProcess, ...],
    *,
    four_s_state_ids: tuple[str, ...],
    selected_up_process_ids: tuple[str, ...],
    factor: float,
) -> tuple[RateProcess, ...]:
    """Require six complete pairs; scale both directions of each selected pair.

    Input rates already include ne. The caller validates atomic identities,
    baseline detailed balance and source provenance. Equal multipliers preserve
    each saved forward/reverse ratio, but do not certify baseline physics.
    Zero/removal experiments are intentionally outside this positive-scale API.
    """
    if (
        isinstance(factor, bool)
        or not math.isfinite(factor)
        or factor <= 0
        or len(four_s_state_ids) != 4
        or len(set(four_s_state_ids)) != 4
        or any(not state for state in four_s_state_ids)
        or len({p.process_id for p in processes}) != len(processes)
    ):
        raise ValueError(
            "four unique4s states, unique processes and positive finite factor required"
        )
    mixing = [
        p
        for p in processes
        if p.process_id.startswith((_UP, _DOWN))
        or p.process_group.startswith("electron_4s_mixing_")
        or p.process_type == _TYPE
    ]
    if len(mixing) != 12:
        raise ValueError("six complete active mixing pairs required")
    lookup = {p.process_id: p for p in mixing}
    upward = [p for p in mixing if p.process_id.startswith(_UP)]
    seen = set()
    for up in upward:
        down = lookup.get(_DOWN + up.process_id.removeprefix(_UP))
        pair = frozenset((up.from_state, up.to_state))
        if (
            not up.process_id.removeprefix(_UP)
            or down is None
            or (down.from_state, down.to_state) != (up.to_state, up.from_state)
            or up.process_group != "electron_4s_mixing_up"
            or down.process_group != "electron_4s_mixing_down"
            or up.process_type != _TYPE
            or down.process_type != _TYPE
            or up.rate_s <= 0
            or down.rate_s <= 0
            or pair in seen
        ):
            raise ValueError("unique reversed positive mixing pair with matching metadata required")
        seen.add(pair)
    expected = {frozenset(pair) for pair in combinations(four_s_state_ids, 2)}
    if len(upward) != 6 or seen != expected:
        raise ValueError("mixing pairs must cover exactly the declared four4s states")
    if (
        not selected_up_process_ids
        or len(set(selected_up_process_ids)) != len(selected_up_process_ids)
        or not set(selected_up_process_ids) <= {p.process_id for p in upward}
    ):
        raise ValueError("nonempty unique registered upward selection required")
    selected = {
        identity
        for up_id in selected_up_process_ids
        for identity in (up_id, _DOWN + up_id.removeprefix(_UP))
    }
    if factor == 1:
        return processes
    changed = []
    for p in processes:
        if p.process_id in selected:
            rate = p.rate_s * factor
            if not math.isfinite(rate) or rate <= 0:
                raise ValueError("scaled mixing rate overflow/underflow")
            changed.append(replace(p, rate_s=rate))
        else:
            changed.append(p)
    return tuple(changed)
