"""Read-only population views of native forward results."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, kw_only=True)
class PopulationState:
    """Aligned state IDs and values within one species and model scope.

    Relative fractions have a selected-upper column density as their scale.
    Number densities are in m⁻³. Missing state IDs carry no population claim.
    These views describe stationary calculations.
    """

    species: str
    role: Literal["emission", "kinetics", "absorption"]
    scope: Literal[
        "selected_upper_levels",
        "reduced_network",
        "truncated_snapshot",
        "truncated_snapshot_with_4s_override",
        "explicit_4s_only",
    ]
    quantity: Literal["relative_fraction", "number_density_m3"]
    level_ids: tuple[str, ...]
    values: tuple[float, ...]
    selected_upper_column_density_m2: float | None = None
