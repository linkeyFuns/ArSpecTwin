"""Validated population views of native forward results."""

from __future__ import annotations

from dataclasses import dataclass
from math import fsum, isclose, isfinite
from typing import Literal


@dataclass(frozen=True, kw_only=True)
class PopulationState:
    """Aligned state IDs and values within one species and model scope.

    Relative fractions describe the selected upper levels and use their column
    density as scale. A declared total describes the model's state space.
    Missing state IDs carry no population claim. An explicit optical path links
    stationary, uniform volume populations to a column along that path.
    """

    species: str
    role: Literal["emission", "kinetics", "absorption"]
    scope: Literal[
        "selected_upper_levels",
        "reduced_network",
        "truncated_snapshot",
        "truncated_snapshot_with_4s_override",
        "explicit_4s_only",
        "prescribed_partial",
    ]
    quantity: Literal["relative_fraction", "number_density_m3", "column_density_m2"]
    level_ids: tuple[str, ...]
    values: tuple[float, ...]
    selected_upper_column_density_m2: float | None = None
    model: str | None = None
    state_space_id: str | None = None
    total_number_density_m3: float | None = None
    line_of_sight_m: float | None = None

    def __post_init__(self) -> None:
        level_ids = tuple(self.level_ids)
        values = tuple(self.values)
        if not self.species.strip():
            raise ValueError("population species is required")
        if any(value is not None and not value.strip() for value in (
            self.model, self.state_space_id,
        )):
            raise ValueError("population model and state space IDs must not be blank")
        if not level_ids or len(level_ids) != len(values):
            raise ValueError("population level IDs and values must be nonempty and aligned")
        if any(not level_id.strip() for level_id in level_ids) or len(set(level_ids)) != len(
            level_ids
        ):
            raise ValueError("population level IDs must be nonblank and unique")
        if any(not isfinite(value) or value < 0.0 for value in values):
            raise ValueError("population values must be finite and nonnegative")
        if self.line_of_sight_m is not None and (
            not isfinite(self.line_of_sight_m) or self.line_of_sight_m <= 0.0
        ):
            raise ValueError("population optical path must be finite and positive")
        column = self.selected_upper_column_density_m2
        if self.quantity == "relative_fraction":
            if self.scope != "selected_upper_levels":
                raise ValueError("relative fractions describe only the selected upper levels")
            if column is None or not isfinite(column) or column < 0.0:
                raise ValueError("relative fractions require a finite nonnegative column scale")
            if not isclose(fsum(values), 1.0, rel_tol=1e-10):
                raise ValueError("selected upper fractions must sum to one")
        elif column is not None:
            raise ValueError("a selected-upper column scale is only valid for relative fractions")
        if self.total_number_density_m3 is not None:
            total = self.total_number_density_m3
            if self.quantity != "number_density_m3" or not isfinite(total) or total < 0.0:
                raise ValueError("a population total requires finite nonnegative volume density")
            represented = fsum(values)
            if self.scope == "reduced_network":
                if not isclose(represented, total, rel_tol=1e-10):
                    raise ValueError("complete reduced-network population must match its total")
            elif represented > total and not isclose(represented, total, rel_tol=1e-10):
                raise ValueError("partial population exceeds its declared total")
        object.__setattr__(self, "level_ids", level_ids)
        object.__setattr__(self, "values", values)

    def column_populations_m2(self) -> dict[str, float]:
        """Return the represented columns, assuming uniform density for a volume view."""
        if self.quantity == "relative_fraction":
            scale = self.selected_upper_column_density_m2
        elif self.quantity == "number_density_m3":
            scale = self.line_of_sight_m
        else:
            scale = 1.0
        if scale is None:
            raise ValueError("column conversion requires a declared optical path")
        columns = {level_id: value * scale for level_id, value in zip(
            self.level_ids, self.values, strict=True,
        )}
        if any(not isfinite(value) for value in columns.values()):
            raise ValueError("population column conversion exceeded the finite range")
        return columns
