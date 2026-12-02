"""Atomic-data loading and validation."""

from arspectwin.atomic.io import LoadedAtomicSnapshot, file_sha256, load_atomic_snapshot
from arspectwin.atomic.lxcat import (
    LXCatCollisionType,
    LXCatCrossSectionDataset,
    LXCatCrossSectionProcess,
    MappedGroundExcitation,
    map_ground_excitation_to_atomic_levels,
    parse_lxcat_cross_sections,
)
from arspectwin.atomic.nist import snapshot_from_nist_asd_tsv, write_atomic_snapshot_yaml
from arspectwin.atomic.selection import (
    LineSelectionConfig,
    LineSelectionEntry,
    load_line_selection,
    match_line_selection,
)

__all__ = [
    "LoadedAtomicSnapshot",
    "LXCatCollisionType",
    "LXCatCrossSectionDataset",
    "LXCatCrossSectionProcess",
    "MappedGroundExcitation",
    "LineSelectionConfig",
    "LineSelectionEntry",
    "file_sha256",
    "load_atomic_snapshot",
    "load_line_selection",
    "match_line_selection",
    "map_ground_excitation_to_atomic_levels",
    "parse_lxcat_cross_sections",
    "snapshot_from_nist_asd_tsv",
    "write_atomic_snapshot_yaml",
]
