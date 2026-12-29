"""Shared Pydantic topology schema types for reduced CR models."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field, model_validator

from arspectwin.schemas import StrictModel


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
