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


def _excitation_block() -> str:
    return SYNTHETIC_LXCAT.split("DATABASE:         synthetic test database\n", 1)[1].split(
        "IONIZATION\n", 1
    )[0]


def _with_extra_excitation(threshold_eV: float, *, prepend: bool) -> str:
    block = _excitation_block()
    extra = block.replace("Ar(test.4s)", "Ar(other.4s)").replace(
        "\n 1.000000e+0\n", f"\n {threshold_eV}\n", 1
    )
    if prepend:
        return SYNTHETIC_LXCAT.replace(block, extra + block, 1)
    return SYNTHETIC_LXCAT + extra


def _atomic(energy_eV: float = 1.002) -> AtomicSnapshot:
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
        energy_eV=energy_eV,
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
    assert excitation.metadata == {
        "PROCESS": "E + Ar -> E + Ar(test.4s), Excitation",
        "UPDATED": "2020-01-01 00:00:00",
        "COLUMNS": "Energy (eV) | Cross section (m2)",
    }
    assert tuple(process.process_id for process in parsed.processes) == (
        "lxcat-bbeff4dc8126c047",
        "lxcat-a27c2f18e9787db6",
    )


@pytest.mark.parametrize("value", ["naN", "inf", "-inf"])
@pytest.mark.parametrize("column", [0, 1])
@pytest.mark.parametrize("row_index", [0, 1])
def test_lxcat_parser_refuses_nonfinite_table_values(
    value: str, column: int, row_index: int
) -> None:
    row = (" 1.000000e+0  0.000000e+0", " 2.000000e+0  1.000000e-20")[row_index]
    fields = row.split()
    fields[column] = value
    text = SYNTHETIC_LXCAT.replace(row, " ".join(fields), 1)
    with pytest.raises(ValueError, match="energies and cross sections must be finite"):
        parse_lxcat_cross_sections(text)


@pytest.mark.parametrize("value", ["naN", "inf", "-inf", "-1.0"])
@pytest.mark.parametrize("collision_type", ["EXCITATION", "IONIZATION", "ELASTIC", "EFFECTIVE"])
def test_lxcat_parser_refuses_invalid_threshold_or_mass_ratio(
    value: str, collision_type: str
) -> None:
    text = SYNTHETIC_LXCAT.replace("EXCITATION\n", f"{collision_type}\n", 1).replace(
        "\n 1.000000e+0\n", f"\n {value}\n", 1
    )
    with pytest.raises(ValueError, match="threshold/mass ratio must be finite and non-negative"):
        parse_lxcat_cross_sections(text)


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("DATABASE:         synthetic test database", "DATABASE:   ", "database name"),
        ("\nAr -> Ar(test.4s)\n", "\n   \n", "process target"),
    ],
)
def test_lxcat_parser_refuses_empty_names(old: str, new: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_lxcat_cross_sections(SYNTHETIC_LXCAT.replace(old, new, 1))


@pytest.mark.parametrize(
    "columns",
    [
        "Energy (keV) | Cross section (m2)",
        "Energy (J) | Cross section (m2)",
        "Energy (eV) | Cross section (cm2)",
        "Cross section (m2) | Energy (eV)",
        "Energy | Cross section",
        "",
    ],
)
def test_lxcat_parser_refuses_unsupported_declared_units(columns: str) -> None:
    text = SYNTHETIC_LXCAT.replace("Energy (eV) | Cross section (m2)", columns, 1)
    with pytest.raises(ValueError, match="LXCat COLUMNS must declare"):
        parse_lxcat_cross_sections(text)


def test_lxcat_parser_does_not_hide_invalid_units_behind_later_metadata() -> None:
    text = SYNTHETIC_LXCAT.replace(
        "COLUMNS: Energy (eV) | Cross section (m2)",
        "COLUMNS: Energy (eV) | Cross section (cm2)\nCOLUMNS: Energy (eV) | Cross section (m2)",
        1,
    )
    with pytest.raises(ValueError, match="LXCat COLUMNS must declare"):
        parse_lxcat_cross_sections(text)


def test_lxcat_parser_allows_legacy_columns_omission_without_conversion() -> None:
    text = SYNTHETIC_LXCAT.replace("COLUMNS: Energy (eV) | Cross section (m2)\n", "")
    parsed = parse_lxcat_cross_sections(text)
    expected = parse_lxcat_cross_sections(SYNTHETIC_LXCAT)
    for actual, original in zip(parsed.processes, expected.processes, strict=True):
        assert actual.process_id == original.process_id
        assert actual.threshold_eV == original.threshold_eV
        assert actual.energy_eV == original.energy_eV
        assert actual.cross_section_m2 == original.cross_section_m2
        assert actual.metadata == {
            key: value for key, value in original.metadata.items() if key != "COLUMNS"
        }


@pytest.mark.parametrize("collision_type", ["ELASTIC", "EFFECTIVE"])
def test_lxcat_parser_preserves_mass_ratio_semantics(collision_type: str) -> None:
    text = SYNTHETIC_LXCAT.replace("EXCITATION\n", f"{collision_type}\n", 1).replace(
        "\n 1.000000e+0\n", "\n 1.360000e-5\n", 1
    )
    process = parse_lxcat_cross_sections(text).processes[0]
    assert process.collision_type == LXCatCollisionType(collision_type)
    assert process.threshold_eV == 1.36e-5
    assert process.energy_eV == (1.0, 2.0)
    assert process.cross_section_m2 == (0.0, 1e-20)


def test_lxcat_parser_preserves_attachment_without_threshold() -> None:
    text = SYNTHETIC_LXCAT.replace("EXCITATION\n", "ATTACHMENT\n", 1).replace(
        "\n 1.000000e+0\n", "\n", 1
    )
    assert parse_lxcat_cross_sections(text).processes[0].threshold_eV is None


@pytest.mark.parametrize("at_eof", [True, False])
def test_lxcat_parser_refuses_missing_closing_separator(at_eof: bool) -> None:
    if at_eof:
        text = SYNTHETIC_LXCAT.rsplit("-----------------------------", 1)[0]
    else:
        text = SYNTHETIC_LXCAT.replace("-----------------------------\nIONIZATION", "IONIZATION")
    with pytest.raises(ValueError, match="missing the closing table separator"):
        parse_lxcat_cross_sections(text)


@pytest.mark.parametrize("change_table", [True, False])
def test_lxcat_parser_refuses_duplicate_process_ids(change_table: bool) -> None:
    duplicate = _excitation_block()
    if change_table:
        duplicate = duplicate.replace("1.000000e-20", "2.000000e-20").replace(
            "2020-01-01", "2020-02-01"
        )
    with pytest.raises(ValueError, match="duplicate LXCat process_id: lxcat-bbeff4dc8126c047"):
        parse_lxcat_cross_sections(SYNTHETIC_LXCAT + duplicate)


def test_lxcat_ground_excitation_maps_by_unique_energy_and_configuration() -> None:
    parsed = parse_lxcat_cross_sections(SYNTHETIC_LXCAT)
    mapped = map_ground_excitation_to_atomic_levels(parsed, _atomic(), tolerance_eV=0.01)
    assert len(mapped) == 1
    assert mapped[0].atomic_level_id == "level-4s"
    assert mapped[0].process_group == "electron_ground_to_4s"


@pytest.mark.parametrize("prepend", [True, False])
@pytest.mark.parametrize(("other_threshold", "level_energy"), [(1.0, 1.0), (1.25, 1.125)])
def test_lxcat_mapping_refuses_equally_near_candidates(
    prepend: bool, other_threshold: float, level_energy: float
) -> None:
    parsed = parse_lxcat_cross_sections(_with_extra_excitation(other_threshold, prepend=prepend))
    with pytest.raises(ValueError, match="no unique LXCat.*equally near thresholds"):
        map_ground_excitation_to_atomic_levels(parsed, _atomic(level_energy), tolerance_eV=0.2)


@pytest.mark.parametrize("prepend", [True, False])
@pytest.mark.parametrize(
    ("other_threshold", "level_energy", "tolerance"),
    [(1.125, 1.002, 0.2), (1.0000000001, 1.0, 0.2), (1.5, 1.125, 0.125)],
)
def test_lxcat_mapping_keeps_unique_nearest_within_tolerance(
    prepend: bool, other_threshold: float, level_energy: float, tolerance: float
) -> None:
    parsed = parse_lxcat_cross_sections(_with_extra_excitation(other_threshold, prepend=prepend))
    mapped = map_ground_excitation_to_atomic_levels(
        parsed, _atomic(level_energy), tolerance_eV=tolerance
    )
    assert len(mapped) == 1
    assert mapped[0].process_id == "lxcat-bbeff4dc8126c047"


def test_lxcat_mapping_refuses_an_unmatched_atomic_level() -> None:
    parsed = parse_lxcat_cross_sections(SYNTHETIC_LXCAT)
    with pytest.raises(ValueError, match="no unique LXCat"):
        map_ground_excitation_to_atomic_levels(parsed, _atomic(), tolerance_eV=1e-4)
