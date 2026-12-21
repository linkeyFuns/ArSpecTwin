"""Callable application operations shared by REST and local command-line adapters.

Every ``WorkbenchOperation`` is bound to and validated against the single authoritative
``SCIENTIFIC_TASK_REGISTRY`` at construction time so REST, CLI, and Python task metadata
cannot drift apart.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, ParamSpec, TypeVar

from pydantic import BaseModel

from arspectwin.simulate.authoritative_entries import fit_synthetic_line
from arspectwin.simulate.task_registry import SCIENTIFIC_TASK_REGISTRY
from backend.coupled_cr_workbench import CoupledCRWorkbenchService
from backend.diagnostics_engine import DiagnosticsEngineService
from backend.virtual_lab import VirtualLabService
from backend.virtual_sweep import replay_workbench_sweep, run_workbench_sweep

_Input = ParamSpec("_Input")
_Result = TypeVar("_Result", bound=BaseModel)


@dataclass(frozen=True)
class WorkbenchOperation(Generic[_Input, _Result]):
    task_id: str
    command: str
    rest_path: str
    operator: Callable[_Input, _Result]

    def __post_init__(self) -> None:
        SCIENTIFIC_TASK_REGISTRY.validate_binding(
            task_id=self.task_id,
            rest_path=self.rest_path,
            command=self.command,
        )

    def __call__(self, *args: _Input.args, **kwargs: _Input.kwargs) -> _Result:
        return self.operator(*args, **kwargs)


SPEC_SYNTHESIZE = WorkbenchOperation(
    "physical_spectrum", "synthesize-spec", "/api/scene-lab/virtual/spec/synthesize",
    VirtualLabService.synthesize_spec,
)
SYNTHESIZE = WorkbenchOperation(
    "physical_spectrum", "synthesize", "/api/scene-lab/virtual/synthesize",
    VirtualLabService.synthesize,
)
SPEC_OBSERVE = WorkbenchOperation(
    "virtual_observation", "observe-spec", "/api/scene-lab/virtual/spec/observe",
    VirtualLabService.observe_spec,
)
OBSERVE = WorkbenchOperation(
    "virtual_observation", "observe", "/api/scene-lab/virtual/observe",
    VirtualLabService.observe,
)
IDENTIFY_LINES = WorkbenchOperation(
    "line_id_and_fit", "identify-lines", "/api/diagnostics/identify-lines",
    DiagnosticsEngineService.identify_lines,
)
FIT_LINE = WorkbenchOperation(
    "line_id_and_fit", "fit-line", "/api/diagnostics/fit-line", fit_synthetic_line,
)
SYNTHETIC_STUDY = WorkbenchOperation(
    "parameter_inversion", "synthetic-study", "/api/diagnostics/synthetic-study",
    DiagnosticsEngineService.run_synthetic_study,
)
MOLECULAR_STUDY = WorkbenchOperation(
    "parameter_inversion", "molecular-study", "/api/diagnostics/molecular-study",
    DiagnosticsEngineService.run_molecular_study,
)
SPECIES_RECOVERY = WorkbenchOperation(
    "parameter_inversion", "species-recovery", "/api/diagnostics/species-recovery",
    DiagnosticsEngineService.run_species_recovery,
)
SWEEP = WorkbenchOperation(
    "batch_virtual_experiments", "sweep", "/api/scene-lab/virtual/sweep", run_workbench_sweep,
)
REPLAY = WorkbenchOperation(
    "artifact_persistence_and_replay", "replay", "/api/scene-lab/virtual/runs/{run_id}/replay",
    VirtualLabService.replay_run,
)
SWEEP_REPLAY = WorkbenchOperation(
    "artifact_persistence_and_replay", "sweep-replay",
    "/api/scene-lab/virtual/sweeps/{run_id}/replay", replay_workbench_sweep,
)
COUPLED_CR_SIMULATE = WorkbenchOperation(
    "coupled_cr_synthetic_workbench", "coupled-cr-simulate",
    "/api/scene-lab/virtual/coupled-cr/simulate", CoupledCRWorkbenchService.simulate,
)
COUPLED_CR_SCAN = WorkbenchOperation(
    "coupled_cr_synthetic_workbench", "coupled-cr-scan",
    "/api/scene-lab/virtual/coupled-cr/scan", CoupledCRWorkbenchService.scan,
)
COUPLED_CR_SENSITIVITY = WorkbenchOperation(
    "coupled_cr_synthetic_workbench", "coupled-cr-sensitivity",
    "/api/scene-lab/virtual/coupled-cr/sensitivity",
    CoupledCRWorkbenchService.sensitivity,
)
COUPLED_CR_JOINT = WorkbenchOperation(
    "coupled_cr_synthetic_workbench", "coupled-cr-joint",
    "/api/scene-lab/virtual/coupled-cr/joint", CoupledCRWorkbenchService.joint,
)
COUPLED_CR_REPLAY = WorkbenchOperation(
    "coupled_cr_synthetic_workbench", "coupled-cr-replay",
    "/api/scene-lab/virtual/coupled-cr/runs/{run_id}/replay",
    CoupledCRWorkbenchService.replay_run,
)

WORKBENCH_OPERATIONS = (
    SPEC_SYNTHESIZE,
    SYNTHESIZE,
    SPEC_OBSERVE,
    OBSERVE,
    IDENTIFY_LINES,
    FIT_LINE,
    SYNTHETIC_STUDY,
    MOLECULAR_STUDY,
    SPECIES_RECOVERY,
    SWEEP,
    REPLAY,
    SWEEP_REPLAY,
    COUPLED_CR_SIMULATE,
    COUPLED_CR_SCAN,
    COUPLED_CR_SENSITIVITY,
    COUPLED_CR_JOINT,
    COUPLED_CR_REPLAY,
)
