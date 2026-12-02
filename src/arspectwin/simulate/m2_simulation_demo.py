"""Small explicit configuration and CR assembly for a standalone M2 demonstration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin.kinetics.system import PopulationConstraint, RateSystem, solve_population
from arspectwin.kinetics.temperature_population_grid import population_diagnostics
from arspectwin.schemas import StrictModel

FinitePositive = Annotated[float, Field(gt=0, strict=True, allow_inf_nan=False)]


class SimulationDemoConfig(StrictModel):
    """Physical coordinates in the saved model domain; not an experimental calibration."""

    schema_version: Literal["1.0.0"]
    temperature_eV: FinitePositive
    electron_density_m3: float = Field(ge=1e15, le=1e17, strict=True, allow_inf_nan=False)
    beta_1s4: float = Field(ge=0, le=1, strict=True, allow_inf_nan=False)
    beta_1s2: float = Field(ge=0, le=1, strict=True, allow_inf_nan=False)
    onset_policy: Literal["zero_onset", "clipped_table"]
    exposures_s: tuple[FinitePositive, ...] = Field(min_length=1, max_length=8)
    noise_seed: int = Field(ge=0, strict=True)

    @model_validator(mode="after")
    def existing_temperature_only(self) -> SimulationDemoConfig:
        if self.temperature_eV not in (1, 2, 3, 4, 5):
            raise ValueError("Te must match an existing 1/2/3/4/5 eV coefficient set")
        return self


@dataclass(frozen=True)
class DemoPopulation:
    matrix_s: NDArray[np.float64]
    population_fraction: NDArray[np.float64]
    diagnostics: dict[str, float]


def solve_demo_population(
    config: SimulationDemoConfig, state_ids: tuple[str, ...], matrices_s: NDArray[np.float64]
) -> DemoPopulation:
    """M = (ne/1e16) Me + Mr + beta4 M4 + beta2 M2; use original CR checks.

    The caller selects the source-checked Te/policy kernel. Zero beta is a
    mathematical boundary, not a solved radiation-transfer model.
    """
    parts = np.asarray(matrices_s, dtype=float)
    if parts.shape != (4, len(state_ids), len(state_ids)) or not np.isfinite(parts).all():
        raise ValueError("four finite rate-matrix parts matching the states required")
    weights = np.array([config.electron_density_m3 / 1e16, 1, config.beta_1s4, config.beta_1s2])
    matrix = np.einsum("k,kij->ij", weights, parts)
    system = RateSystem(state_ids, matrix, np.zeros(len(state_ids)))
    population = solve_population(system, PopulationConstraint(1.0)).population_m3
    diagnostics = population_diagnostics(system, population)
    return DemoPopulation(matrix, population, diagnostics)
