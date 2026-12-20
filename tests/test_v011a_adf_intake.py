"""Synthetic tests for V0.11-A parser fixes (R1/R2) and parsed-data adapters (R3).

All fixtures are original synthetic text; no external atomic data is loaded.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest
from scipy.constants import e as ELEMENTARY_CHARGE_C
from scipy.constants import k as BOLTZMANN_J_K

from arspectwin.atomic.adf_parsers import (
    Adf07Dataset,
    Adf07Reaction,
    Adf11Block,
    parse_adf04,
    parse_adf07,
    parse_adf11,
)
from arspectwin.atomic.kinetic_adapters import (
    KELVIN_TO_EV,
    adf04_processes_from_parsed,
    adf07_ionization_process,
    adf07_processes_from_parsed,
    adf11_processes_from_parsed,
)
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticProcess,
    KineticSpecies,
    KineticUncertainty,
)
from arspectwin.kinetics.coupled_cr import build_coupled_cr_system, solve_coupled_cr_steady
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, LicenseStatus, SourceRecord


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


def _adf07_single_point_text() -> str:
    return "\n".join([
        "  1 /SYNTHETIC SINGLE-POINT IONISATION TABLE /",
        "AR+ 0/AR+ 1/ 1/I.P. = 75192.3/ICODE = 1/FCODE = 1/ISEL= 1",
        " 2.500D+00",
        " 4.000D-13",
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


def _single_temperature_process() -> KineticProcess:
    return adf07_ionization_process(
        process_id="adf07-single",
        from_level_id="g",
        to_level_id="i",
        temperature_eV=(2.5,),
        values=(4.0e-13,),
        unit="cm3/s",
        source_id="synthetic-v011a",
    )


def _two_state_dataset(process: KineticProcess) -> AtomicKineticDataset:
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=(
            KineticSpecies(
                species_id="synthetic-He", element="He", atomic_number=2, charge=0,
            ),
            KineticSpecies(
                species_id="synthetic-He+", element="He", atomic_number=2, charge=1,
            ),
        ),
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id="synthetic-v011a-single-point",
            sources=(SourceRecord(
                source_id="synthetic-v011a", source_version="1",
                access_date=date(2026, 12, 20),
                source_hash="sha256:" + "a" * 64, license_status=LicenseStatus.REVIEWED,
            ),),
            levels=(
                AtomicLevel(
                    level_id="g", species="synthetic-He", energy_eV=0.0, degeneracy=1,
                    display_name="g", source_id="synthetic-v011a",
                ),
                AtomicLevel(
                    level_id="i", species="synthetic-He+", energy_eV=0.0, degeneracy=1,
                    display_name="i", source_id="synthetic-v011a",
                ),
            ),
            transitions=(),
        ),
        processes=(process,),
    )


def test_adf07_single_temperature_parses_and_downstream_has_no_extrapolation() -> None:
    parsed = parse_adf07(_adf07_single_point_text())
    assert parsed.reactions[0].temperatures_eV == (2.5,)
    assert parsed.reactions[0].rate_coefficients_cm3_s == pytest.approx((4.0e-13,))

    process = _single_temperature_process()
    assert process.grid_eV == (2.5,)
    assert process.values_si() == pytest.approx((4.0e-19,))
    data = _two_state_dataset(process)
    options = dict(process_ids=("adf07-single",), radiative_ids=())
    accepted = build_coupled_cr_system(
        data, electron_temperature_eV=2.5, electron_density_m3=1.0, **options,
    )
    allowed = solve_coupled_cr_steady(accepted, totals_m3={"He": 1.0})
    assert allowed.sum() == pytest.approx(1.0)
    with pytest.raises(ValueError, match="outside process domain"):
        build_coupled_cr_system(
            data, electron_temperature_eV=2.51, electron_density_m3=1.0, **options,
        )
    with pytest.raises(ValueError, match="outside process domain"):
        build_coupled_cr_system(
            data, electron_temperature_eV=2.49, electron_density_m3=1.0, **options,
        )
    with pytest.raises(ValueError):
        adf07_ionization_process(
            process_id="empty", from_level_id="g", to_level_id="i",
            temperature_eV=(), values=(), source_id="synthetic-v011a",
        )


@pytest.mark.parametrize(("old_line", "new_line", "match"), [
    (
        " 1.000D+00 2.000D+00 3.000D+00 5.000D+00",
        " 1.000D+00 2.000D+003.000D+00 5.000D+00",
        "invalid numeric token",
    ),
    (
        " 1.000D+00 2.000D+00 3.000D+00 5.000D+00",
        " 1.000D+00 2.000D+00+3.000D+00 5.000D+00",
        "invalid numeric token",
    ),
    (
        " 1.000D+00 2.000D+00 3.000D+00 5.000D+00",
        " 1.000D+00 2.000+0 3.000D+00 5.000D+00",
        "invalid numeric token",
    ),
    (
        " 1.000D+00 2.000D+00 3.000D+00 5.000D+00",
        " 1.000D+00 2.000D+00 1.0.2.0 5.000D+00",
        "invalid numeric token",
    ),
    (
        " 1.000D+00 2.000D+00 3.000D+00 5.000D+00",
        " 1.000D+00 1.000D+999 3.000D+00 5.000D+00",
        "must be finite",
    ),
    (
        " 1.000D+00 2.000D+00 3.000D+00 5.000D+00",
        " 1.000D+00 1.000D-999 3.000D+00 5.000D+00",
        "underflows to zero",
    ),
])
def test_adf07_rejects_malformed_numeric_records(
    old_line: str, new_line: str, match: str,
) -> None:
    text = _adf07_text().replace(old_line, new_line, 1)
    with pytest.raises(ValueError, match=match):
        parse_adf07(text)


def test_fixed_column_and_separated_layout_rules_reject_glued_or_missing_fields() -> None:
    adf04 = _adf04_text()
    with pytest.raises(ValueError, match="invalid numeric token"):
        parse_adf04(adf04.replace(
            "5.80+03 1.16+04 3.48+04 5.80+04",
            "5.80+031.16+04 3.48+04 5.80+04",
            1,
        ))
    with pytest.raises(ValueError, match="invalid numeric token"):
        parse_adf04(adf04.replace("93143.0", "93143.0193143.0", 1))
    with pytest.raises(ValueError, match="must be finite"):
        parse_adf04(adf04.replace("5.80+03", "5.80+999", 1))
    truncated_level = adf04.replace(
        _level_line(2, "3s23p54s", 3, 1, "3P2", "93143.0"),
        _level_line(2, "3s23p54s", 3, 1, "3P2", "93143.0")[:30],
        1,
    )
    with pytest.raises(ValueError, match="shorter than fixed columns"):
        parse_adf04(truncated_level)
    adf11 = _adf11_text()
    with pytest.raises(ValueError, match="invalid numeric token"):
        parse_adf11(adf11.replace(
            " -11.0 -10.0 -9.0 -8.0", " -11.0-10.0 -9.0 -8.0", 1,
        ))
    with pytest.raises(ValueError, match="must be finite"):
        parse_adf11(adf11.replace(" -11.0", " -1.0D+999", 1))
    with pytest.raises(ValueError, match="must be finite"):
        parse_adf04(adf04.replace("5.80+03", "5.80D+999", 1))




def test_lowercase_fortran_exponents_preserve_zero_and_underflow_rules() -> None:
    parsed = parse_adf07(_adf07_text().replace(
        " 1.000D-12 2.000D-12 3.000D-12 5.000D-12",
        " 0.000e-05 2.000D-12 3.000D-12 5.000D-12",
        1,
    ))
    assert parsed.reactions[0].rate_coefficients_cm3_s[0] == 0.0
    # A lowercase exponent zero temperature parses numerically and is rejected by positivity.
    with pytest.raises(ValueError, match="positive"):
        parse_adf07(_adf07_text().replace(
            " 1.000D+00 2.000D+00 3.000D+00 5.000D+00",
            " 0.000d+01 2.000D+00 3.000D+00 5.000D+00",
            1,
        ))
    with pytest.raises(ValueError, match="underflows to zero"):
        parse_adf07(_adf07_text().replace(
            " 1.000D+00 2.000D+00 3.000D+00 5.000D+00",
            " 1.000d-999 2.000D+00 3.000D+00 5.000D+00",
            1,
        ))

def test_missing_fields_and_truncated_records_are_rejected() -> None:
    single_without_rate = "\n".join([
        "  1 /SYNTHETIC MISSING RATE /",
        "AR+ 0/AR+ 1/ 1/I.P. = 75192.3/ICODE = 1/FCODE = 1/ISEL= 1",
        " 2.500D+00",
    ])
    with pytest.raises(ValueError, match="ended before"):
        parse_adf07(single_without_rate)
    single_missing_rate = "\n".join([
        "  1 /SYNTHETIC MISSING RATE VALUE /",
        "AR+ 0/AR+ 1/ 4/I.P. = 75192.3/ICODE = 1/FCODE = 1/ISEL= 1",
        " 1.000D+00 2.000D+00 3.000D+00 5.000D+00",
        " 1.000D-12 2.000D-12 3.000D-12",
    ])
    with pytest.raises(ValueError, match="ended before 4 values"):
        parse_adf07(single_missing_rate)
    adf04_without_second_terminator = _adf04_text().replace(
        "  -1  -1\nC synthetic fixture end", "C synthetic fixture end", 1,
    )
    with pytest.raises(ValueError, match="transition terminator"):
        parse_adf04(adf04_without_second_terminator)
    adf11_truncated = "\n".join(_adf11_text().splitlines()[:-4])
    with pytest.raises(ValueError, match="missing values"):
        parse_adf11(adf11_truncated)
    first_line = _adf04_text().splitlines()[0]
    with pytest.raises(ValueError, match="shorter than fixed columns"):
        parse_adf04(_adf04_text().replace(first_line, first_line[:20], 1))


def test_adf04_parsed_conversion_units_direction_shape_and_mapping() -> None:
    parsed = parse_adf04(_adf04_text())
    applicability = KineticApplicability(
        temperature_min_eV=0.51, temperature_max_eV=4.9,
        electron_distribution="maxwellian",
    )
    uncertainty = KineticUncertainty(kind="relative", value=0.2)
    processes = adf04_processes_from_parsed(
        parsed,
        level_id_by_index={1: "g", 2: "e", 3: "e2"},
        source_id="synthetic-v011a",
        applicability=applicability,
        uncertainty=uncertainty,
    )
    expected_factor = float(BOLTZMANN_J_K / ELEMENTARY_CHARGE_C)
    assert pytest.approx(expected_factor, rel=0.0, abs=1e-15) == KELVIN_TO_EV
    kelvin_grid = (5800.0, 11600.0, 34800.0, 58000.0)
    expected_temperature = tuple(value * expected_factor for value in kelvin_grid)
    assert len(processes) == 2
    first, second = processes
    assert first.kind == "excitation"
    assert first.quantity == "effective_collision_strength"
    assert first.unit == "1"
    assert first.axis == "electron_temperature_eV"
    assert first.from_level_id == "g" and first.to_level_id == "e"
    assert first.grid_eV == pytest.approx(expected_temperature)
    assert first.values == pytest.approx((0.26, 0.296, 0.326, 0.339))
    assert len(first.values) == len(first.grid_eV) == 4
    assert first.applicability == applicability and first.uncertainty == uncertainty
    assert second.from_level_id == "g" and second.to_level_id == "e2"
    assert second.values == pytest.approx((0.112, 0.126, 0.186, 0.243))
    assert [process.process_id for process in processes] == [
        "adf04:001:2-1", "adf04:002:3-1",
    ]

    with pytest.raises(ValueError, match="cover exactly all parsed level indices"):
        adf04_processes_from_parsed(
            parsed, level_id_by_index={1: "g", 2: "e"}, source_id="synthetic-v011a",
        )
    with pytest.raises(ValueError, match="one-to-one"):
        adf04_processes_from_parsed(
            parsed, level_id_by_index={1: "g", 2: "e", 3: "e"},
            source_id="synthetic-v011a",
        )
    malformed = replace(
        parsed,
        transitions=(replace(parsed.transitions[0], effective_collision_strengths=(0.1, 0.2)),),
    )
    with pytest.raises(ValueError, match="must match temperature grid length"):
        adf04_processes_from_parsed(
            malformed, level_id_by_index={1: "g", 2: "e", 3: "e2"},
            source_id="synthetic-v011a",
        )


def test_adf07_parsed_conversion_keeps_eV_cm3_s_and_explicit_endpoints() -> None:
    parsed = parse_adf07(_adf07_text())
    processes = adf07_processes_from_parsed(
        parsed,
        endpoints_by_selection={1: ("g", "i"), 2: ("i", "j")},
        source_id="synthetic-v011a",
        applicability=KineticApplicability(electron_distribution="maxwellian"),
    )
    assert [process.process_id for process in processes] == ["adf07:1", "adf07:2"]
    first, second = processes
    assert first.kind == second.kind == "ionization"
    assert first.quantity == second.quantity == "maxwellian_rate"
    assert first.unit == second.unit == "cm3/s"
    assert (first.from_level_id, first.to_level_id) == ("g", "i")
    assert (second.from_level_id, second.to_level_id) == ("i", "j")
    assert first.grid_eV == pytest.approx((1.0, 2.0, 3.0, 5.0))
    assert first.values == pytest.approx((1e-12, 2e-12, 3e-12, 5e-12))
    assert first.values_si() == pytest.approx((1e-18, 2e-18, 3e-18, 5e-18))
    assert len(first.values) == len(first.grid_eV)

    single = adf07_processes_from_parsed(
        parse_adf07(_adf07_single_point_text()),
        endpoints_by_selection={1: ("g", "i")},
        source_id="synthetic-v011a",
    )
    assert single[0].grid_eV == (2.5,)
    assert single[0].values_si() == pytest.approx((4e-19,))

    with pytest.raises(ValueError, match="cover exactly all reaction selections"):
        adf07_processes_from_parsed(
            parsed, endpoints_by_selection={1: ("g", "i")}, source_id="synthetic-v011a",
        )
    mismatched = Adf07Dataset(
        title="SYNTHETIC MALFORMED",
        reactions=(Adf07Reaction(
            selection=1, element="AR", initial_charge=0, final_charge=1,
            ionisation_potential_cm1=1.0, initial_metastable=1, final_metastable=1,
            temperatures_eV=(1.0, 2.0), rate_coefficients_cm3_s=(1e-12,),
        ),),
    )
    with pytest.raises(ValueError, match="equal length"):
        adf07_processes_from_parsed(
            mismatched, endpoints_by_selection={1: ("g", "i")},
            source_id="synthetic-v011a",
        )


def test_adf11_parsed_conversion_log_grids_coordinate_order_and_effective_boundary() -> None:
    parsed = parse_adf11(_adf11_text())
    ionization = adf11_processes_from_parsed(
        parsed,
        kind="ionization",
        endpoints_by_stage={1: ("g", "i"), 2: ("i", "j")},
        source_id="synthetic-v011a",
        uncertainty=KineticUncertainty(kind="relative", value=0.15),
    )
    assert [process.process_id for process in ionization] == ["adf11:Z1", "adf11:Z2"]
    first = ionization[0]
    expected_density = tuple((10.0 ** value) * 1.0e6 for value in (-1.0, -0.5, 0.0, 0.5))
    expected_temperature = tuple(10.0 ** value for value in (0.0, 1.0, 2.0))
    expected_values = tuple(
        10.0 ** value
        for row in parsed.blocks[0].log10_coefficients
        for value in row
    )
    assert first.quantity == "effective_cr_rate"
    assert first.unit == "cm3/s"
    assert first.kind == "ionization" and first.recombination_mechanism is None
    assert first.grid_eV == pytest.approx(expected_temperature)
    assert first.density_grid_m3 == pytest.approx(expected_density)
    assert first.values == pytest.approx(expected_values)
    assert len(first.values) == len(expected_temperature) * len(expected_density) == 12
    # Row-major: temperature outer, density inner; index 4 is the first density of row 1.
    assert first.values[4] == pytest.approx(10.0 ** -7.0)
    assert first.values[0] == pytest.approx(10.0 ** -11.0)
    assert first.values_si()[0] == pytest.approx(1.0e-17)
    assert first.uncertainty == KineticUncertainty(kind="relative", value=0.15)
    assert (first.from_level_id, first.to_level_id) == ("g", "i")

    recombination = adf11_processes_from_parsed(
        parsed,
        kind="recombination",
        endpoints_by_stage={1: ("i", "g"), 2: ("j", "i")},
        source_id="synthetic-v011a",
    )[0]
    assert recombination.kind == "recombination"
    assert recombination.recombination_mechanism == "effective"
    assert recombination.quantity == "effective_cr_rate"

    effective_dataset = _two_state_dataset(first)
    with pytest.raises(ValueError, match="elementary thermal rate"):
        build_coupled_cr_system(
            effective_dataset, process_ids=("adf11:Z1",), radiative_ids=(),
            electron_temperature_eV=1.0, electron_density_m3=1.0,
        )
    with pytest.raises(ValueError, match="cover exactly all parsed stage blocks"):
        adf11_processes_from_parsed(
            parsed, kind="ionization", endpoints_by_stage={1: ("g", "i")},
            source_id="synthetic-v011a",
        )
    malformed_shape = replace(
        parsed, blocks=(
            Adf11Block(
                stage=1, date="01/01/20",
                log10_coefficients=parsed.blocks[0].log10_coefficients[:-1],
            ),
            parsed.blocks[1],
        ),
    )
    with pytest.raises(ValueError, match="rows must match temperature grid length"):
        adf11_processes_from_parsed(
            malformed_shape, kind="ionization",
            endpoints_by_stage={1: ("g", "i"), 2: ("i", "j")},
            source_id="synthetic-v011a",
        )
    overflow = replace(
        parsed, blocks=(
            Adf11Block(
                stage=1, date="01/01/20",
                log10_coefficients=((400.0, 0.0, 0.0, 0.0),) * 3,
            ),
            parsed.blocks[1],
        ),
    )
    with pytest.raises(ValueError, match="not representable|overflows"):
        adf11_processes_from_parsed(
            overflow, kind="ionization",
            endpoints_by_stage={1: ("g", "i"), 2: ("i", "j")},
            source_id="synthetic-v011a",
        )
