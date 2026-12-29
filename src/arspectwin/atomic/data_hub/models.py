"""Data models for the lightweight Atomic Data Hub (research-only)."""
# ruff: noqa: E501

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

AssetLayer = Literal[
    "raw_source",
    "theory_raw",
    "normalized_candidate",
    "verified",
    "frozen_cr_dataset",
]
DataLayer = Literal["D0", "D1", "D2", "D3"]

# Orthogonal to QualityState, license_status, and redistribution_allowed (ADR-0031).
ASSET_LAYER_TO_DATA_LAYER: dict[AssetLayer, DataLayer] = {
    "raw_source": "D0",
    "theory_raw": "D0",
    "normalized_candidate": "D1",
    "verified": "D1",
    "frozen_cr_dataset": "D2",
}


def data_layer_for_asset_layer(layer: AssetLayer) -> DataLayer:
    """Map an Atomic Data Hub asset layer onto the canonical D0–D3 data architecture (ADR-0031)."""
    return ASSET_LAYER_TO_DATA_LAYER[layer]
QualityState = Literal[
    "discovered",
    "acquired",
    "parsed",
    "pending_verification",
    "research_usable",
    "rejected_conflict",
    "formal_admission",
]
DataCategory = Literal[
    "atomic_structure",
    "radiative_transition",
    "cross_section",
    "collision_strength",
    "rate_coefficient",
    "recombination",
    "effective_coefficient",
    "mixed",
    "cr_dataset",
]


@dataclass(frozen=True)
class FileIdentity:
    path: str
    role: str
    bytes: int | None
    sha256: str | None
    exists: bool
    layer: AssetLayer

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AssetRecord:
    asset_id: str
    name: str
    source: str
    version: str
    reference: str
    species: tuple[str, ...]
    charge_states: tuple[int, ...]
    category: DataCategory
    process_types: tuple[str, ...]
    applicability: dict[str, Any]
    files: tuple[FileIdentity, ...]
    upstream_ids: tuple[str, ...]
    derived_from: tuple[str, ...]
    review_status: str
    limitations: tuple[str, ...]
    license_status: str
    authorization_class: str
    redistribution_allowed: bool | str
    production_admission: bool
    quality_state: QualityState = "acquired"
    layer: AssetLayer = "raw_source"
    tags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ParsedSummary:
    asset_id: str
    adapter: str
    source_unit: str
    canonical_unit: str
    conversion_factor_to_si: float | None
    records: int
    levels: int
    transitions: int
    processes: int
    grids: dict[str, Any]
    mapping_status: str
    notes: tuple[str, ...]
    warnings: tuple[str, ...] = ()
    production_admission: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class QualityCheck:
    check: str
    passed: bool
    severity: str
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class QualityReport:
    asset_id: str
    state: QualityState
    checks: tuple[QualityCheck, ...]
    quality_grade: str
    license_status: str
    redistribution_allowed: bool | str
    production_admission: bool = False

    @property
    def passed(self) -> bool:
        return all(item.passed for item in self.checks if item.severity == "error")

    def to_dict(self) -> dict[str, Any]:
        return {
            "asset_id": self.asset_id,
            "state": self.state,
            "checks": [item.to_dict() for item in self.checks],
            "quality_grade": self.quality_grade,
            "license_status": self.license_status,
            "redistribution_allowed": self.redistribution_allowed,
            "production_admission": self.production_admission,
        }


@dataclass(frozen=True)
class GapItem:
    gap_id: str
    priority: Literal["P0", "P1", "P2"]
    area: str
    description: str
    current_status: str
    missing_or_conflict: str
    alternatives: tuple[str, ...]
    recomputation_allowed: bool
    fac_calc_type: str | None
    impact_metrics: dict[str, Any] = field(default_factory=dict)
    recommended_action: str = ""
    evidence: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class FacTaskConfig:
    task_id: str
    calc_type: Literal["structure", "excitation_ionization", "rr", "existing_import"]
    species: Literal["ar1", "ar2", "ar3"]
    configs: dict[str, str]
    lower_groups: tuple[str, ...]
    upper_groups: tuple[str, ...]
    temperatures_eV: tuple[float, ...]
    output_prefix: str
    mode: Literal["local_wsl", "existing_import", "planned"] = "local_wsl"
    existing_directory: str | None = None
    notes: tuple[str, ...] = ()
    research_only: bool = True
    user_energy_grid_eV: tuple[float, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class FacTaskResult:
    task_id: str
    config_fingerprint: str
    status: Literal["completed", "failed", "blocked", "cancelled", "imported"]
    work_directory: str
    input_script: str | None
    outputs: dict[str, FileIdentity]
    command: tuple[str, ...]
    exit_code: int | None
    message: str
    parsed: dict[str, Any] = field(default_factory=dict)
    cached_reuse: bool = False
    production_admission: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DatasetManifest:
    dataset_id: str
    dataset_version: str
    mode: Literal["strict", "research_scenario"]
    state_set: tuple[str, ...]
    process_groups: tuple[str, ...]
    source_assets: tuple[str, ...]
    frozen_assets: dict[str, str]
    missing_or_conflicts: tuple[dict[str, Any], ...]
    rationale: str
    scenario_options: dict[str, Any]
    temperature_domain_eV: tuple[float, float]
    density_domain_m3: tuple[float, float]
    ar3_boundary_scheme: str
    checksum: str
    production_admission: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
