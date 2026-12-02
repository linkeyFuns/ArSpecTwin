"""Versioned electron-impact rate-table contracts.

Raw contributor cross sections are intentionally not bundled. A snapshot records the exact
contributor, retrieval date, input hash, and Boltzmann-solver identity used to generate rates.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.kinetics.rates import RateTable, interpolate_rate_table
from arspectwin.kinetics.system import RateProcess
from arspectwin.schemas import StrictModel


class ElectronImpactProcessType(StrEnum):
    EXCITATION = "excitation"
    DEEXCITATION = "deexcitation"
    IONIZATION = "ionization"
    LOSS = "loss"


class ElectronImpactProcessRecord(StrictModel):
    process_id: str = Field(min_length=1)
    from_state: str = Field(min_length=1)
    to_state: str | None = Field(default=None, min_length=1)
    process_type: ElectronImpactProcessType
    process_group: str = Field(min_length=1)
    threshold_eV: float = Field(ge=0.0)
    rate_coefficient_m3_s: tuple[float, ...]
    cross_section_reference: str = Field(min_length=1)

    @model_validator(mode="after")
    def different_states_and_positive_rates(self) -> ElectronImpactProcessRecord:
        if self.to_state is not None and self.from_state == self.to_state:
            raise ValueError("electron-impact process states must differ")
        if self.to_state is None and self.process_type not in {
            ElectronImpactProcessType.IONIZATION,
            ElectronImpactProcessType.LOSS,
        }:
            raise ValueError("only ionization or loss processes may omit the target state")
        if not self.rate_coefficient_m3_s or any(
            not np.isfinite(rate) or rate <= 0.0 for rate in self.rate_coefficient_m3_s
        ):
            raise ValueError("rate coefficients must be positive and finite")
        return self


class RateCoefficientSnapshot(StrictModel):
    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    snapshot_id: str = Field(min_length=1)
    source_database: str = Field(min_length=1)
    contributor_database: str = Field(min_length=1)
    retrieval_date: date
    redistribution_allowed: bool
    cross_section_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    boltzmann_solver: str = Field(min_length=1)
    boltzmann_solver_version: str = Field(min_length=1)
    solver_input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    solver_output_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    run_request_content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    topology_file_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    eedf_model: str = Field(min_length=1)
    gas_temperature_K: float = Field(gt=0.0)
    gas_composition: dict[str, float]
    reduced_field_Td: tuple[float, ...]
    processes: tuple[ElectronImpactProcessRecord, ...]

    @model_validator(mode="after")
    def validate_grid_processes_and_composition(self) -> RateCoefficientSnapshot:
        field = np.asarray(self.reduced_field_Td, dtype=np.float64)
        if field.size < 2 or not np.all(np.isfinite(field)):
            raise ValueError("reduced-field grid must contain at least two finite values")
        if np.any(field <= 0.0) or np.any(np.diff(field) <= 0.0):
            raise ValueError("reduced-field grid must be positive and strictly increasing")
        if not self.gas_composition or any(
            not np.isfinite(fraction) or fraction < 0.0
            for fraction in self.gas_composition.values()
        ):
            raise ValueError("gas composition must contain finite non-negative fractions")
        if not np.isclose(sum(self.gas_composition.values()), 1.0, rtol=0.0, atol=1e-9):
            raise ValueError("gas composition fractions must sum to one")
        process_ids = [process.process_id for process in self.processes]
        if len(process_ids) != len(set(process_ids)):
            raise ValueError("electron-impact process IDs must be unique")
        for process in self.processes:
            if len(process.rate_coefficient_m3_s) != field.size:
                raise ValueError(f"rate grid length mismatch for process {process.process_id}")
        return self


def load_rate_coefficient_snapshot(path: str | Path) -> RateCoefficientSnapshot:
    """Load an already generated, rights-aware rate-coefficient snapshot."""

    file_path = Path(path).resolve()
    with file_path.open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("rate-coefficient snapshot must be a YAML mapping")
    return RateCoefficientSnapshot.model_validate(payload)


def electron_impact_processes_at_condition(
    snapshot: RateCoefficientSnapshot,
    *,
    reduced_field_Td: float,
    electron_density_m3: float,
    rate_scale_by_process_id: Mapping[str, float] | None = None,
) -> tuple[RateProcess, ...]:
    """Convert rate coefficients to first-order rates at one plasma condition."""

    if not np.isfinite(electron_density_m3) or electron_density_m3 <= 0.0:
        raise ValueError("electron density must be positive and finite")
    scales = {} if rate_scale_by_process_id is None else dict(rate_scale_by_process_id)
    unknown = set(scales) - {process.process_id for process in snapshot.processes}
    if unknown:
        raise ValueError(f"unknown rate-scale process IDs: {sorted(unknown)}")
    if any(not np.isfinite(scale) or scale <= 0.0 for scale in scales.values()):
        raise ValueError(
            "rate scales must be positive and finite; use a process switch for ablation"
        )
    field_grid = np.asarray(snapshot.reduced_field_Td, dtype=np.float64)
    result: list[RateProcess] = []
    for process in snapshot.processes:
        table = RateTable(
            reduced_field_Td=field_grid,
            rate_coefficient_m3_s=np.asarray(process.rate_coefficient_m3_s, dtype=np.float64),
            process_id=process.process_id,
            source_id=snapshot.snapshot_id,
        )
        coefficient = float(interpolate_rate_table(table, reduced_field_Td))
        result.append(
            RateProcess(
                process_id=process.process_id,
                from_state=process.from_state,
                to_state=process.to_state,
                rate_s=electron_density_m3 * coefficient * scales.get(process.process_id, 1.0),
                process_group=process.process_group,
                process_type=process.process_type.value,
            )
        )
    return tuple(result)
