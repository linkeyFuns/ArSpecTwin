"""Synthetic fixture tests for V0.10-F cross-format adapter skeletons."""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from arspectwin.atomic.kinetic_adapters import (
    adf04_process,
    adf07_ionization_process,
    adf11_effective_process,
    lxcat_cross_section_process,
)
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticSpecies,
)
from arspectwin.atomic.lxcat import (
    LXCatCollisionType,
    LXCatCrossSectionProcess,
    parse_lxcat_cross_sections,
)
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, LicenseStatus, SourceRecord

SYNTHETIC_LXCAT = """\
LXCat, synthetic fixture only
DATABASE: synthetic V0.10-F adapter fixture
EXCITATION
Ar(test.g) -> Ar(test.e)
 1.000000e+0
PROCESS: E + Ar(test.g) -> E + Ar(test.e), Excitation
COLUMNS: Energy (eV) | Cross section (m2)
-----------------------------
 1.000000e+0 0.000000e+0
 2.000000e+0 1.000000e-20
-----------------------------
"""


def test_adf04_effective_collision_strength_and_rate_profiles() -> None:
    strength = adf04_process(
        process_id="adf04-excitation", from_level_id="g", to_level_id="e",
        kind="excitation", quantity="effective_collision_strength", unit="1",
        temperature_eV=(0.5, 1.0, 2.0), values=(0.1, 0.3, 0.5),
        source_id="synthetic-adf04",
    )
    assert strength.quantity == "effective_collision_strength"
    assert strength.axis == "electron_temperature_eV"
    assert strength.unit == "1"
    rate = adf04_process(
        process_id="adf04-rate", from_level_id="g", to_level_id="e",
        kind="deexcitation", quantity="maxwellian_rate", unit="cm3/s",
        temperature_eV=(0.5, 1.0), values=(1.0, 2.0), source_id="synthetic-adf04",
    )
    assert rate.kind == "deexcitation"
    assert rate.values_si() == pytest.approx((1.0e-6, 2.0e-6))

    with pytest.raises(ValueError, match="unit '1'"):
        adf04_process(
            process_id="bad-unit", from_level_id="g", to_level_id="e",
            kind="excitation", quantity="effective_collision_strength", unit="cm3/s",
            temperature_eV=(0.5, 1.0), values=(0.1, 0.3), source_id="synthetic-adf04",
        )
    with pytest.raises(ValueError, match="strictly"):
        adf04_process(
            process_id="bad-grid", from_level_id="g", to_level_id="e",
            kind="excitation", quantity="effective_collision_strength", unit="1",
            temperature_eV=(1.0, 1.0), values=(0.1, 0.3), source_id="synthetic-adf04",
        )
    with pytest.raises(ValueError, match="at least two"):
        adf04_process(
            process_id="short-grid", from_level_id="g", to_level_id="e",
            kind="excitation", quantity="effective_collision_strength", unit="1",
            temperature_eV=(1.0,), values=(0.1,), source_id="synthetic-adf04",
        )


def test_adf07_ionization_profile_and_unit_conversion() -> None:
    process = adf07_ionization_process(
        process_id="adf07-ionization", from_level_id="g", to_level_id="ion",
        temperature_eV=(0.5, 1.0, 2.0), values=(1.0e-13, 2.0e-13, 5.0e-13),
        unit="cm3/s", source_id="synthetic-adf07",
    )
    assert process.kind == "ionization"
    assert process.quantity == "maxwellian_rate"
    assert process.values_si() == pytest.approx((1.0e-19, 2.0e-19, 5.0e-19))
    si = adf07_ionization_process(
        process_id="adf07-si", from_level_id="g", to_level_id="ion",
        temperature_eV=(0.5, 1.0), values=(1.0e-19, 2.0e-19), unit="m3/s",
        source_id="synthetic-adf07",
    )
    assert si.values_si() == pytest.approx((1.0e-19, 2.0e-19))
    with pytest.raises((ValueError, ValidationError)):
        adf07_ionization_process(
            process_id="negative", from_level_id="g", to_level_id="ion",
            temperature_eV=(0.5, 1.0), values=(-1.0, 2.0), source_id="synthetic-adf07",
        )


def test_adf11_log_grid_layout_and_unit_conversion() -> None:
    process = adf11_effective_process(
        process_id="adf11-scd", from_level_id="g", to_level_id="ion",
        kind="ionization", log_density_cm3=(10.0, 11.0, 12.0),
        log_temperature_eV=(-1.0, 0.0, 1.0),
        coefficients_cm3_s=((1.0, 2.0, 3.0), (4.0, 5.0, 6.0), (7.0, 8.0, 9.0)),
        source_id="synthetic-adf11",
    )
    assert process.quantity == "effective_cr_rate"
    assert process.kind == "ionization"
    assert process.recombination_mechanism is None
    recombination = adf11_effective_process(
        process_id="adf11-acd", from_level_id="ion", to_level_id="g",
        kind="recombination", log_density_cm3=(10.0, 11.0),
        log_temperature_eV=(-1.0, 0.0),
        coefficients_cm3_s=((1.0, 2.0), (3.0, 4.0)), source_id="synthetic-adf11",
    )
    assert recombination.recombination_mechanism == "effective"
    assert process.grid_eV == pytest.approx((0.1, 1.0, 10.0))
    assert process.density_grid_m3 == pytest.approx((1.0e16, 1.0e17, 1.0e18))
    assert process.values == pytest.approx((1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0))
    assert process.values_si()[0] == pytest.approx(1.0e-6)

    with pytest.raises(ValueError, match="one row per temperature"):
        adf11_effective_process(
            process_id="bad-rows", from_level_id="g", to_level_id="ion",
            kind="recombination", log_density_cm3=(10.0, 11.0),
            log_temperature_eV=(-1.0, 0.0),
            coefficients_cm3_s=((1.0, 2.0),), source_id="synthetic-adf11",
        )
    with pytest.raises(ValueError, match="row length"):
        adf11_effective_process(
            process_id="bad-cols", from_level_id="g", to_level_id="ion",
            kind="recombination", log_density_cm3=(10.0, 11.0),
            log_temperature_eV=(-1.0, 0.0),
            coefficients_cm3_s=((1.0,), (2.0,)), source_id="synthetic-adf11",
        )
    with pytest.raises(ValueError, match="strictly"):
        adf11_effective_process(
            process_id="bad-temp", from_level_id="g", to_level_id="ion",
            kind="ionization", log_density_cm3=(10.0, 11.0),
            log_temperature_eV=(0.0, 0.0),
            coefficients_cm3_s=((1.0, 2.0), (3.0, 4.0)), source_id="synthetic-adf11",
        )


def test_lxcat_synthetic_cross_section_bridge_and_dataset_roundtrip() -> None:
    parsed = parse_lxcat_cross_sections(SYNTHETIC_LXCAT)
    lxcat_process = parsed.processes[0]
    assert lxcat_process.collision_type is LXCatCollisionType.EXCITATION
    process = lxcat_cross_section_process(
        lxcat_process, process_id="lxcat-excitation",
        from_level_id="g", to_level_id="e", source_id="synthetic-lxcat",
    )
    assert process.quantity == "cross_section"
    assert process.unit == "m2"
    assert process.axis == "electron_energy_eV"
    assert process.grid_eV == (1.0, 2.0)
    assert process.values == (0.0, 1.0e-20)

    elastic = LXCatCrossSectionProcess(
        process_id="elastic", collision_type=LXCatCollisionType.ELASTIC,
        target="Ar", threshold_eV=0.0, energy_eV=(1.0, 2.0),
        cross_section_m2=(1.0, 2.0), metadata={},
    )
    with pytest.raises(ValueError, match="unsupported LXCat collision type"):
        lxcat_cross_section_process(
            elastic, process_id="elastic", from_level_id="g", to_level_id="g",
            source_id="synthetic-lxcat",
        )

    dataset = AtomicKineticDataset(
        schema_version="atomic-kinetics/1", origin="synthetic",
        species=(KineticSpecies(
            species_id="synthetic-He", element="He", atomic_number=2, charge=0,
        ),),
        snapshot=AtomicSnapshot(
            schema_version="1.0.0", snapshot_id="synthetic-only",
            sources=(SourceRecord(
                source_id="synthetic-lxcat", source_version="1", access_date=date(2000, 1, 1),
                source_hash="sha256:" + "a" * 64, license_status=LicenseStatus.REVIEWED,
            ),),
            levels=(
                AtomicLevel(
                    level_id="g", species="synthetic-He", energy_eV=0.0, degeneracy=1,
                    display_name="g", source_id="synthetic-lxcat",
                ),
                AtomicLevel(
                    level_id="e", species="synthetic-He", energy_eV=1.0, degeneracy=3,
                    display_name="e", source_id="synthetic-lxcat",
                ),
            ),
            transitions=(),
        ),
        processes=(process,),
    )
    assert dataset.processes[0].process_id == "lxcat-excitation"
