"""Local command-line adapter for the same scientific use cases as the workbench API."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from arspectwin.simulate.authoritative_entries import fit_synthetic_line
from arspectwin.simulate.synthetic_line_fit import LineFitRequest
from backend.diagnostics_engine import (
    LineIdentificationRequest,
    SyntheticDiagnosticStudyRequest,
)
from backend.diagnostics_engine import (
    service as diagnostics,
)
from backend.m1_simulator import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.m2_eedf_rates import M2EEDFCRRequest
from backend.m2_simulator import service as m2
from backend.virtual_lab import VirtualObserveRequest, VirtualPhysicsRequest, virtual_lab_service
from backend.virtual_sweep import WorkbenchSweepRequest, run_workbench_sweep

_Request = TypeVar("_Request", bound=BaseModel)


def _json_command(
    data: bytes, model: type[_Request], run: Callable[[_Request], BaseModel],
) -> BaseModel:
    return run(model.model_validate_json(data))


def execute(command: str, operand: Path | str) -> BaseModel:
    """Run a workbench task using typed JSON, or replay a saved run by ID."""
    if command == "replay":
        return virtual_lab_service.replay_run(str(operand))
    data = Path(operand).read_bytes()
    match command:
        case "synthesize":
            return _json_command(data, VirtualPhysicsRequest, virtual_lab_service.synthesize)
        case "observe":
            return _json_command(data, VirtualObserveRequest, virtual_lab_service.observe)
        case "eedf-populations":
            return _json_command(data, M2EEDFCRRequest, m2.solve_eedf_cr)
        case "identify-lines":
            return _json_command(data, LineIdentificationRequest, diagnostics.identify_lines)
        case "fit-line":
            return _json_command(data, LineFitRequest, fit_synthetic_line)
        case "synthetic-study":
            return _json_command(
                data, SyntheticDiagnosticStudyRequest, diagnostics.run_synthetic_study,
            )
        case "sweep":
            request = WorkbenchSweepRequest.model_validate_json(data)
            return run_workbench_sweep(virtual_lab_service, request)
        case _:
            raise ValueError(f"Unknown workbench command: {command}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=(
        "synthesize", "observe", "eedf-populations", "identify-lines", "fit-line",
        "synthetic-study", "sweep", "replay",
    ))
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
