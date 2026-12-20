"""Synthetic fixture tests for the V0.10-F1 public ADF format parsers.

Fixtures are original synthetic text following the public format layouts; some
field arrangements are adapted from public manual examples for format testing
only and do not represent real ADAS Ar data or licensed files.
"""

from __future__ import annotations

import pytest

from arspectwin.atomic.adf_parsers import (
    parse_adf04,
    parse_adf07,
    parse_adf11,
)


def _level_line(
    index: int, configuration: str, multiplicity: int, orbital_l: int,
    coupling: str, strg2: str,
) -> str:
    return (
        f"{index:5d} {configuration:<18} {multiplicity:1d} "
        f"{orbital_l:1d}{coupling:<8}{strg2:<56}"
    )


def _adf04_text() -> str:
    return "\n".join([
        f"{'Ar+':<3}{0:2d}{18:10d}{1:10d} 109679.",
        _level_line(1, "3s23p6", 1, 0, "1S0", "0.000"),
        _level_line(2, "3s23p54s", 3, 1, "3P2", "93143.0"),
        _level_line(3, "3s23p54p", 3, 1, "3P2", "107054.0"),
        f"{-1:5d}  1.000 0.500",
        f"{1.0:5.1f}{3:5d}" + " " * 6 + "synthetic ITYP=3 control",
        "5.80+03 1.16+04 3.48+04 5.80+04",
        f"{' ':1s}{2:3d}{1:4d}" + " 1.20+01 2.60-01 2.96-01 3.26-01 3.39-01",
        f"{'1':1s}{3:3d}{1:4d}" + " 6.27+08 1.12-01 1.26-01 1.86-01 2.43-01 4.85-01",
        "  -1",
        "  -1  -1",
        "C synthetic fixture end",
    ])


def _adf07_text() -> str:
    return "\n".join([
        "  2 /SYNTHETIC IONISATION RATE COEFFICIENTS /",
        "AR+ 0/AR+ 1/ 4/I.P. =             75192.3/ICODE = 1/FCODE = 1/ISEL= 1",
        " 1.000D+00 2.000D+00 3.000D+00 5.000D+00",
        " 1.000D-12 2.000D-12 3.000D-12 5.000D-12",
        "AR+ 1/AR+ 2/ 3/I.P. =             146881.7/METI = 2/METF = 3/ISEL= 2",
        " 1.000D+00 2.000D+00 4.000D+00",
        " 2.000D-12 4.000D-12 8.000D-12",
        "C synthetic fixture end",
    ])


def _adf11_text() -> str:
    return "\n".join([
        "2 4 3 1 2 /SYNTHETIC ADF11 / UNRESOLVED FIXTURE",
        " -1.00000 -0.50000 0.00000 0.50000",
        " 0.00000 1.00000 2.00000",
        "-----------------/ Z1= 1 / DATE= 01/01/20",
        " -11.0 -10.0 -9.0 -8.0",
        " -7.0 -6.0 -5.0 -4.0",
        " -3.0 -2.0 -1.0 -0.5",
        "-----------------/ Z1= 2 / DATE= 02/01/20",
        " -12.0 -11.0 -10.0 -9.0",
        " -8.0 -7.0 -6.0 -5.0",
        " -4.0 -3.0 -2.0 -1.0",
        "C synthetic fixture end",
    ])


def test_parse_adf04_basic_subset_extracts_raw_tables() -> None:
    parsed = parse_adf04(_adf04_text())
    assert parsed.format == "adf04" and parsed.ityp == 3
    assert parsed.symbol == "Ar+"
    assert parsed.ion_charge == 0 and parsed.nuclear_charge == 18
    assert parsed.ion_charge_plus_one == 1
    assert parsed.header_text == "109679."
    assert parsed.control_text == "synthetic ITYP=3 control"
    assert parsed.orbital_energies_ryd == pytest.approx((1.0, 0.5))
    assert parsed.zeff == pytest.approx(1.0)
    assert [level.index for level in parsed.levels] == [1, 2, 3]
    assert parsed.levels[1].configuration == "3s23p54s"
    assert parsed.levels[1].multiplicity == 3
    assert parsed.levels[1].orbital_l == 1
    assert parsed.levels[1].coupling_raw == "3P2"
    assert parsed.levels[1].excitation_energy_cm1 == pytest.approx(93143.0)
    assert parsed.temperatures_K == pytest.approx((5800.0, 11600.0, 34800.0, 58000.0))
    assert len(parsed.transitions) == 2
    first, second = parsed.transitions
    assert (first.class_code, first.upper_index, first.lower_index) == (" ", 2, 1)
    assert first.einstein_a_s == pytest.approx(12.0)
    assert first.effective_collision_strengths == pytest.approx((0.26, 0.296, 0.326, 0.339))
    assert first.bethe_limit is None
    assert second.einstein_a_s == pytest.approx(6.27e8)
    assert second.effective_collision_strengths == pytest.approx((0.112, 0.126, 0.186, 0.243))
    assert second.bethe_limit == pytest.approx(0.485)


def test_adf04_rejects_unsupported_or_malformed_layouts() -> None:
    text = _adf04_text()
    with pytest.raises(ValueError, match="ITYP=1"):
        parse_adf04(text.replace("  1.0    3", "  1.0    1", 1))
    with pytest.raises(ValueError, match="parent-card"):
        parse_adf04(text.replace("93143.0", "(2)0( 0.5) 93143.0", 1))
    with pytest.raises(ValueError, match="transition class"):
        parse_adf04(text.replace("   2   1 1.20+01", "r  2   1 1.20+01", 1))
    with pytest.raises(ValueError, match="unknown level"):
        parse_adf04(text.replace("   2   1 1.20+01", "   9   1 1.20+01", 1))
    with pytest.raises(ValueError, match="upper level above lower"):
        parse_adf04(text.replace("   2   1 1.20+01", "   1   2 1.20+01", 1))
    with pytest.raises(ValueError, match="Upsilon per temperature"):
        parse_adf04(text.replace(" 3.39-01", "", 1))
    with pytest.raises(ValueError, match="strictly"):
        parse_adf04(text.replace(
            "5.80+03 1.16+04 3.48+04 5.80+04",
            "5.80+03 5.80+03 3.48+04 5.80+04",
            1,
        ))
    with pytest.raises(ValueError, match="1..14"):
        parse_adf04(text.replace(
            "5.80+03 1.16+04 3.48+04 5.80+04",
            " ".join(f"{1000.0 + value * 100.0:.2f}+02" for value in range(15)),
            1,
        ))
    with pytest.raises(ValueError, match="STRG2 must contain exactly one"):
        parse_adf04(text.replace("93143.0", "93143.0 0.25", 1))
    with pytest.raises(ValueError, match="STRG1 is not supported"):
        parse_adf04(text.replace("109679.", "109679.(1S)", 1))
    with pytest.raises(ValueError, match="Bethe high-energy limit is only valid"):
        parse_adf04(text.replace("1  3   1 6.27+08", "3  3   1 6.27+08", 1))
    bare_terminator = parse_adf04(text.replace("   -1  1.000 0.500", "-1", 1))
    assert bare_terminator.orbital_energies_ryd == ()
    with pytest.raises(ValueError, match="unexpected trailing content"):
        parse_adf04(text + "\nnot a comment")


def test_parse_adf07_extracts_reactions_temperature_and_rate_tables() -> None:
    parsed = parse_adf07(_adf07_text())
    assert parsed.format == "adf07"
    assert parsed.title == "SYNTHETIC IONISATION RATE COEFFICIENTS"
    assert parsed.temperature_unit == "eV"
    assert parsed.rate_unit == "cm3/s"
    assert len(parsed.reactions) == 2
    first, second = parsed.reactions
    assert first.selection == 1 and first.element == "AR"
    assert first.initial_charge == 0 and first.final_charge == 1
    assert first.initial_metastable == 1 and first.final_metastable == 1
    assert first.ionisation_potential_cm1 == pytest.approx(75192.3)
    assert first.temperatures_eV == pytest.approx((1.0, 2.0, 3.0, 5.0))
    assert first.rate_coefficients_cm3_s == pytest.approx((1e-12, 2e-12, 3e-12, 5e-12))
    assert second.initial_charge == 1 and second.final_charge == 2
    assert second.initial_metastable == 2 and second.final_metastable == 3
    assert second.temperatures_eV == pytest.approx((1.0, 2.0, 4.0))
    assert second.rate_coefficients_cm3_s == pytest.approx((2e-12, 4e-12, 8e-12))


def test_adf07_rejects_invalid_headers_and_tables() -> None:
    text = _adf07_text()
    with pytest.raises(ValueError, match="increase charge by one"):
        parse_adf07(text.replace("AR+ 0/AR+ 1/", "AR+ 0/AR+ 2/", 1))
    with pytest.raises(ValueError, match="duplicate ISEL"):
        parse_adf07(text.replace("ISEL= 2", "ISEL= 1", 1))
    with pytest.raises(ValueError, match="outside 1..NSEL"):
        parse_adf07(text.replace("ISEL= 1", "ISEL= 99", 1))
    swapped = (
        text.replace("ISEL= 1", "ISEL= X")
        .replace("ISEL= 2", "ISEL= 1")
        .replace("ISEL= X", "ISEL= 2")
    )
    with pytest.raises(ValueError, match="follow the reaction order"):
        parse_adf07(swapped)
    with pytest.raises(ValueError, match="1..24"):
        parse_adf07(text.replace("/ 4/I.P.", "/ 25/I.P.", 1))
    with pytest.raises(ValueError, match="strictly"):
        parse_adf07(text.replace(
            " 1.000D+00 2.000D+00 3.000D+00 5.000D+00",
            " 1.000D+00 2.000D+00 2.000D+00 5.000D+00",
            1,
        ))
    with pytest.raises(ValueError, match="nonnegative"):
        parse_adf07(text.replace(
            " 1.000D-12 2.000D-12 3.000D-12 5.000D-12",
            " 1.000D-12 -2.000D-12 3.000D-12 5.000D-12",
            1,
        ))
    with pytest.raises(ValueError, match="unexpected trailing content"):
        parse_adf07(text + "\nextra")
    with pytest.raises(ValueError, match="ended before"):
        parse_adf07("\n".join(text.splitlines()[:-3]))


def test_parse_adf11_unresolved_extracts_log_grids_and_block_layout() -> None:
    parsed = parse_adf11(_adf11_text())
    assert parsed.format == "adf11" and parsed.resolution == "unresolved"
    assert parsed.title == "SYNTHETIC ADF11 / UNRESOLVED FIXTURE"
    assert parsed.coefficient_domain == "log10"
    assert parsed.nuclear_charge == 2
    assert parsed.density_count == 4 and parsed.temperature_count == 3
    assert parsed.log10_density_cm3 == pytest.approx((-1.0, -0.5, 0.0, 0.5))
    assert parsed.log10_temperature_eV == pytest.approx((0.0, 1.0, 2.0))
    assert [block.stage for block in parsed.blocks] == [1, 2]
    assert parsed.blocks[0].date == "01/01/20"
    rows = parsed.blocks[0].log10_coefficients
    assert rows[0] == pytest.approx((-11.0, -10.0, -9.0, -8.0))
    assert rows[1] == pytest.approx((-7.0, -6.0, -5.0, -4.0))
    assert rows[2] == pytest.approx((-3.0, -2.0, -1.0, -0.5))
    assert parsed.blocks[1].date == "02/01/20"
    assert parsed.blocks[1].log10_coefficients[2] == pytest.approx((-4.0, -3.0, -2.0, -1.0))


def test_adf11_rejects_resolved_or_malformed_tables() -> None:
    text = _adf11_text()
    resolved_like = "\n".join([
        "2 4 3 1 2 /SYNTHETIC RESOLVED-LIKE FIXTURE",
        " 1 2 1",
        " -1.00000 -0.50000 0.00000 0.50000",
        " 0.00000 1.00000 2.00000",
    ])
    with pytest.raises(ValueError, match="resolved/metastable format is not supported"):
        parse_adf11(resolved_like)
    with pytest.raises(ValueError, match="resolved/metastable format is not supported"):
        parse_adf11(text.replace(
            "-----------------/ Z1= 1 / DATE= 01/01/20",
            "----/ IPRT= 1 / IGRD= 1 /----/ Z1= 1 / DATE= 01/01/20",
            1,
        ))
    with pytest.raises(ValueError, match="expected stage 2, got 1"):
        parse_adf11(text.replace("Z1= 2 / DATE= 02/01/20", "Z1= 1 / DATE= 02/01/20", 1))
    with pytest.raises(ValueError, match="strictly"):
        parse_adf11(text.replace(
            " -1.00000 -0.50000 0.00000 0.50000",
            " -1.00000 0.00000 0.00000 0.50000",
            1,
        ))
    with pytest.raises(ValueError, match="missing values"):
        parse_adf11("\n".join(text.splitlines()[:-3]))
    with pytest.raises(ValueError, match="unexpected trailing content"):
        parse_adf11(text + "\nextra")
    with pytest.raises(ValueError, match="complete 1..IZMAX"):
        parse_adf11(text.replace("2 4 3 1 2 /", "2 4 3 1 3 /", 1))
    integer_grids = parse_adf11(
        text.replace(
            " -1.00000 -0.50000 0.00000 0.50000", " 1 2 3 4", 1,
        ).replace(" 0.00000 1.00000 2.00000", " 0 1 2", 1)
    )
    assert integer_grids.log10_density_cm3 == (1.0, 2.0, 3.0, 4.0)
    assert integer_grids.log10_temperature_eV == (0.0, 1.0, 2.0)


def test_adf11_accepts_manual_style_dashed_separators() -> None:
    dashed = (
        _adf11_text()
        .replace(
            " -1.00000 -0.50000 0.00000 0.50000",
            "---------------------------------------------------\n"
            " -1.00000 -0.50000 0.00000 0.50000",
            1,
        )
        .replace(
            "-----------------/ Z1= 2 / DATE= 02/01/20",
            "---------------------------------------------------\n"
            "-----------------/ Z1= 2 / DATE= 02/01/20",
            1,
        )
        .replace(
            "C synthetic fixture end",
            "---------------------------------------------------\nC synthetic fixture end",
            1,
        )
    )
    parsed = parse_adf11(dashed)
    assert [block.stage for block in parsed.blocks] == [1, 2]
    resolved_like_dashed = "\n".join([
        "2 4 3 1 2 /SYNTHETIC RESOLVED-LIKE FIXTURE",
        "---------------------------------------------------",
        " 1 2 1",
        " -1.00000 -0.50000 0.00000 0.50000",
        " 0.00000 1.00000 2.00000",
    ])
    with pytest.raises(ValueError, match="resolved/metastable format is not supported"):
        parse_adf11(resolved_like_dashed)


def test_adf04_accepts_fortran_exponent_markers_in_numeric_fields() -> None:
    parsed = parse_adf04(
        _adf04_text()
        .replace("109679.", "1.09679D+05", 1)
        .replace("93143.0", "9.3143E+04", 1)
    )
    assert parsed.header_text == "1.09679D+05"
    assert parsed.levels[1].excitation_energy_cm1 == pytest.approx(93143.0)


def test_adf11_dashed_lines_between_coefficient_rows_and_minimum_length() -> None:
    text = _adf11_text()
    between_rows = text.replace(
        " -11.0 -10.0 -9.0 -8.0\n -7.0 -6.0 -5.0 -4.0",
        " -11.0 -10.0 -9.0 -8.0\n---\n -7.0 -6.0 -5.0 -4.0",
        1,
    )
    parsed = parse_adf11(between_rows)
    assert parsed.blocks[0].log10_coefficients[1] == pytest.approx((-7.0, -6.0, -5.0, -4.0))
    assert parse_adf11(text + "\n---").blocks[0].stage == 1
    with pytest.raises(ValueError, match="unexpected trailing content"):
        parse_adf11(text + "\n--")
    with pytest.raises(ValueError, match="unexpected trailing content"):
        parse_adf11(text + "\n--- ---")
