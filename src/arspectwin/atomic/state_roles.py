# ruff: noqa: E501
"""Explicit state-role classification for CR research datasets.

State roles come from an explicit model manifest, never from level-id prefixes.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset


class StateRole(StrEnum):
    LOW_STATE = "low_state"
    EXPLICIT_HIGH_RYDBERG = "explicit_high_rydberg"
    HIGH_RYDBERG_SUPERLEVEL = "high_rydberg_superlevel"


def validate_state_role_lists(
    levels: Iterable[Any],
    *,
    low_state_ids: Iterable[str],
    explicit_high_state_ids: Iterable[str],
    high_superlevel_state_ids: Iterable[str],
) -> dict[str, StateRole]:
    """Validate that explicit role lists are disjoint and cover every Ar I level."""
    low = set(low_state_ids)
    explicit = set(explicit_high_state_ids)
    superlevel = set(high_superlevel_state_ids)
    if low & explicit or low & superlevel or explicit & superlevel:
        raise ValueError("state role lists must be pairwise disjoint")
    ar_i_ids = {str(level.level_id) for level in levels if str(level.species) == "ArI"}
    declared = low | explicit | superlevel
    missing = sorted(ar_i_ids - declared)
    extra = sorted(declared - ar_i_ids)
    if missing or extra:
        raise ValueError(f"state roles must cover exactly all Ar I levels; missing={missing[:5]} extra={extra[:5]}")
    roles: dict[str, StateRole] = {
        sid: StateRole.EXPLICIT_HIGH_RYDBERG for sid in explicit
    }
    roles.update({sid: StateRole.HIGH_RYDBERG_SUPERLEVEL for sid in superlevel})
    roles.update({sid: StateRole.LOW_STATE for sid in low})
    return roles


def role_map_from_manifest(dataset: AtomicKineticDataset, role_lists: Mapping[str, Any]) -> dict[str, StateRole]:
    return validate_state_role_lists(
        dataset.snapshot.levels,
        low_state_ids=role_lists.get("low_state_ids", []),
        explicit_high_state_ids=role_lists.get("explicit_high_state_ids", []),
        high_superlevel_state_ids=role_lists.get("high_superlevel_state_ids", []),
    )


def high_state_ids(roles: Mapping[str, StateRole]) -> set[str]:
    return {
        sid
        for sid, role in roles.items()
        if role in (StateRole.EXPLICIT_HIGH_RYDBERG, StateRole.HIGH_RYDBERG_SUPERLEVEL)
    }


def low_state_ids(roles: Mapping[str, StateRole]) -> set[str]:
    return {sid for sid, role in roles.items() if role is StateRole.LOW_STATE}
