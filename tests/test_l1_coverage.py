"""Synthetic L1 coverage contracts; no distributed scientific data are used."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from arspectwin.kinetics.maxwellian_network import maxwellian_deexcitation_coefficient
from arspectwin.kinetics.stepwise_4s4p import stepwise_pair_inventory
from arspectwin.kinetics.temperature_node import (
    assemble_temperature_node,
    assemble_temperature_node_with_coverage,
)
from arspectwin.kinetics.temperature_rate_bundle import (
    MissingPair,
    PairedRate,
    select_rate_records,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)

_TE = 2.0
_ONSET = "zero_onset"


def _atomic() -> AtomicSnapshot:
    source = SourceRecord(
        source_id="synthetic-l1",
        source_version="test-only",
        access_date=date(2026, 12, 3),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    fours = [
        AtomicLevel(
            level_id=f"4s-{label}",
            species="Ar I",
            display_name=label,
            energy_eV=energy,
            degeneracy=2 * j + 1,
            source_id=source.source_id,
            configuration="3s2.3p6.4s",
            j_value=str(j),
        )
        for label, j, energy in (
            ("1s5", 2, 11.54835442),
            ("1s4", 1, 11.62359272),
            ("1s3", 0, 11.72316039),
            ("1s2", 1, 11.82807116),
        )
    ]
    upper = [
        AtomicLevel(
            level_id=f"4p-{index}",
            species="Ar I",
            display_name=f"synthetic 4p {index}",
            energy_eV=12.0 + index * 0.1,
            degeneracy=3,
            source_id=source.source_id,
            configuration="3s2.3p6.4p",
            j_value="1",
        )
        for index in range(10)
    ]
    inventory = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="inventory",
        sources=(source,),
        levels=tuple((*fours, *upper)),
        transitions=(),
    )
    radiative_pairs = stepwise_pair_inventory(inventory)[:29]
    transitions = tuple(
        Transition(
            transition_id=f"radiative-{index}",
            upper_level_id=high,
            lower_level_id=low,
            wavelength_nm=700.0 + index,
            wavelength_medium=WavelengthMedium.AIR,
            einstein_a_s=1e6,
            source_id=source.source_id,
        )
        for index, (low, high) in enumerate(radiative_pairs)
    )
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-l1",
        sources=(source,),
        levels=tuple((*fours, *upper)),
        transitions=transitions,
    )


def _resonance(atomic: AtomicSnapshot) -> AtomicSnapshot:
    source = atomic.sources[0]
    ground = AtomicLevel(
        level_id="ar-i-ground",
        species="Ar I",
        display_name="3s2.3p6 1S J=0",
        energy_eV=0.0,
        degeneracy=1,
        source_id=source.source_id,
        configuration="3s2.3p6",
        term="1S",
        j_value="0",
    )
    resonance_levels = tuple(
        level
        for level in atomic.levels
        if level.configuration == "3s2.3p6.4s" and level.j_value == "1"
    )
    branches = tuple(
        Transition(
            transition_id=f"resonance-{level.level_id}",
            upper_level_id=level.level_id,
            lower_level_id=ground.level_id,
            wavelength_nm=105.0 + index,
            wavelength_medium=WavelengthMedium.VACUUM,
            einstein_a_s=1e6,
            transition_probability_reference="synthetic software fixture",
            source_id=source.source_id,
        )
        for index, level in enumerate(resonance_levels)
    )
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-l1-resonance",
        sources=atomic.sources,
        levels=(ground, *resonance_levels),
        transitions=branches,
    )


def _paired_rate(
    family: str,
    process_id: str,
    lower: AtomicLevel,
    upper: AtomicLevel,
    *,
    ground: bool = False,
) -> PairedRate:
    gap = upper.energy_eV - lower.energy_eV
    lower_weight = 1 if ground else lower.degeneracy
    excitation = 1e-14
    return PairedRate(
        family=family,
        process_id=process_id,
        lower_level_id=lower.level_id,
        upper_level_id=upper.level_id,
        electron_temperature_eV=_TE,
        onset_policy="shared_ground" if ground else _ONSET,
        atomic_gap_eV=gap,
        nominal_threshold_eV=gap,
        lower_degeneracy=lower_weight,
        upper_degeneracy=upper.degeneracy,
        excitation_m3_s=excitation,
        deexcitation_m3_s=maxwellian_deexcitation_coefficient(
            excitation,
            gap_eV=gap,
            temperature_eV=_TE,
            lower_degeneracy=lower_weight,
            upper_degeneracy=upper.degeneracy,
        ),
        origin="saved_fine" if ground else "direct_average",
    )


def _records(atomic: AtomicSnapshot) -> tuple[list[PairedRate], tuple[tuple[str, str], ...]]:
    levels = {level.level_id: level for level in atomic.levels}
    ground = AtomicLevel(
        level_id="ar-i-ground",
        species="Ar I",
        display_name="ground",
        energy_eV=0.0,
        degeneracy=1,
        source_id=atomic.sources[0].source_id,
    )
    rows = [
        _paired_rate("ground", f"ground-{level.level_id}", ground, level, ground=True)
        for level in atomic.levels
    ]
    declared = stepwise_pair_inventory(atomic)[:34]
    rows.extend(
        _paired_rate("stepwise", f"stepwise-{index}", levels[lower], levels[upper])
        for index, (lower, upper) in enumerate(declared)
    )
    fours = sorted(
        (level for level in atomic.levels if level.configuration == "3s2.3p6.4s"),
        key=lambda level: level.energy_eV,
    )
    rows.extend(
        _paired_rate("mixing", f"mixing-{index}", lower, upper)
        for index, (lower, upper) in enumerate(
            (lo, hi) for lo in fours for hi in fours if hi.energy_eV > lo.energy_eV
        )
    )
    return rows, declared


def _select(atomic: AtomicSnapshot, rows: list[PairedRate], declared, **kwargs):
    options = dict(kwargs)
    if options.get("coverage_mode", "strict") == "report_missing":
        options["expected_stepwise_pairs"] = declared
    return select_rate_records(
        rows,
        atomic,
        _TE,
        onset_policy=_ONSET,
        **options,
    )


def test_strict_selection_preserves_frozen_inventory() -> None:
    atomic = _atomic()
    rows, declared = _records(atomic)
    selected = _select(atomic, rows, declared)
    assert (len(selected.ground), len(selected.stepwise), len(selected.mixing)) == (14, 34, 6)
    assert selected.coverage_mode == "strict"
    assert selected.missing_pairs == ()
    assert selected.coverage_basis == "frozen_14_34_6"
    assert selected.expected_stepwise_pairs == declared


def test_report_missing_uses_declared_stepwise_inventory() -> None:
    atomic = _atomic()
    rows, declared = _records(atomic)
    selected = _select(atomic, rows, declared, coverage_mode="report_missing")
    assert selected.missing_pairs == ()
    assert selected.coverage_basis == "declared_stepwise"
    assert selected.expected_stepwise_pairs == declared
    assert len(selected.stepwise) == 34


def test_report_missing_identifies_absent_stepwise_pair_without_zero_fill() -> None:
    atomic = _atomic()
    rows, declared = _records(atomic)
    removed = rows.pop(14)
    selected = _select(atomic, rows, declared, coverage_mode="report_missing")
    assert len(selected.stepwise) == 33
    assert selected.missing_pairs == (
        MissingPair("stepwise", removed.lower_level_id, removed.upper_level_id),
    )
    assert all(coefficient.rate_coefficient_m3_s > 0 for coefficient in selected.stepwise)


def test_report_missing_identifies_absent_mixing_and_ground_pairs() -> None:
    atomic = _atomic()
    rows, declared = _records(atomic)
    mixing = next(row for row in rows if row.family == "mixing")
    ground = next(row for row in rows if row.family == "ground")
    rows.remove(mixing)
    rows.remove(ground)
    selected = _select(atomic, rows, declared, coverage_mode="report_missing")
    assert (
        MissingPair("mixing", mixing.lower_level_id, mixing.upper_level_id)
        in selected.missing_pairs
    )
    assert (
        MissingPair("ground", "ar-i-ground", ground.upper_level_id)
        in selected.missing_pairs
    )


def test_report_missing_defaults_to_full_physical_stepwise_inventory() -> None:
    atomic = _atomic()
    rows, _ = _records(atomic)
    selected = select_rate_records(
        rows, atomic, _TE, onset_policy=_ONSET, coverage_mode="report_missing"
    )
    assert len([pair for pair in selected.missing_pairs if pair.family == "stepwise"]) == 6
    assert selected.coverage_basis == "full_physical"
    assert len(selected.expected_stepwise_pairs) == 40


def test_strict_rejects_declared_stepwise_override() -> None:
    atomic = _atomic()
    rows, declared = _records(atomic)
    with pytest.raises(ValueError, match="only valid in report_missing"):
        _select(atomic, rows, declared, expected_stepwise_pairs=declared)


def test_strict_missing_and_invalid_coverage_mode_are_rejected() -> None:
    atomic = _atomic()
    rows, declared = _records(atomic)
    rows.pop(14)
    with pytest.raises(ValueError, match="14/34/6"):
        _select(atomic, rows, declared)
    with pytest.raises(ValueError, match="coverage_mode"):
        _select(atomic, rows, declared, coverage_mode="invalid")


def test_duplicate_pair_and_detailed_balance_mismatch_are_rejected() -> None:
    atomic = _atomic()
    rows, declared = _records(atomic)
    duplicate = rows.copy()
    duplicate.append(duplicate[14])
    with pytest.raises(ValueError, match="duplicate"):
        _select(atomic, duplicate, declared, coverage_mode="report_missing")
    mismatch = rows.copy()
    mismatch[14] = mismatch[14].model_copy(update={"deexcitation_m3_s": 1e-5})
    with pytest.raises(ValueError, match="detailed balance"):
        _select(atomic, mismatch, declared, coverage_mode="report_missing")


def test_node_coverage_assembly_preserves_strict_139_processes() -> None:
    atomic = _atomic()
    resonance = _resonance(atomic)
    rows, declared = _records(atomic)
    selected = _select(atomic, rows, declared)
    kwargs = dict(
        electron_density_m3=1e16,
        escape_factors={transition.upper_level_id: 0.1 for transition in resonance.transitions},
    )
    strict = assemble_temperature_node(atomic, resonance, selected, **kwargs)
    assembly = assemble_temperature_node_with_coverage(atomic, resonance, selected, **kwargs)
    assert len(strict.active_processes) == 139
    assert assembly.network.active_processes == strict.active_processes
    assert assembly.missing_pairs == ()


def test_node_report_mode_returns_reduced_network_and_missing_pairs() -> None:
    atomic = _atomic()
    resonance = _resonance(atomic)
    rows, declared = _records(atomic)
    removed = rows.pop(14)
    selected = _select(atomic, rows, declared, coverage_mode="report_missing")
    assembly = assemble_temperature_node_with_coverage(
        atomic,
        resonance,
        selected,
        electron_density_m3=1e16,
        escape_factors={transition.upper_level_id: 0.1 for transition in resonance.transitions},
    )
    assert len(assembly.network.active_processes) == 137
    assert assembly.missing_pairs == (
        MissingPair("stepwise", removed.lower_level_id, removed.upper_level_id),
    )
    with pytest.raises(ValueError, match="strict complete selection"):
        assemble_temperature_node(
            atomic,
            resonance,
            selected,
            electron_density_m3=1e16,
            escape_factors={transition.upper_level_id: 0.1 for transition in resonance.transitions},
        )


def test_node_report_mode_still_requires_ground_coverage() -> None:
    atomic = _atomic()
    resonance = _resonance(atomic)
    rows, declared = _records(atomic)
    rows.remove(next(row for row in rows if row.family == "ground"))
    selected = _select(atomic, rows, declared, coverage_mode="report_missing")
    with pytest.raises(ValueError, match="ground excitation coverage"):
        assemble_temperature_node_with_coverage(
            atomic,
            resonance,
            selected,
            electron_density_m3=1e16,
            escape_factors={transition.upper_level_id: 0.1 for transition in resonance.transitions},
        )


def test_node_rejects_forged_empty_missing_pair_report() -> None:
    atomic = _atomic()
    resonance = _resonance(atomic)
    rows, declared = _records(atomic)
    selected = _select(atomic, rows, declared, coverage_mode="report_missing")
    forged = replace(selected, stepwise=(), mixing=(), missing_pairs=())
    with pytest.raises(ValueError, match="missing-pair coverage"):
        assemble_temperature_node_with_coverage(
            atomic,
            resonance,
            forged,
            electron_density_m3=1e16,
            escape_factors={transition.upper_level_id: 0.1 for transition in resonance.transitions},
        )
