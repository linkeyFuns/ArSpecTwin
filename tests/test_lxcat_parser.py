from __future__ import annotations

from datetime import date

import pytest

from arspectwin.atomic.lxcat import (
    LXCatCollisionType,
    map_ground_excitation_to_atomic_levels,
    parse_lxcat_cross_sections,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
)

SYNTHETIC_LXCAT = """\
LXCat, www.lxcat.net
Generated on 11 Sep 2026. All rights reserved.
DATABASE:         synthetic test database
EXCITATION
Ar -> Ar(test.4s)
 1.000000e+0
PROCESS: E + Ar -> E + Ar(test.4s), Excitation
UPDATED: 2020-01-01 00:00:00
COLUMNS: Energy (eV) | Cross section (m2)
-----------------------------
 1.000000e+0  0.000000e+0
 2.000000e+0  1.000000e-20
-----------------------------
IONIZATION
Ar
 1.580000e+1
PROCESS: E + Ar -> E + E + Ar+, Ionization
COLUMNS: Energy (eV) | Cross section (m2)
-----------------------------
 1.580000e+1  0.000000e+0
 2.000000e+1  2.000000e-20
-----------------------------
"""


def _atomic() -> AtomicSnapshot:
    source = SourceRecord(
        source_id="synthetic",
        source_version="test",
        access_date=date(2026, 9, 11),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    level = AtomicLevel(
        level_id="level-4s",
        species="synthetic",
        display_name="test 4s",
        energy_eV=1.002,
        degeneracy=3,
        source_id="synthetic",
        configuration="test.4s",
    )
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic",
        sources=(source,),
        levels=(level,),
        transitions=(),
    )


def test_lxcat_parser_preserves_process_type_units_and_metadata() -> None:
    parsed = parse_lxcat_cross_sections(SYNTHETIC_LXCAT)
    assert parsed.database_name == "synthetic test database"
    assert len(parsed.processes) == 2
    excitation = parsed.processes[0]
    assert excitation.collision_type is LXCatCollisionType.EXCITATION
    assert excitation.threshold_eV == pytest.approx(1.0)
    assert excitation.energy_eV == (1.0, 2.0)
    assert excitation.cross_section_m2 == (0.0, 1e-20)
    assert excitation.metadata["UPDATED"] == "2020-01-01 00:00:00"


def test_lxcat_ground_excitation_maps_by_unique_energy_and_configuration() -> None:
    parsed = parse_lxcat_cross_sections(SYNTHETIC_LXCAT)
    mapped = map_ground_excitation_to_atomic_levels(parsed, _atomic(), tolerance_eV=0.01)
    assert len(mapped) == 1
    assert mapped[0].atomic_level_id == "level-4s"
    assert mapped[0].process_group == "electron_ground_to_4s"


def test_lxcat_mapping_refuses_an_unmatched_atomic_level() -> None:
    parsed = parse_lxcat_cross_sections(SYNTHETIC_LXCAT)
    with pytest.raises(ValueError, match="no unique LXCat"):
        map_ground_excitation_to_atomic_levels(parsed, _atomic(), tolerance_eV=1e-4)
