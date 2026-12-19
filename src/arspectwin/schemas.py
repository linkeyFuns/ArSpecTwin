"""Versioned data contracts used across ArSpecTwin.

The schemas intentionally store scientific provenance next to numerical values.  They do not ship
or imply endorsement of any particular atomic-data snapshot.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    """Base model that rejects unknown fields and supports immutable validated records."""

    model_config = ConfigDict(extra="forbid", frozen=True)


def numeric_schema_bounds(field: Mapping[str, Any]) -> dict[str, int | float]:
    """Normalize a numeric field's inclusive and exclusive bounds for API clients."""
    field = next(
        (item for item in field.get("anyOf", ()) if item.get("type") in ("number", "integer")),
        field,
    )
    aliases = {
        "minimum": "ge",
        "maximum": "le",
        "exclusiveMinimum": "gt",
        "exclusiveMaximum": "lt",
    }
    limits: dict[str, int | float] = {}
    for key, alias in aliases.items():
        boundary = field.get(key, field.get(alias))
        if isinstance(boundary, int | float) and not isinstance(boundary, bool):
            limits[key] = boundary
    return limits


class WavelengthMedium(StrEnum):
    AIR = "air"
    VACUUM = "vacuum"


class WavelengthKind(StrEnum):
    OBSERVED = "observed"
    RITZ = "ritz"


class LicenseStatus(StrEnum):
    REVIEWED = "reviewed"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"


class DatasetRole(StrEnum):
    DEVELOPMENT = "development"
    VALIDATION = "validation"
    BLIND_TEST = "blind_test"


class SourceRecord(StrictModel):
    source_id: str = Field(min_length=1)
    source_version: str = Field(min_length=1)
    access_date: date
    source_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    license_status: LicenseStatus


class AtomicLevel(StrictModel):
    model_config = ConfigDict(allow_inf_nan=False)

    level_id: str = Field(min_length=1)
    species: str = Field(min_length=1)
    display_name: str = Field(min_length=1)
    energy_eV: float = Field(ge=0.0)
    degeneracy: int = Field(gt=0)
    source_id: str = Field(min_length=1)
    configuration: str | None = None
    term: str | None = None
    j_value: str | None = None


class Transition(StrictModel):
    model_config = ConfigDict(allow_inf_nan=False)

    transition_id: str = Field(min_length=1)
    upper_level_id: str = Field(min_length=1)
    lower_level_id: str = Field(min_length=1)
    wavelength_nm: float = Field(gt=0.0)
    wavelength_medium: WavelengthMedium
    wavelength_kind: WavelengthKind = WavelengthKind.OBSERVED
    observed_wavelength_nm: float | None = Field(default=None, gt=0.0)
    ritz_wavelength_nm: float | None = Field(default=None, gt=0.0)
    einstein_a_s: float = Field(gt=0.0)
    einstein_a_relative_uncertainty: float | None = Field(default=None, ge=0.0)
    einstein_a_accuracy_code: str | None = None
    relative_intensity: float | None = Field(default=None, ge=0.0)
    relative_intensity_note: str | None = None
    transition_probability_reference: str | None = None
    line_reference: str | None = None
    source_id: str = Field(min_length=1)

    @model_validator(mode="after")
    def distinct_levels(self) -> Transition:
        if self.upper_level_id == self.lower_level_id:
            raise ValueError("upper and lower level IDs must differ")
        return self


class AtomicSnapshot(StrictModel):
    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    snapshot_id: str = Field(min_length=1)
    sources: tuple[SourceRecord, ...] = Field(min_length=1)
    levels: tuple[AtomicLevel, ...] = Field(min_length=1)
    transitions: tuple[Transition, ...]

    @model_validator(mode="after")
    def validate_references(self) -> AtomicSnapshot:
        source_ids = [source.source_id for source in self.sources]
        level_ids = [level.level_id for level in self.levels]
        transition_ids = [transition.transition_id for transition in self.transitions]
        for label, values in (
            ("source", source_ids),
            ("level", level_ids),
            ("transition", transition_ids),
        ):
            if len(values) != len(set(values)):
                raise ValueError(f"duplicate {label} ID")

        known_sources = set(source_ids)
        known_levels = set(level_ids)
        levels_by_id = {level.level_id: level for level in self.levels}

        for level in self.levels:
            if level.source_id not in known_sources:
                raise ValueError(f"unknown source_id for level {level.level_id}")
        for transition in self.transitions:
            if transition.source_id not in known_sources:
                raise ValueError(f"unknown source_id for transition {transition.transition_id}")
            if transition.upper_level_id not in known_levels:
                raise ValueError(f"unknown upper level for transition {transition.transition_id}")
            if transition.lower_level_id not in known_levels:
                raise ValueError(f"unknown lower level for transition {transition.transition_id}")
            upper = levels_by_id[transition.upper_level_id]
            lower = levels_by_id[transition.lower_level_id]
            if upper.species != lower.species:
                raise ValueError(
                    f"transition levels must share species: {transition.transition_id}"
                )
            if upper.energy_eV <= lower.energy_eV:
                message = f"upper level energy must exceed lower for {transition.transition_id}"
                raise ValueError(message)
        return self


class ExperimentRecord(StrictModel):
    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    experiment_id: str = Field(min_length=1)
    condition_id: str = Field(min_length=1)
    replicate_id: str = Field(min_length=1)
    acquired_at: datetime
    calibration_id: str = Field(min_length=1)
    raw_file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    dataset_role: DatasetRole
    pressure_Pa: float = Field(gt=0.0)
    exposure_s: float = Field(gt=0.0)
    saturated: bool = False
    quality_flags: tuple[str, ...] = ()


class ResultIdentity(StrictModel):
    software_version: str = Field(min_length=1)
    git_commit: str = Field(min_length=7)
    model_version: str = Field(min_length=1)
    data_snapshot: str = Field(min_length=1)
    calibration_id: str = Field(min_length=1)
    config_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    random_seed: int | None = None
    created_at: datetime
    runtime_environment: dict[str, str]
