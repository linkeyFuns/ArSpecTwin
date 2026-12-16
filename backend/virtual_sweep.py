"""REST and batch adapters for the authoritative two-axis sweep."""

from __future__ import annotations

from hashlib import sha256
from typing import Literal

from pydantic import Field, model_validator

from arspectwin.datasets.virtual_experiment_sweep import (
    PhysicalSweepCondition,
    VirtualSweepLeakageReport,
    VirtualSweepRecord,
)
from arspectwin.instrument.virtual_twin import VirtualInstrumentConfig
from arspectwin.schemas import StrictModel
from arspectwin.simulate.authoritative_entries import run_two_axis_virtual_sweep
from arspectwin.simulate.scientific_spec import NoBoolFloat
from arspectwin.spectra.contract_v2 import SpectrumV2
from backend.m1_simulator import SimulatorInvalidRequestError
from backend.virtual_lab import (
    SWEEP_AXIS_BY_MODEL,
    SweepAxis,
    VirtualCompatibilityCheckRequest,
    VirtualLabService,
    VirtualPhysicsRequest,
)


class WorkbenchSweepRequest(StrictModel):
    physics: VirtualPhysicsRequest
    parameter: SweepAxis
    values: tuple[NoBoolFloat, ...] = Field(min_length=2, max_length=8)
    instruments: tuple[VirtualInstrumentConfig, ...] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def _validate_axes(self) -> WorkbenchSweepRequest:
        if self.physics.scientific_spec is not None or self.physics.save_artifacts:
            raise ValueError("sweeps require a preset source without single-run persistence")
        if SWEEP_AXIS_BY_MODEL.get(self.physics.species_mode) != self.parameter:
            raise ValueError("source preset does not support the requested sweep parameter")
        if len(set(self.values)) != len(self.values):
            raise ValueError("sweep parameter values must be distinct")
        if any(item.kind == "ideal_spectrum" for item in self.instruments):
            raise ValueError("instrument sweep requires a detector configuration")
        return self


class WorkbenchSweepResponse(StrictModel):
    dataset_id: str
    physical_synthesis_count: int
    instrument_config_count: int
    total_observations: int
    records: tuple[VirtualSweepRecord, ...]
    leakage_audit: VirtualSweepLeakageReport
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


def run_workbench_sweep(
    service: VirtualLabService, request: WorkbenchSweepRequest,
) -> WorkbenchSweepResponse:
    """Validate the physical axis, then reuse the common source and sweep operators."""
    base = request.physics.model_dump()
    conditions = tuple(
        PhysicalSweepCondition(
            physical_group_id=f"plasma-{index + 1:02d}", parameters={request.parameter: value},
        )
        for index, value in enumerate(request.values)
    )
    requests = {
        item.physical_group_id: VirtualPhysicsRequest.model_validate({**base, **item.parameters})
        for item in conditions
    }
    for physics in requests.values():
        for config in request.instruments:
            # Same declared science and domain policy as single-run observation.
            compatibility = service.check_compatibility(VirtualCompatibilityCheckRequest(
                physics=physics, instrument=config,
            ))
            if not compatibility.compatible:
                raise SimulatorInvalidRequestError("；".join(compatibility.rejection_reasons))

    def synthesize(item: PhysicalSweepCondition) -> SpectrumV2:
        return service.synthesize_steady_source(requests[item.physical_group_id])

    digest = sha256(request.model_dump_json().encode()).hexdigest()
    result = run_two_axis_virtual_sweep(
        dataset_id=f"workbench-{digest}", physical_conditions=conditions,
        instrument_configs=request.instruments, synthesize_physical_spectrum=synthesize,
    )
    return WorkbenchSweepResponse(
        dataset_id=result.dataset_id, physical_synthesis_count=result.physical_synthesis_count,
        instrument_config_count=result.instrument_config_count,
        total_observations=result.total_observations, records=result.records,
        leakage_audit=result.leakage_audit,
    )
