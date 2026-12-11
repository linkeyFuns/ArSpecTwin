"""Application entry point for the existing argon forward models."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import overload

from arspectwin.simulate.broadband_forward import (
    BroadbandForwardInput,
    BroadbandForwardResult,
    calculate_broadband_forward,
)
from arspectwin.simulate.m2_forward import (
    M2ForwardInput,
    M2ForwardResult,
    calculate_m2_forward,
)
from arspectwin.simulate.population import PopulationState
from arspectwin.simulate.preview import M1SimulationPreview, build_m1_simulation_preview


@dataclass(frozen=True)
class M1ForwardInput:
    """Original hash-bound M1 preview inputs."""

    preview_config: Path
    atomic_snapshot: Path
    line_selection: Path
    instrument_config: Path


@overload
def execute_forward(inputs: M1ForwardInput) -> M1SimulationPreview: ...


@overload
def execute_forward(inputs: M2ForwardInput) -> M2ForwardResult: ...


@overload
def execute_forward(inputs: BroadbandForwardInput) -> BroadbandForwardResult: ...


def execute_forward(
    inputs: M1ForwardInput | M2ForwardInput | BroadbandForwardInput,
) -> M1SimulationPreview | M2ForwardResult | BroadbandForwardResult:
    """Execute with native model inputs and return its authoritative result."""
    if isinstance(inputs, M1ForwardInput):
        return build_m1_simulation_preview(
            inputs.preview_config,
            inputs.atomic_snapshot,
            inputs.line_selection,
            inputs.instrument_config,
        )
    if isinstance(inputs, M2ForwardInput):
        return calculate_m2_forward(inputs)
    return calculate_broadband_forward(inputs)


def population_states(
    result: M1SimulationPreview | M2ForwardResult | BroadbandForwardResult,
) -> tuple[PopulationState, ...]:
    """Describe the populations actually supplied by each native model."""
    if isinstance(result, M1SimulationPreview):
        return (
            PopulationState(
                species="Ar I",
                role="emission",
                scope="selected_upper_levels",
                quantity="relative_fraction",
                level_ids=result.intrinsic.upper_level_ids,
                values=tuple(map(float, result.intrinsic.upper_relative_population)),
                selected_upper_column_density_m2=result.config.config.total_upper_column_density_m2,
                model="m1_selected_upper_boltzmann",
                state_space_id=result.atomic.snapshot.snapshot_id,
            ),
        )
    if isinstance(result, M2ForwardResult):
        if result.population is not None:
            return (result.population,)
        return (
            PopulationState(
                species="Ar I",
                role="kinetics",
                scope="reduced_network",
                quantity="number_density_m3",
                level_ids=result.network.system.state_ids,
                values=tuple(map(float, result.solution.population_m3)),
            ),
        )
    return result.populations
