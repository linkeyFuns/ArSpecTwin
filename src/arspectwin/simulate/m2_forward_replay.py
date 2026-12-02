"""File-bound, synthetic-only replay of the M2 full-forward stress audit."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256, load_atomic_snapshot
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.kinetics import (
    load_rate_coefficient_snapshot,
    load_reduced_cr_topology,
    validate_rate_snapshot_topology_binding,
    validate_reduced_cr_topology,
)
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m2_forward_stress import (
    M2ForwardStressAudit,
    M2ForwardStressPolicy,
    run_m2_forward_stress_audit,
)
from arspectwin.simulate.m2_stress import load_m2_solver_stress_config


class M2ForwardReplayConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    replay_id: str = Field(min_length=1)
    validation_status: Literal["synthetic_software_test_only"]
    selected_transition_ids: tuple[str, ...] = Field(min_length=1)
    source_wavelength_min_m: float = Field(gt=0.0, allow_inf_nan=False)
    source_wavelength_max_m: float = Field(gt=0.0, allow_inf_nan=False)
    source_grid_points: int = Field(ge=3)
    line_of_sight_m: float = Field(gt=0.0, allow_inf_nan=False)
    gaussian_sigma_m: float = Field(gt=0.0, allow_inf_nan=False)
    lorentz_hwhm_m: float = Field(ge=0.0, allow_inf_nan=False)
    policy: M2ForwardStressPolicy

    @model_validator(mode="after")
    def validate_replay_contract(self) -> M2ForwardReplayConfig:
        if self.source_wavelength_max_m <= self.source_wavelength_min_m:
            raise ValueError("source wavelength maximum must exceed minimum")
        if len(set(self.selected_transition_ids)) != len(self.selected_transition_ids):
            raise ValueError("selected transition IDs must be unique")
        if self.policy.validation_status != self.validation_status:
            raise ValueError("forward stress policy must be synthetic test only")
        return self


@dataclass(frozen=True)
class LoadedM2ForwardReplayConfig:
    config: M2ForwardReplayConfig
    file_sha256: str
    path: Path


def load_m2_forward_replay_config(path: str | Path) -> LoadedM2ForwardReplayConfig:
    """Read a versioned replay configuration and bind its exact file hash."""

    resolved = Path(path).resolve()
    with resolved.open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("M2 forward replay configuration must be a YAML mapping")
    return LoadedM2ForwardReplayConfig(
        config=M2ForwardReplayConfig.model_validate(payload),
        file_sha256=file_sha256(resolved),
        path=resolved,
    )


def run_m2_forward_stress_from_files(
    replay_config_path: str | Path,
    grid_config_path: str | Path,
    atomic_snapshot_path: str | Path,
    topology_path: str | Path,
    rate_snapshot_path: str | Path,
    instrument_config_path: str | Path,
) -> M2ForwardStressAudit:
    """Replay a test-only grid without importing or embedding test fixtures."""

    return _run_m2_forward_stress_from_files(
        replay_config_path, grid_config_path, atomic_snapshot_path, topology_path,
        rate_snapshot_path, instrument_config_path, rate_scale_by_process_id=None,
    )


def _run_m2_forward_stress_from_files(
    replay_config_path: str | Path,
    grid_config_path: str | Path,
    atomic_snapshot_path: str | Path,
    topology_path: str | Path,
    rate_snapshot_path: str | Path,
    instrument_config_path: str | Path,
    *,
    rate_scale_by_process_id: Mapping[str, float] | None,
) -> M2ForwardStressAudit:
    """Private runner: scaled audits must be wrapped with their factor metadata."""

    loaded_replay = load_m2_forward_replay_config(replay_config_path)
    loaded_grid = load_m2_solver_stress_config(grid_config_path)
    if loaded_grid.config.validation_status != loaded_replay.config.validation_status:
        raise ValueError("M2 stress grid must be synthetic test only")
    loaded_atomic = load_atomic_snapshot(atomic_snapshot_path)
    loaded_topology = load_reduced_cr_topology(topology_path)
    validate_reduced_cr_topology(
        loaded_topology.topology, loaded_atomic.snapshot, loaded_atomic.file_hash
    )
    rate_file_hash = file_sha256(rate_snapshot_path)
    rate_snapshot = load_rate_coefficient_snapshot(rate_snapshot_path)
    rate_topology_binding_status = validate_rate_snapshot_topology_binding(
        rate_snapshot, loaded_topology
    )
    loaded_instrument = load_general_spectrometer_config(instrument_config_path)
    if not loaded_instrument.config.simulation_assumption_only:
        raise ValueError("M2 synthetic replay requires a simulation-only instrument")
    transition_by_id = {
        transition.transition_id: transition for transition in loaded_atomic.snapshot.transitions
    }
    missing = set(loaded_replay.config.selected_transition_ids) - set(transition_by_id)
    if missing:
        raise ValueError(
            f"selected M2 transitions are absent from atomic snapshot: {sorted(missing)}"
        )
    transitions = tuple(
        transition_by_id[transition_id]
        for transition_id in loaded_replay.config.selected_transition_ids
    )
    config = loaded_replay.config
    source_grid = np.linspace(
        config.source_wavelength_min_m,
        config.source_wavelength_max_m,
        config.source_grid_points,
    )
    audit = run_m2_forward_stress_audit(
        loaded_grid,
        policy=config.policy,
        topology=loaded_topology.topology,
        atomic_snapshot=loaded_atomic.snapshot,
        transitions=transitions,
        rate_snapshot=rate_snapshot,
        instrument=loaded_instrument.model,
        source_wavelength_m=source_grid,
        line_of_sight_m=config.line_of_sight_m,
        gaussian_sigma_m=config.gaussian_sigma_m,
        lorentz_hwhm_m=config.lorentz_hwhm_m,
        rate_scale_by_process_id=rate_scale_by_process_id,
    )
    bound_files = (
        (loaded_replay.path, loaded_replay.file_sha256),
        (loaded_grid.path, loaded_grid.file_sha256),
        (loaded_atomic.path, loaded_atomic.file_hash),
        (loaded_topology.path, loaded_topology.file_hash),
        (Path(rate_snapshot_path), rate_file_hash),
        (loaded_instrument.path, loaded_instrument.file_hash),
    )
    for path, expected_hash in bound_files:
        if file_sha256(path) != expected_hash:
            raise ValueError(f"M2 forward replay input changed during run: {path}")
    return replace(
        audit,
        replay_config_file_sha256=loaded_replay.file_sha256,
        atomic_snapshot_file_sha256=loaded_atomic.file_hash,
        topology_file_sha256=loaded_topology.file_hash,
        rate_snapshot_file_sha256=rate_file_hash,
        rate_topology_binding_status=rate_topology_binding_status,
        instrument_file_sha256=loaded_instrument.file_hash,
    )
