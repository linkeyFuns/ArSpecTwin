"""Auditable import boundary for externally generated BOLSIG+ rate tables.

This module does not implement or emulate BOLSIG+.  It consumes a deliberately small CSV
interchange table whose columns are stable LXCat process IDs, retains every failed row, and only
constructs a CR rate snapshot when the table is complete and valid.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import MappedGroundExcitation
from arspectwin.kinetics.config import (
    ElectronImpactProcessRecord,
    ElectronImpactProcessType,
    RateCoefficientSnapshot,
)
from arspectwin.kinetics.reduced import CRStateRole, ReducedCRTopology
from arspectwin.schemas import StrictModel


class BolsigRunMetadata(StrictModel):
    """Human-reviewed metadata for one external Boltzmann-solver run."""

    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    snapshot_id: str = Field(min_length=1)
    source_database: str = Field(min_length=1)
    contributor_database: str = Field(min_length=1)
    retrieval_date: date
    redistribution_allowed: bool
    boltzmann_solver: str = Field(min_length=1)
    boltzmann_solver_version: str = Field(min_length=1)
    eedf_model: str = Field(min_length=1)
    gas_temperature_K: float = Field(gt=0.0)
    gas_composition: dict[str, float]

    @model_validator(mode="after")
    def normalized_composition(self) -> BolsigRunMetadata:
        if not self.gas_composition or any(
            not np.isfinite(fraction) or fraction < 0.0
            for fraction in self.gas_composition.values()
        ):
            raise ValueError("gas composition must contain finite non-negative fractions")
        if not np.isclose(sum(self.gas_composition.values()), 1.0, rtol=0.0, atol=1e-9):
            raise ValueError("gas composition fractions must sum to one")
        return self


@dataclass(frozen=True)
class BolsigRateRowFailure:
    """One rejected table row retained for diagnosis and reproducibility."""

    row_number: int
    raw_values: tuple[str, ...]
    reason: str


@dataclass(frozen=True)
class ParsedBolsigRateTable:
    """Parsed successful rows plus explicit failures from the same source table."""

    reduced_field_Td: tuple[float, ...]
    rate_coefficient_m3_s_by_process: dict[str, tuple[float, ...]]
    failures: tuple[BolsigRateRowFailure, ...]


def parse_bolsig_rate_table_csv(text: str) -> ParsedBolsigRateTable:
    """Parse the ArSpecTwin BOLSIG+ interchange CSV without dropping invalid rows.

    The table is intentionally not advertised as a parser for any undocumented native BOLSIG+
    output.  Its first header must be ``reduced_field_Td``; remaining headers must be stable LXCat
    process IDs.  Rate coefficients are SI ``m3 s-1`` and must be strictly positive.
    """

    rows = csv.reader(io.StringIO(text))
    try:
        header = tuple(value.strip() for value in next(rows))
    except StopIteration as error:
        raise ValueError("rate table is empty") from error
    if len(header) < 2 or header[0] != "reduced_field_Td":
        raise ValueError("first column must be reduced_field_Td")
    process_ids = header[1:]
    if any(not process_id for process_id in process_ids):
        raise ValueError("process column names must be non-empty")
    if len(process_ids) != len(set(process_ids)):
        raise ValueError("process column names must be unique")

    field: list[float] = []
    rates: dict[str, list[float]] = {process_id: [] for process_id in process_ids}
    failures: list[BolsigRateRowFailure] = []
    for row_number, raw_row in enumerate(rows, start=2):
        values = tuple(value.strip() for value in raw_row)
        if len(values) != len(header):
            failures.append(
                BolsigRateRowFailure(row_number, values, "column count does not match header")
            )
            continue
        try:
            numeric = np.asarray([float(value) for value in values], dtype=np.float64)
        except ValueError:
            failures.append(BolsigRateRowFailure(row_number, values, "row is not numeric"))
            continue
        if not np.all(np.isfinite(numeric)):
            failures.append(BolsigRateRowFailure(row_number, values, "row is not finite"))
            continue
        if numeric[0] <= 0.0:
            failures.append(
                BolsigRateRowFailure(row_number, values, "reduced field must be positive")
            )
            continue
        if np.any(numeric[1:] <= 0.0):
            failures.append(
                BolsigRateRowFailure(row_number, values, "rate coefficients must be positive")
            )
            continue
        field.append(float(numeric[0]))
        for process_id, value in zip(process_ids, numeric[1:], strict=True):
            rates[process_id].append(float(value))

    if len(field) < 2:
        raise ValueError("rate table must contain at least two successful rows")
    if np.any(np.diff(np.asarray(field, dtype=np.float64)) <= 0.0):
        raise ValueError("successful reduced-field rows must be strictly increasing")
    return ParsedBolsigRateTable(
        reduced_field_Td=tuple(field),
        rate_coefficient_m3_s_by_process={
            process_id: tuple(values) for process_id, values in rates.items()
        },
        failures=tuple(failures),
    )


def load_bolsig_run_metadata(path: str | Path) -> BolsigRunMetadata:
    """Load strict run metadata supplied alongside an external solver result."""

    with Path(path).resolve().open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("BOLSIG+ run metadata must be a YAML mapping")
    return BolsigRunMetadata.model_validate(payload)


def build_ground_excitation_snapshot(
    parsed: ParsedBolsigRateTable,
    *,
    topology: ReducedCRTopology,
    metadata: BolsigRunMetadata,
    mapped_processes: tuple[MappedGroundExcitation, ...],
    cross_section_sha256: str,
    solver_input_sha256: str,
    solver_output_sha256: str,
    run_request_content_sha256: str | None = None,
    topology_file_sha256: str | None = None,
) -> RateCoefficientSnapshot:
    """Build a complete ground-excitation snapshot after exact mapping checks."""

    if parsed.failures:
        raise ValueError(f"rate table contains {len(parsed.failures)} failed rows")
    expected = {process.process_id for process in mapped_processes}
    actual = set(parsed.rate_coefficient_m3_s_by_process)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise ValueError(f"process columns do not match mapping; missing={missing}, extra={extra}")
    ground_state_id = next(
        state.state_id for state in topology.states if state.role is CRStateRole.GROUND_RESERVOIR
    )
    target_roles = {
        state.state_id: state.role
        for state in topology.states
        if state.role is not CRStateRole.GROUND_RESERVOIR
    }
    for process in mapped_processes:
        role = target_roles.get(process.atomic_level_id)
        if role is None:
            raise ValueError(
                f"mapped level {process.atomic_level_id} is not a target state in the CR topology"
            )
        expected_group = f"electron_ground_to_{role.value}"
        if process.process_group != expected_group:
            raise ValueError(
                f"mapped process {process.process_id} group does not match "
                f"topology role {role.value}"
            )
    processes = tuple(
        ElectronImpactProcessRecord(
            process_id=process.process_id,
            from_state=ground_state_id,
            to_state=process.atomic_level_id,
            process_type=ElectronImpactProcessType.EXCITATION,
            process_group=process.process_group,
            threshold_eV=process.threshold_eV,
            rate_coefficient_m3_s=parsed.rate_coefficient_m3_s_by_process[process.process_id],
            cross_section_reference=(
                f"{metadata.contributor_database}: {process.lxcat_target}; "
                f"stable LXCat process ID {process.process_id}"
            ),
        )
        for process in mapped_processes
    )
    return RateCoefficientSnapshot(
        **metadata.model_dump(),
        cross_section_sha256=cross_section_sha256,
        solver_input_sha256=solver_input_sha256,
        solver_output_sha256=solver_output_sha256,
        run_request_content_sha256=run_request_content_sha256,
        topology_file_sha256=topology_file_sha256,
        reduced_field_Td=parsed.reduced_field_Td,
        processes=processes,
    )


def write_rate_coefficient_snapshot_yaml(
    snapshot: RateCoefficientSnapshot, path: str | Path
) -> Path:
    """Write a validated rate snapshot as new, deterministic, human-readable YAML."""

    return _write_new_import_yaml(snapshot.model_dump(mode="json"), path, "rate snapshot")


def write_bolsig_import_failures_yaml(
    parsed: ParsedBolsigRateTable,
    path: str | Path,
    *,
    solver_output_sha256: str,
) -> Path:
    """Persist rejected rows from an import attempt instead of silently discarding them."""

    payload = {
        "schema_version": "1.0.0",
        "status": "failed",
        "solver_output_sha256": solver_output_sha256,
        "successful_rows": len(parsed.reduced_field_Td),
        "failed_rows": [
            {
                "row_number": failure.row_number,
                "raw_values": list(failure.raw_values),
                "reason": failure.reason,
            }
            for failure in parsed.failures
        ],
    }
    return _write_new_import_yaml(payload, path, "import failure report")


def _write_new_import_yaml(payload: dict[str, Any], path: str | Path, label: str) -> Path:
    """Serialize first, then create the destination exclusively to preserve prior runs."""

    output_path = Path(path).resolve()
    serialized = yaml.safe_dump(payload, sort_keys=False, allow_unicode=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output_path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(serialized)
    except FileExistsError as error:
        raise FileExistsError(f"refusing to overwrite existing {label}: {output_path}") from error
    return output_path
