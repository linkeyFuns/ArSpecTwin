"""Normalized atomic-data record models shared by hub adapters (no kinetics dependency)."""
# ruff: noqa: E501

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .models import AssetRecord, ParsedSummary


def asset_file_paths(root: Path, asset: AssetRecord) -> list[Path]:
    paths: list[Path] = []
    for item in asset.files:
        path = root / item.path
        if path.is_file():
            paths.append(path)
    return paths


@dataclass(frozen=True)
class AtomicLevelData:
    source_id: str
    level_id: str
    species: str
    charge: int
    energy_eV: float | None
    degeneracy: int | None
    configuration: str
    term: str
    j_value: str
    mapping_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RadiativeTransitionData:
    source_id: str
    transition_id: str
    upper_level_id: str
    lower_level_id: str
    wavelength_nm: float | None
    wavelength_medium: str
    einstein_a_s: float | None
    mapping_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CrossSectionData:
    source_id: str
    process_id: str
    species: str
    charge: int
    process: str
    target: str
    threshold_eV: float | None
    energy_grid_eV: tuple[float, ...]
    cross_section_m2: tuple[float, ...]
    source_unit: str
    canonical_unit: str
    conversion_factor_to_si: float
    mapping_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CollisionStrengthData:
    source_id: str
    transition_id: str
    lower_level_index: int
    upper_level_index: int
    lower_state_hint: str
    upper_state_hint: str
    einstein_a_s: float | None
    temperature_grid_K: tuple[float, ...]
    effective_collision_strengths: tuple[float, ...]
    source_unit: str
    canonical_unit: str
    mapping_status: str
    born_bethe_limit: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RateCoefficientData:
    source_id: str
    process_id: str
    species: str
    initial_charge: int
    final_charge: int
    process: str
    mechanism: str
    selection: int
    temperature_grid_eV: tuple[float, ...]
    rate_coefficients_cm3_s: tuple[float, ...]
    source_unit: str
    canonical_unit: str
    conversion_factor_to_si: float
    mapping_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RecombinationData:
    source_id: str
    process_id: str
    species: str
    from_level: str
    to_level: str
    mechanism: str
    energy_grid_eV: tuple[float, ...]
    quantity: str
    values: tuple[float, ...]
    source_unit: str
    canonical_unit: str
    conversion_factor_to_si: float
    mapping_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EffectiveCoefficientData:
    source_id: str
    block_id: str
    stage: int
    process: str
    log10_density_cm3: tuple[float, ...]
    log10_temperature_eV: tuple[float, ...]
    log10_coefficients_cm3_s: tuple[tuple[float, ...], ...]
    source_unit: str
    canonical_unit: str
    mapping_status: str
    effective_only: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class NormalizedBundle:
    summary: ParsedSummary
    levels: tuple[AtomicLevelData, ...] = ()
    transitions: tuple[RadiativeTransitionData, ...] = ()
    cross_sections: tuple[CrossSectionData, ...] = ()
    collision_strengths: tuple[CollisionStrengthData, ...] = ()
    rate_coefficients: tuple[RateCoefficientData, ...] = ()
    recombinations: tuple[RecombinationData, ...] = ()
    effective_coefficients: tuple[EffectiveCoefficientData, ...] = ()

    def records(self) -> tuple[dict[str, Any], ...]:
        items: list[dict[str, Any]] = []
        for group in (
            self.levels,
            self.transitions,
            self.cross_sections,
            self.collision_strengths,
            self.rate_coefficients,
            self.recombinations,
            self.effective_coefficients,
        ):
            items.extend(item.to_dict() for item in group)
        return tuple(items)
