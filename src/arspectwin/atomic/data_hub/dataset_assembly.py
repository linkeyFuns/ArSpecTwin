# ruff: noqa: E501
"""Atomic Data Hub assembly layer: normalized records -> validated AtomicKineticDataset."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticLevelMetadata,
    KineticProcess,
    KineticSpecies,
    LevelMapping,
)
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, SourceRecord, Transition


@dataclass(frozen=True)
class ProcessProvenance:
    process_id: str
    source_id: str
    source_asset_id: str
    process_group: str
    grade: str
    conversion_method: str
    quality_state: str
    included: bool
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def assemble_atomic_dataset(
    *,
    snapshot_id: str,
    sources: tuple[SourceRecord, ...],
    species: tuple[KineticSpecies, ...],
    levels: tuple[AtomicLevel, ...],
    transitions: tuple[Transition, ...],
    kinetic_processes: tuple[KineticProcess, ...],
    mappings: tuple[LevelMapping, ...] = (),
    level_metadata: tuple[KineticLevelMetadata, ...] = (),
) -> AtomicKineticDataset:
    """Assemble and validate a full AtomicKineticDataset from explicit normalized records."""
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="external",
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id=snapshot_id,
            sources=sources,
            levels=levels,
            transitions=transitions,
        ),
        species=species,
        processes=kinetic_processes,
        mappings=mappings,
        level_metadata=level_metadata,
    )


def provenance_rows(provenance: tuple[ProcessProvenance, ...]) -> list[dict[str, Any]]:
    return [item.to_dict() for item in provenance]
