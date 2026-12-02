"""Failure-retaining numerical stress audit for a reduced-CR M2 solver."""

from __future__ import annotations

import json
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.kinetics import (
    RateCoefficientSnapshot,
    ReducedCRTopology,
    simulate_reduced_cr,
)
from arspectwin.schemas import AtomicSnapshot, StrictModel

StressRecordStatus = Literal["success", "qc_failed", "model_failed"]
StressAuditStatus = Literal["passed", "failed"]


class M2StressVariantConfig(StrictModel):
    variant_id: str = Field(min_length=1)
    process_overrides: dict[str, bool] = Field(default_factory=dict)
    expected_disabled_process_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_expected_ids(self) -> M2StressVariantConfig:
        if len(set(self.expected_disabled_process_ids)) != len(
            self.expected_disabled_process_ids
        ):
            raise ValueError("expected disabled process IDs must be unique")
        if any(not value for value in self.expected_disabled_process_ids):
            raise ValueError("expected disabled process IDs must be non-empty")
        return self


class M2SolverStressConfig(StrictModel):
    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    audit_id: str = Field(min_length=1)
    validation_status: Literal["synthetic_software_test_only"]
    reduced_field_Td: tuple[float, ...] = Field(min_length=1)
    electron_density_m3: tuple[float, ...] = Field(min_length=1)
    total_argon_density_m3: tuple[float, ...] = Field(min_length=1)
    tracked_state_id: str = Field(min_length=1)
    maximum_relative_residual: float = Field(ge=0.0)
    maximum_density_relative_error: float = Field(ge=0.0)
    maximum_condition_number: float = Field(gt=0.0)
    variants: tuple[M2StressVariantConfig, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_stress_domain(self) -> M2SolverStressConfig:
        coordinates = (
            ("reduced field", self.reduced_field_Td),
            ("electron density", self.electron_density_m3),
            ("argon density", self.total_argon_density_m3),
        )
        for label, values in coordinates:
            array = np.asarray(values, dtype=np.float64)
            if not np.all(np.isfinite(array)) or np.any(array <= 0.0):
                raise ValueError(f"{label} stress coordinates must be positive and finite")
            if np.unique(array).size != array.size:
                raise ValueError(f"{label} stress coordinates must be unique")
        variant_ids = [variant.variant_id for variant in self.variants]
        if len(set(variant_ids)) != len(variant_ids):
            raise ValueError("M2 stress variant IDs must be unique")
        thresholds = (
            self.maximum_relative_residual,
            self.maximum_density_relative_error,
            self.maximum_condition_number,
        )
        if not all(np.isfinite(value) for value in thresholds):
            raise ValueError("M2 stress thresholds must be finite")
        return self


@dataclass(frozen=True)
class LoadedM2SolverStressConfig:
    config: M2SolverStressConfig
    path: Path
    file_sha256: str


@dataclass(frozen=True)
class M2SolverStressRecord:
    attempt_index: int
    variant_id: str
    reduced_field_Td: float
    electron_density_m3: float
    total_argon_density_m3: float
    status: StressRecordStatus
    reason_code: str | None
    error_message: str | None
    minimum_population_m3: float | None
    relative_density_error: float | None
    relative_steady_state_residual: float | None
    condition_number: float | None
    solved_rank: int | None
    tracked_state_population_fraction: float | None
    active_process_ids: tuple[str, ...]
    disabled_process_ids: tuple[str, ...]

    def manifest_record(self) -> dict[str, object]:
        return {
            "attempt_index": self.attempt_index,
            "variant_id": self.variant_id,
            "reduced_field_Td": self.reduced_field_Td,
            "electron_density_m3": self.electron_density_m3,
            "total_argon_density_m3": self.total_argon_density_m3,
            "status": self.status,
            "reason_code": self.reason_code,
            "error_message": self.error_message,
            "minimum_population_m3": self.minimum_population_m3,
            "relative_density_error": self.relative_density_error,
            "relative_steady_state_residual": self.relative_steady_state_residual,
            "condition_number": self.condition_number,
            "solved_rank": self.solved_rank,
            "tracked_state_population_fraction": self.tracked_state_population_fraction,
            "active_process_ids": list(self.active_process_ids),
            "disabled_process_ids": list(self.disabled_process_ids),
        }


@dataclass(frozen=True)
class M2SolverStressAudit:
    audit_id: str
    validation_status: str
    config_file_sha256: str | None
    topology_id: str
    atomic_snapshot_id: str
    rate_snapshot_id: str
    status: StressAuditStatus
    records: tuple[M2SolverStressRecord, ...]

    def manifest_record(self) -> dict[str, object]:
        counts = {
            status: sum(record.status == status for record in self.records)
            for status in ("success", "qc_failed", "model_failed")
        }
        return {
            "schema_version": "1.0.0",
            "audit_id": self.audit_id,
            "validation_status": self.validation_status,
            "config_file_sha256": self.config_file_sha256,
            "topology_id": self.topology_id,
            "atomic_snapshot_id": self.atomic_snapshot_id,
            "rate_snapshot_id": self.rate_snapshot_id,
            "status": self.status,
            "status_counts": counts,
            "records": [record.manifest_record() for record in self.records],
        }


def load_m2_solver_stress_config(path: str | Path) -> LoadedM2SolverStressConfig:
    config_path = Path(path).resolve()
    with config_path.open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("M2 solver stress configuration must be a YAML mapping")
    return LoadedM2SolverStressConfig(
        config=M2SolverStressConfig.model_validate(payload),
        path=config_path,
        file_sha256=file_sha256(config_path),
    )


def run_m2_solver_stress_audit(
    config_or_loaded: M2SolverStressConfig | LoadedM2SolverStressConfig,
    *,
    topology: ReducedCRTopology,
    atomic_snapshot: AtomicSnapshot,
    rate_snapshot: RateCoefficientSnapshot,
) -> M2SolverStressAudit:
    """Run every synthetic stress point and retain success, QC failure, or model failure."""

    if isinstance(config_or_loaded, LoadedM2SolverStressConfig):
        config = config_or_loaded.config
        config_hash: str | None = config_or_loaded.file_sha256
    else:
        config = config_or_loaded
        config_hash = None
    state_ids = {state.state_id for state in topology.states}
    if config.tracked_state_id not in state_ids:
        raise ValueError("tracked M2 stress state is absent from the topology")

    records: list[M2SolverStressRecord] = []
    attempts = product(
        config.reduced_field_Td,
        config.electron_density_m3,
        config.total_argon_density_m3,
        config.variants,
    )
    for attempt_index, (field, electron_density, argon_density, variant) in enumerate(attempts):
        try:
            result = simulate_reduced_cr(
                topology,
                atomic_snapshot,
                rate_snapshot,
                reduced_field_Td=field,
                electron_density_m3=electron_density,
                total_argon_density_m3=argon_density,
                process_overrides=dict(variant.process_overrides),
            )
            population = result.solution.population_m3
            minimum = float(np.min(population))
            density_error = abs(float(np.sum(population)) - argon_density) / argon_density
            residual = result.solution.relative_residual
            condition = result.solution.condition_number
            rank = result.solution.rank
            tracked_fraction = result.population_by_state[config.tracked_state_id] / argon_density
            reasons: list[str] = []
            if minimum < 0.0:
                reasons.append("negative_population")
            if density_error > config.maximum_density_relative_error:
                reasons.append("density_conservation_error")
            if residual > config.maximum_relative_residual:
                reasons.append("steady_state_residual_exceeded")
            if not np.isfinite(condition) or condition > config.maximum_condition_number:
                reasons.append("condition_number_exceeded")
            if rank != len(result.state_ids):
                reasons.append("solved_rank_mismatch")
            if not set(variant.expected_disabled_process_ids).issubset(
                result.disabled_process_ids
            ):
                reasons.append("process_ablation_mismatch")
            records.append(M2SolverStressRecord(
                attempt_index=attempt_index,
                variant_id=variant.variant_id,
                reduced_field_Td=float(field),
                electron_density_m3=float(electron_density),
                total_argon_density_m3=float(argon_density),
                status="success" if not reasons else "qc_failed",
                reason_code=None if not reasons else reasons[0],
                error_message=None,
                minimum_population_m3=minimum,
                relative_density_error=float(density_error),
                relative_steady_state_residual=float(residual),
                condition_number=float(condition),
                solved_rank=int(rank),
                tracked_state_population_fraction=float(tracked_fraction),
                active_process_ids=result.active_process_ids,
                disabled_process_ids=result.disabled_process_ids,
            ))
        except Exception as error:  # noqa: BLE001 - retain every failed condition.
            records.append(M2SolverStressRecord(
                attempt_index=attempt_index,
                variant_id=variant.variant_id,
                reduced_field_Td=float(field),
                electron_density_m3=float(electron_density),
                total_argon_density_m3=float(argon_density),
                status="model_failed",
                reason_code="simulation_error",
                error_message=f"{type(error).__name__}: {error}",
                minimum_population_m3=None,
                relative_density_error=None,
                relative_steady_state_residual=None,
                condition_number=None,
                solved_rank=None,
                tracked_state_population_fraction=None,
                active_process_ids=(),
                disabled_process_ids=(),
            ))
    status: StressAuditStatus = (
        "passed" if all(record.status == "success" for record in records) else "failed"
    )
    return M2SolverStressAudit(
        audit_id=config.audit_id,
        validation_status=config.validation_status,
        config_file_sha256=config_hash,
        topology_id=topology.model_id,
        atomic_snapshot_id=atomic_snapshot.snapshot_id,
        rate_snapshot_id=rate_snapshot.snapshot_id,
        status=status,
        records=tuple(records),
    )


def write_m2_solver_stress_audit(
    audit: M2SolverStressAudit,
    output_path: str | Path,
) -> Path:
    """Write all stress attempts to a new JSON report without overwriting prior evidence."""

    path = Path(output_path).resolve()
    if path.exists():
        raise FileExistsError(f"refusing to overwrite M2 solver stress audit: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(audit.manifest_record(), indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return path
