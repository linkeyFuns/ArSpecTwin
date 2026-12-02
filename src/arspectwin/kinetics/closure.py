"""Provenance-bound effective 4s relaxation for the closed reduced-CR model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml
from pydantic import Field, model_validator

from arspectwin.atomic.io import file_sha256
from arspectwin.kinetics.system import RateProcess
from arspectwin.schemas import StrictModel

if TYPE_CHECKING:
    from arspectwin.kinetics.reduced import ReducedCRTopology


class EffectiveRelaxationRecord(StrictModel):
    """One aggregate first-order return from a 4s state to the ground reservoir."""

    process_id: str = Field(min_length=1)
    from_state: str = Field(min_length=1)
    to_state: str = Field(min_length=1)
    rate_s: float = Field(gt=0.0)
    mechanism: str = Field(default="effective_first_order", min_length=1)
    source_reference: str = Field(min_length=1)

    @model_validator(mode="after")
    def distinct_states(self) -> EffectiveRelaxationRecord:
        if self.from_state == self.to_state:
            raise ValueError("effective relaxation must connect distinct states")
        return self


class EffectiveRelaxationSnapshot(StrictModel):
    """Versioned external assumptions/data for aggregate 4s relaxation rates."""

    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    snapshot_id: str = Field(min_length=1)
    review_status: str = Field(min_length=1)
    source_name: str = Field(min_length=1)
    source_version: str = Field(min_length=1)
    access_date: date
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    redistribution_allowed: bool
    applicability: str = Field(min_length=1)
    rates: tuple[EffectiveRelaxationRecord, ...]

    @model_validator(mode="after")
    def unique_records(self) -> EffectiveRelaxationSnapshot:
        if not self.rates:
            raise ValueError("effective relaxation snapshot requires rates")
        process_ids = [record.process_id for record in self.rates]
        sources = [record.from_state for record in self.rates]
        if len(process_ids) != len(set(process_ids)):
            raise ValueError("effective relaxation process IDs must be unique")
        if len(sources) != len(set(sources)):
            raise ValueError("effective relaxation permits one aggregate rate per source state")
        return self


@dataclass(frozen=True)
class LoadedEffectiveRelaxationSnapshot:
    snapshot: EffectiveRelaxationSnapshot
    file_hash: str
    path: Path


def load_effective_relaxation_snapshot(path: str | Path) -> LoadedEffectiveRelaxationSnapshot:
    """Load an effective-relaxation snapshot and retain its file identity."""

    file_path = Path(path).resolve()
    with file_path.open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("effective relaxation snapshot must be a YAML mapping")
    return LoadedEffectiveRelaxationSnapshot(
        snapshot=EffectiveRelaxationSnapshot.model_validate(payload),
        file_hash=file_sha256(file_path),
        path=file_path,
    )


def validate_effective_relaxation_snapshot(
    snapshot: EffectiveRelaxationSnapshot,
    topology: ReducedCRTopology,
) -> None:
    """Require one 4s-to-ground return rate for every 4s state in the topology."""

    from arspectwin.kinetics.reduced import CRStateRole

    ground_states = [
        state.state_id for state in topology.states if state.role is CRStateRole.GROUND_RESERVOIR
    ]
    four_s_states = {
        state.state_id for state in topology.states if state.role is CRStateRole.FOUR_S
    }
    if len(ground_states) != 1:
        raise ValueError("topology must contain exactly one ground reservoir")
    ground_state = ground_states[0]
    sources = {record.from_state for record in snapshot.rates}
    if sources != four_s_states:
        missing = sorted(four_s_states - sources)
        extra = sorted(sources - four_s_states)
        raise ValueError(f"4s coverage mismatch; missing={missing}, extra={extra}")
    if any(record.to_state != ground_state for record in snapshot.rates):
        raise ValueError("every effective 4s relaxation must return to the ground reservoir")
    groups = {control.process_group for control in topology.process_controls}
    if "effective_4s_to_ground" not in groups:
        raise ValueError("topology does not declare effective_4s_to_ground control")


def effective_relaxation_processes(
    snapshot: EffectiveRelaxationSnapshot,
    topology: ReducedCRTopology,
) -> tuple[RateProcess, ...]:
    """Convert a validated relaxation snapshot to switchable CR rate processes."""

    validate_effective_relaxation_snapshot(snapshot, topology)
    return tuple(
        RateProcess(
            process_id=record.process_id,
            from_state=record.from_state,
            to_state=record.to_state,
            rate_s=record.rate_s,
            process_group="effective_4s_to_ground",
            process_type=f"effective_relaxation:{record.mechanism}",
        )
        for record in snapshot.rates
    )
