"""Configuration and execution of a switchable reduced collisional-radiative model."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic.io import file_sha256
from arspectwin.kinetics.closure import (
    EffectiveRelaxationSnapshot,
    effective_relaxation_processes,
)
from arspectwin.kinetics.config import (
    RateCoefficientSnapshot,
    electron_impact_processes_at_condition,
)
from arspectwin.kinetics.radiative import radiative_processes
from arspectwin.kinetics.system import (
    PopulationConstraint,
    PopulationSolution,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.schemas import AtomicSnapshot, StrictModel


class CRStateRole(StrEnum):
    GROUND_RESERVOIR = "ground_reservoir"
    FOUR_S = "4s"
    FOUR_P = "4p"


class CRStateRecord(StrictModel):
    state_id: str = Field(min_length=1)
    role: CRStateRole
    atomic_level_id: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def atomic_reference_matches_role(self) -> CRStateRecord:
        if self.role is CRStateRole.GROUND_RESERVOIR and self.atomic_level_id is not None:
            raise ValueError("ground reservoir must not impersonate an atomic snapshot level")
        if self.role is not CRStateRole.GROUND_RESERVOIR and self.atomic_level_id is None:
            raise ValueError("4s/4p states require an atomic level reference")
        return self


class CRProcessControl(StrictModel):
    process_group: str = Field(min_length=1)
    enabled_by_default: bool
    required: bool = False
    description: str | None = None


class ReducedCRTopology(StrictModel):
    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    model_id: str = Field(min_length=1)
    review_status: str = Field(min_length=1)
    atomic_snapshot_id: str = Field(min_length=1)
    atomic_snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    states: tuple[CRStateRecord, ...]
    process_controls: tuple[CRProcessControl, ...]

    @model_validator(mode="after")
    def unique_complete_topology(self) -> ReducedCRTopology:
        if not self.states:
            raise ValueError("reduced CR topology requires states")
        state_ids = [state.state_id for state in self.states]
        atomic_ids = [
            state.atomic_level_id for state in self.states if state.atomic_level_id is not None
        ]
        groups = [control.process_group for control in self.process_controls]
        if len(state_ids) != len(set(state_ids)):
            raise ValueError("reduced CR state IDs must be unique")
        if len(atomic_ids) != len(set(atomic_ids)):
            raise ValueError("atomic levels may appear only once in a reduced CR topology")
        if len(groups) != len(set(groups)):
            raise ValueError("process-control groups must be unique")
        if sum(state.role is CRStateRole.GROUND_RESERVOIR for state in self.states) != 1:
            raise ValueError("reduced CR topology requires exactly one ground reservoir")
        if not self.process_controls:
            raise ValueError("reduced CR topology requires process controls")
        return self


@dataclass(frozen=True)
class LoadedReducedCRTopology:
    topology: ReducedCRTopology
    file_hash: str
    path: Path


RateTopologyBindingStatus = Literal["matched", "unbound_legacy"]


def validate_rate_snapshot_topology_binding(
    rate_snapshot: RateCoefficientSnapshot,
    topology: LoadedReducedCRTopology,
) -> RateTopologyBindingStatus:
    """Check a file-bound rate snapshot against the exact loaded topology file."""

    expected_hash = rate_snapshot.topology_file_sha256
    if expected_hash is None:
        if rate_snapshot.run_request_content_sha256 is not None:
            raise ValueError("request-bound rate snapshot lacks topology hash")
        return "unbound_legacy"
    if topology.file_hash != f"sha256:{expected_hash}":
        raise ValueError("rate snapshot topology hash does not match loaded CR topology")
    return "matched"


@dataclass(frozen=True)
class ReducedCRSimulation:
    topology_id: str
    rate_snapshot_id: str
    effective_relaxation_snapshot_id: str | None
    reduced_field_Td: float
    electron_density_m3: float
    total_argon_density_m3: float
    state_ids: tuple[str, ...]
    population_by_state: dict[str, float]
    active_process_ids: tuple[str, ...]
    disabled_process_ids: tuple[str, ...]
    solution: PopulationSolution
    rate_scale_by_process_id: tuple[tuple[str, float], ...] = ()


def load_reduced_cr_topology(path: str | Path) -> LoadedReducedCRTopology:
    """Load a topology while retaining its content identity."""

    file_path = Path(path).resolve()
    with file_path.open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("reduced CR topology must be a YAML mapping")
    return LoadedReducedCRTopology(
        topology=ReducedCRTopology.model_validate(payload),
        file_hash=file_sha256(file_path),
        path=file_path,
    )


def _validate_topology_references(
    topology: ReducedCRTopology,
    atomic_snapshot: AtomicSnapshot,
) -> None:
    if topology.atomic_snapshot_id != atomic_snapshot.snapshot_id:
        raise ValueError("reduced CR topology references a different atomic snapshot")
    levels = {level.level_id: level for level in atomic_snapshot.levels}
    for state in topology.states:
        if state.atomic_level_id is None:
            continue
        if state.state_id != state.atomic_level_id:
            raise ValueError("atomic CR state IDs must equal their stable atomic level IDs")
        level = levels.get(state.atomic_level_id)
        if level is None:
            message = f"unknown atomic level in reduced CR topology: {state.atomic_level_id}"
            raise ValueError(message)
        configuration = level.configuration or ""
        if state.role is CRStateRole.FOUR_S and ".4s" not in configuration:
            raise ValueError(f"state marked 4s has incompatible configuration: {state.state_id}")
        if state.role is CRStateRole.FOUR_P and ".4p" not in configuration:
            raise ValueError(f"state marked 4p has incompatible configuration: {state.state_id}")


def validate_reduced_cr_topology(
    topology: ReducedCRTopology,
    atomic_snapshot: AtomicSnapshot,
    atomic_snapshot_file_hash: str,
) -> None:
    """Validate stable IDs and the exact atomic-file identity bound by a topology."""

    _validate_topology_references(topology, atomic_snapshot)
    expected = f"sha256:{topology.atomic_snapshot_sha256}"
    if atomic_snapshot_file_hash != expected:
        raise ValueError("reduced CR topology atomic snapshot hash does not match")


def _controlled_processes(
    topology: ReducedCRTopology,
    processes: tuple[RateProcess, ...],
    process_overrides: dict[str, bool] | None,
) -> tuple[tuple[RateProcess, ...], tuple[RateProcess, ...]]:
    controls = {control.process_group: control for control in topology.process_controls}
    overrides = {} if process_overrides is None else process_overrides
    unknown_overrides = set(overrides) - set(controls)
    if unknown_overrides:
        raise ValueError(f"unknown process-control groups: {sorted(unknown_overrides)}")
    unknown_process_groups = {process.process_group for process in processes} - set(controls)
    if unknown_process_groups:
        raise ValueError(f"processes use undeclared groups: {sorted(unknown_process_groups)}")

    active: list[RateProcess] = []
    disabled: list[RateProcess] = []
    for process in processes:
        control = controls[process.process_group]
        enabled = overrides.get(process.process_group, control.enabled_by_default)
        (active if enabled else disabled).append(process)

    active_groups = {process.process_group for process in active}
    for control in topology.process_controls:
        enabled = overrides.get(control.process_group, control.enabled_by_default)
        if enabled and control.required and control.process_group not in active_groups:
            raise ValueError(f"required process group is empty: {control.process_group}")
    return tuple(active), tuple(disabled)


def simulate_reduced_cr(
    topology: ReducedCRTopology,
    atomic_snapshot: AtomicSnapshot,
    rate_snapshot: RateCoefficientSnapshot,
    *,
    reduced_field_Td: float,
    electron_density_m3: float,
    total_argon_density_m3: float,
    process_overrides: dict[str, bool] | None = None,
    rate_scale_by_process_id: Mapping[str, float] | None = None,
    effective_relaxation_snapshot: EffectiveRelaxationSnapshot | None = None,
    additional_processes: tuple[RateProcess, ...] = (),
) -> ReducedCRSimulation:
    """Solve a closed, density-constrained reduced CR network at one condition.

    Ionization or other open losses require an explicit source/ion closure and are rejected here;
    effective quenching or wall relaxation must target the ground reservoir explicitly.
    """

    _validate_topology_references(topology, atomic_snapshot)
    if not np.isfinite(total_argon_density_m3) or total_argon_density_m3 <= 0.0:
        raise ValueError("total argon density must be positive and finite")
    state_ids = tuple(state.state_id for state in topology.states)
    known_states = set(state_ids)
    electron_processes = electron_impact_processes_at_condition(
        rate_snapshot,
        reduced_field_Td=reduced_field_Td,
        electron_density_m3=electron_density_m3,
        rate_scale_by_process_id=rate_scale_by_process_id,
    )
    radiation = tuple(
        process
        for process in radiative_processes(atomic_snapshot)
        if process.from_state in known_states and process.to_state in known_states
    )
    effective_relaxation = (
        ()
        if effective_relaxation_snapshot is None
        else effective_relaxation_processes(effective_relaxation_snapshot, topology)
    )
    processes = (*electron_processes, *radiation, *effective_relaxation, *additional_processes)
    process_ids = [process.process_id for process in processes]
    if len(process_ids) != len(set(process_ids)):
        raise ValueError("reduced CR process IDs must be unique across all sources")
    for process in processes:
        if process.from_state not in known_states:
            raise ValueError(f"unknown reduced CR process source: {process.from_state}")
        if process.to_state is not None and process.to_state not in known_states:
            raise ValueError(f"unknown reduced CR process target: {process.to_state}")

    active, disabled = _controlled_processes(topology, processes, process_overrides)
    if any(process.to_state is None for process in active):
        raise ValueError("open loss requires an explicit source/ion closure model")
    system = assemble_rate_matrix(state_ids, active)
    solution = solve_population(
        system,
        PopulationConstraint(total_density_m3=total_argon_density_m3),
    )
    return ReducedCRSimulation(
        topology_id=topology.model_id,
        rate_snapshot_id=rate_snapshot.snapshot_id,
        effective_relaxation_snapshot_id=(
            None
            if effective_relaxation_snapshot is None
            else effective_relaxation_snapshot.snapshot_id
        ),
        reduced_field_Td=float(reduced_field_Td),
        electron_density_m3=float(electron_density_m3),
        total_argon_density_m3=float(total_argon_density_m3),
        state_ids=state_ids,
        population_by_state=dict(zip(state_ids, solution.population_m3, strict=True)),
        active_process_ids=tuple(process.process_id for process in active),
        disabled_process_ids=tuple(process.process_id for process in disabled),
        solution=solution,
        rate_scale_by_process_id=tuple(sorted((rate_scale_by_process_id or {}).items())),
    )
