"""Local command-line adapter for the same scientific use cases as the workbench API."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from arspectwin.infer.molecular_recovery import N2TrotRecoveryRequest
from arspectwin.simulate.scientific_spec import ScientificSynthesisRequest
from arspectwin.simulate.synthetic_line_fit import LineFitRequest
from backend.coupled_cr_workbench import (
    CoupledCRJointRequest,
    CoupledCRScanRequest,
    CoupledCRSensitivityRequest,
    CoupledCRSimulateRequest,
    coupled_cr_service,
)
from backend.diagnostics_engine import (
    LineIdentificationRequest,
    SpeciesRecoveryRequest,
    SyntheticDiagnosticStudyRequest,
)
from backend.diagnostics_engine import (
    service as diagnostics,
)
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.virtual_lab import (
    ScientificObservationRequest,
    VirtualObserveRequest,
    VirtualPhysicsRequest,
    virtual_lab_service,
)
from backend.virtual_sweep import WorkbenchSweepRequest
from backend.workbench_operations import (
    COUPLED_CR_JOINT,
    COUPLED_CR_REPLAY,
    COUPLED_CR_SCAN,
    COUPLED_CR_SENSITIVITY,
    COUPLED_CR_SIMULATE,
    FIT_LINE,
    IDENTIFY_LINES,
    MOLECULAR_STUDY,
    OBSERVE,
    REPLAY,
    SPEC_OBSERVE,
    SPEC_SYNTHESIZE,
    SPECIES_RECOVERY,
    SWEEP,
    SWEEP_REPLAY,
    SYNTHESIZE,
    SYNTHETIC_STUDY,
)

_Request = TypeVar("_Request", bound=BaseModel)
_Service = TypeVar("_Service")


def _json_command(
    run: Callable[[_Request], BaseModel], model: type[_Request], operand: Path | str,
) -> BaseModel:
    return run(model.model_validate_json(Path(operand).read_bytes()))


def _service_command(
    run: Callable[[_Service, _Request], BaseModel],
    service: Callable[[], _Service],
    model: type[_Request],
    operand: Path | str,
) -> BaseModel:
    return _json_command(partial(run, service()), model, operand)


def _archive_command(
    run: Callable[[_Service, str], BaseModel],
    service: Callable[[], _Service],
    operand: Path | str,
) -> BaseModel:
    return run(service(), str(operand))


CLI_COMMANDS: dict[str, Callable[[Path | str], BaseModel]] = {
    SPEC_SYNTHESIZE.command: partial(
        _service_command, SPEC_SYNTHESIZE, lambda: virtual_lab_service, ScientificSynthesisRequest,
    ),
    SYNTHESIZE.command: partial(
        _service_command, SYNTHESIZE, lambda: virtual_lab_service, VirtualPhysicsRequest,
    ),
    SPEC_OBSERVE.command: partial(
        _service_command, SPEC_OBSERVE, lambda: virtual_lab_service, ScientificObservationRequest,
    ),
    OBSERVE.command: partial(
        _service_command, OBSERVE, lambda: virtual_lab_service, VirtualObserveRequest,
    ),
    IDENTIFY_LINES.command: partial(
        _service_command, IDENTIFY_LINES, lambda: diagnostics, LineIdentificationRequest,
    ),
    FIT_LINE.command: partial(_json_command, FIT_LINE, LineFitRequest),
    SYNTHETIC_STUDY.command: partial(
        _service_command, SYNTHETIC_STUDY, lambda: diagnostics, SyntheticDiagnosticStudyRequest,
    ),
    MOLECULAR_STUDY.command: partial(
        _service_command, MOLECULAR_STUDY, lambda: diagnostics, N2TrotRecoveryRequest,
    ),
    SPECIES_RECOVERY.command: partial(
        _service_command, SPECIES_RECOVERY, lambda: diagnostics, SpeciesRecoveryRequest,
    ),
    SWEEP.command: partial(
        _service_command, SWEEP, lambda: virtual_lab_service, WorkbenchSweepRequest,
    ),
    REPLAY.command: partial(_archive_command, REPLAY, lambda: virtual_lab_service),
    SWEEP_REPLAY.command: partial(_archive_command, SWEEP_REPLAY, lambda: virtual_lab_service),
    COUPLED_CR_SIMULATE.command: partial(
        _service_command, COUPLED_CR_SIMULATE, lambda: coupled_cr_service,
        CoupledCRSimulateRequest,
    ),
    COUPLED_CR_SCAN.command: partial(
        _service_command, COUPLED_CR_SCAN, lambda: coupled_cr_service,
        CoupledCRScanRequest,
    ),
    COUPLED_CR_SENSITIVITY.command: partial(
        _service_command, COUPLED_CR_SENSITIVITY, lambda: coupled_cr_service,
        CoupledCRSensitivityRequest,
    ),
    COUPLED_CR_JOINT.command: partial(
        _service_command, COUPLED_CR_JOINT, lambda: coupled_cr_service,
        CoupledCRJointRequest,
    ),
    COUPLED_CR_REPLAY.command: partial(
        _archive_command, COUPLED_CR_REPLAY, lambda: coupled_cr_service,
    ),
}


def execute(command: str, operand: Path | str) -> BaseModel:
    """Run a workbench task using typed JSON, or replay a saved run by ID."""
    handler = CLI_COMMANDS.get(command)
    if handler is None:
        raise ValueError(f"Unknown workbench command: {command}")
    return handler(operand)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=tuple(CLI_COMMANDS),
    )
    parser.add_argument("operand", help="Path to the API request JSON, or a run ID for replay.")
    args = parser.parse_args()
    try:
        response = execute(args.command, args.operand)
    except (
        OSError, ValueError, SimulatorInvalidRequestError, SimulatorNotFoundError,
        SimulatorUnavailableError,
    ) as error:
        parser.exit(1, f"Workbench task blocked: {error}\n")
    print(response.model_dump_json())


if __name__ == "__main__":
    main()
