"""Typed Maxwellian coefficient selections, not CR solves or provenance certification.

Bare dictionaries are numerical inputs. The artifact workflow validates actual
source bytes and atomic bindings before calling these helpers.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import Field

from arspectwin.atomic.lxcat import MappedGroundExcitation
from arspectwin.kinetics.electron_average import (
    ElectronRateAverage,
    EnergyProbabilityDensity,
    average_excitation_rate,
    maxwellian_reference,
)
from arspectwin.kinetics.maxwellian_network import (
    GroundExcitationCoefficient,
    maxwellian_deexcitation_coefficient,
)
from arspectwin.kinetics.mixing_4s import Mapped4sMixing, MixingCoefficient, map_4s_mixing
from arspectwin.kinetics.ngfsrdw_stepwise import (
    MappedStepwiseCrossSection,
    NGFSRDWRateAverage,
    OnsetPolicy,
    average_ngfsrdw_maxwellian,
    map_ngfsrdw_processes,
)
from arspectwin.kinetics.stepwise_4s4p import (
    StepwiseExcitationCoefficient,
    stepwise_pair_inventory,
    validate_stepwise_coefficients,
)
from arspectwin.schemas import AtomicSnapshot, StrictModel

Positive = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]
Weight = Annotated[int, Field(strict=True, ge=1)]


class PairedRate(StrictModel):
    family: Literal["ground", "stepwise", "mixing"]
    process_id: str = Field(min_length=1)
    lower_level_id: str = Field(min_length=1)
    upper_level_id: str = Field(min_length=1)
    electron_temperature_eV: Positive
    onset_policy: Literal["shared_ground", "zero_onset", "clipped_table"]
    atomic_gap_eV: Positive
    nominal_threshold_eV: Positive
    lower_degeneracy: Weight
    upper_degeneracy: Weight
    excitation_m3_s: Positive
    deexcitation_m3_s: Positive
    origin: Literal["saved_fine", "direct_average"]


def average_maxwellian_ground_rates(
    mapped: tuple[MappedGroundExcitation, ...],
    atomic: AtomicSnapshot,
    temperature_eV: float,
) -> tuple[PairedRate, ...]:
    """Compute exact Maxwellian ground excitation/deexcitation pairs from LXCat Puech tables."""

    max_energy_eV = min(process.energy_eV[-1] for process in mapped)
    distribution = maxwellian_reference(temperature_eV, max_energy_eV=max_energy_eV, points=4001)
    levels = {level.level_id: level for level in atomic.levels}
    rates: list[PairedRate] = []
    for process in mapped:
        level = levels[process.atomic_level_id]
        averaged = average_excitation_rate(process, distribution, max_uncovered_probability=1e-6)
        forward = averaged.rate_coefficient_m3_s
        reverse = maxwellian_deexcitation_coefficient(
            forward,
            gap_eV=level.energy_eV,
            temperature_eV=temperature_eV,
            lower_degeneracy=1,
            upper_degeneracy=level.degeneracy,
        )
        rates.append(
            PairedRate(
                family="ground",
                process_id=process.process_id,
                lower_level_id="ar-i-ground",
                upper_level_id=level.level_id,
                electron_temperature_eV=temperature_eV,
                onset_policy="shared_ground",
                atomic_gap_eV=level.energy_eV,
                nominal_threshold_eV=process.threshold_eV,
                lower_degeneracy=1,
                upper_degeneracy=level.degeneracy,
                excitation_m3_s=forward,
                deexcitation_m3_s=reverse,
                origin="direct_average",
            )
        )
    return tuple(rates)


CoverageMode = Literal["strict", "report_missing"]


@dataclass(frozen=True)
class MissingPair:
    family: Literal["ground", "stepwise", "mixing"]
    lower_level_id: str
    upper_level_id: str


def _temperature(value: float) -> None:
    if isinstance(value, bool) or not math.isfinite(value) or value <= 0:
        raise ValueError("positive finite exact electron temperature required")


def reuse_ground_rates(
    saved: dict[str, Any], atomic: AtomicSnapshot, temperature_eV: float
) -> tuple[PairedRate, ...]:
    """Read exact fine-grid ground rates; never interpolate or integrate again."""
    _temperature(temperature_eV)
    if (
        saved.get("model") != "assumed_Maxwellian_reference_not_BOLSIG"
        or saved.get("rate_axis") != "electron_temperature_eV"
        or saved.get("rate_unit") != "m3/s"
        or saved.get("reduced_field_Td") is not None
        or saved.get("atomic_snapshot_id") != atomic.snapshot_id
        or saved.get("EEDF_points") != [2001, 4001]
    ):
        raise ValueError("matching fine-grid Maxwellian ground reference metadata required")
    rows = [r for r in saved["rows"] if r["electron_temperature_eV"] == temperature_eV]
    levels = {level.level_id: level for level in atomic.levels}
    if (
        len(rows) != len(levels)
        or {r["atomic_level_id"] for r in rows} != set(levels)
        or len({r["process_id"] for r in rows}) != len(rows)
    ):
        raise ValueError("exact temperature and complete unique ground rows required")
    result = []
    for r in rows:
        level = levels[r["atomic_level_id"]]
        threshold = r["threshold_eV"]
        forward = r["rate_coefficient_m3_s"]
        if (
            isinstance(forward, bool)
            or not math.isfinite(forward)
            or forward <= 0
            or isinstance(threshold, bool)
            or not math.isfinite(threshold)
            or threshold <= 0
            or abs(threshold - level.energy_eV) > 0.01
        ):
            raise ValueError("positive ground coefficient and matching nominal threshold required")
        reverse = maxwellian_deexcitation_coefficient(
            forward,
            gap_eV=level.energy_eV,
            temperature_eV=temperature_eV,
            lower_degeneracy=1,
            upper_degeneracy=level.degeneracy,
        )
        result.append(
            PairedRate(
                family="ground",
                process_id=r["process_id"],
                lower_level_id="ar-i-ground",
                upper_level_id=level.level_id,
                electron_temperature_eV=temperature_eV,
                onset_policy="shared_ground",
                atomic_gap_eV=level.energy_eV,
                nominal_threshold_eV=threshold,
                lower_degeneracy=1,
                upper_degeneracy=level.degeneracy,
                excitation_m3_s=forward,
                deexcitation_m3_s=reverse,
                origin="saved_fine",
            )
        )
    return tuple(result)


def rate_from_eedf(
    mapped: MappedGroundExcitation | MappedStepwiseCrossSection | Mapped4sMixing,
    distribution: EnergyProbabilityDensity,
    *,
    max_uncovered_probability: float = 1e-6,
) -> ElectronRateAverage:
    """Average a mapped ground, stepwise or mixing cross section over an explicit PDF."""

    return average_excitation_rate(
        mapped,
        distribution,
        max_uncovered_probability=max_uncovered_probability,
    )


def average_excited_rate(
    mapped: MappedStepwiseCrossSection | Mapped4sMixing,
    atomic: AtomicSnapshot,
    temperature_eV: float,
    *,
    onset_policy: OnsetPolicy,
) -> tuple[PairedRate, NGFSRDWRateAverage]:
    """Use the frozen NGFSRDW integral and derive the inverse at the exact Te."""
    _temperature(temperature_eV)
    family: Literal["stepwise", "mixing"]
    canonical: MappedStepwiseCrossSection | Mapped4sMixing
    if isinstance(mapped, MappedStepwiseCrossSection):
        canonical = map_ngfsrdw_processes((mapped.process,), atomic)[0]
        family = "stepwise"
    elif isinstance(mapped, Mapped4sMixing):
        canonical = map_4s_mixing((mapped.process,), atomic)[0]
        family = "mixing"
    else:
        raise ValueError("explicit mapped stepwise or mixing cross section required")
    if canonical != mapped:
        raise ValueError("mapped state/energy/threshold identity mismatch")
    rate = average_ngfsrdw_maxwellian(mapped.process, temperature_eV, onset_policy=onset_policy)
    levels = {level.level_id: level for level in atomic.levels}
    lo, hi = levels[mapped.lower_level_id], levels[mapped.upper_level_id]
    reverse = maxwellian_deexcitation_coefficient(
        rate.rate_coefficient_m3_s,
        gap_eV=mapped.atomic_gap_eV,
        temperature_eV=temperature_eV,
        lower_degeneracy=lo.degeneracy,
        upper_degeneracy=hi.degeneracy,
    )
    assert mapped.process.threshold_eV is not None
    return PairedRate(
        family=family,
        process_id=mapped.process.process_id,
        lower_level_id=lo.level_id,
        upper_level_id=hi.level_id,
        electron_temperature_eV=temperature_eV,
        onset_policy=onset_policy,
        atomic_gap_eV=mapped.atomic_gap_eV,
        nominal_threshold_eV=mapped.process.threshold_eV,
        lower_degeneracy=lo.degeneracy,
        upper_degeneracy=hi.degeneracy,
        excitation_m3_s=rate.rate_coefficient_m3_s,
        deexcitation_m3_s=reverse,
        origin="direct_average",
    ), rate


@dataclass(frozen=True)
class TemperatureRateSelection:
    electron_temperature_eV: float
    onset_policy: OnsetPolicy
    ground: tuple[GroundExcitationCoefficient, ...]
    stepwise: tuple[StepwiseExcitationCoefficient, ...]
    mixing: tuple[MixingCoefficient, ...]
    coverage_mode: CoverageMode = "strict"
    missing_pairs: tuple[MissingPair, ...] = ()
    coverage_basis: Literal["frozen_14_34_6", "declared_stepwise", "full_physical"] = (
        "frozen_14_34_6"
    )
    expected_stepwise_pairs: tuple[tuple[str, str], ...] = ()


def recompute_missing_pairs(
    atomic: AtomicSnapshot, selection: TemperatureRateSelection
) -> tuple[MissingPair, ...]:
    """Recompute coverage from the atomic inventory and supplied coefficients."""

    levels = {level.level_id: level for level in atomic.levels}
    ground_targets = {record.level_id for record in selection.ground}
    if selection.coverage_basis == "full_physical":
        expected_stepwise = tuple(stepwise_pair_inventory(atomic))
    elif selection.coverage_basis in ("frozen_14_34_6", "declared_stepwise"):
        expected_stepwise = selection.expected_stepwise_pairs
    else:
        raise ValueError("unknown coverage basis")
    inventory = set(stepwise_pair_inventory(atomic))
    if len(expected_stepwise) != len(set(expected_stepwise)) or not set(
        expected_stepwise
    ) <= inventory:
        raise ValueError("invalid declared stepwise inventory")
    selected_stepwise = {
        (record.lower_level_id, record.upper_level_id) for record in selection.stepwise
    }
    fours = [level for level in atomic.levels if ".4s" in (level.configuration or "")]
    expected_mixing = {
        (lo.level_id, hi.level_id) for lo in fours for hi in fours if lo.energy_eV < hi.energy_eV
    }
    selected_mixing = {
        (record.lower_level_id, record.upper_level_id) for record in selection.mixing
    }
    missing: list[MissingPair] = [
        MissingPair("ground", "ar-i-ground", level_id)
        for level_id in levels
        if level_id not in ground_targets
    ]
    missing.extend(
        MissingPair("stepwise", lower, upper)
        for lower, upper in expected_stepwise
        if (lower, upper) not in selected_stepwise
    )
    missing.extend(
        MissingPair("mixing", lower, upper)
        for lower, upper in sorted(expected_mixing)
        if (lower, upper) not in selected_mixing
    )
    return tuple(missing)


def select_rate_records(
    records: list[PairedRate],
    atomic: AtomicSnapshot,
    temperature_eV: float,
    *,
    onset_policy: OnsetPolicy,
    coverage_mode: CoverageMode = "strict",
    expected_stepwise_pairs: Sequence[tuple[str, str]] | None = None,
) -> TemperatureRateSelection:
    """Select exact Te/onset and validate paired coefficients; no ne scaling.

    ``strict`` preserves the frozen 14 ground + 34 declared stepwise + 6 mixing
    contract. ``report_missing`` accepts declared subsets and reports absent
    physical pairs without filling them. Stepwise coverage defaults to the full
    4s/4p inventory unless an explicit declared inventory is supplied.
    """
    _temperature(temperature_eV)
    if onset_policy not in ("zero_onset", "clipped_table"):
        raise ValueError("explicit supported onset required")
    if coverage_mode not in ("strict", "report_missing"):
        raise ValueError("coverage_mode must be strict or report_missing")
    if coverage_mode == "strict" and expected_stepwise_pairs is not None:
        raise ValueError("expected_stepwise_pairs is only valid in report_missing mode")
    selected = [
        PairedRate.model_validate(r.model_dump())
        for r in records
        if r.electron_temperature_eV == temperature_eV
        and r.onset_policy in ("shared_ground", onset_policy)
    ]
    process_ids = [r.process_id for r in selected]
    pair_keys = [(r.family, r.lower_level_id, r.upper_level_id) for r in selected]
    if len(process_ids) != len(set(process_ids)) or len(pair_keys) != len(set(pair_keys)):
        raise ValueError("duplicate process identifier or state pair")
    by_family = {
        family: [r for r in selected if r.family == family]
        for family in ("ground", "stepwise", "mixing")
    }
    if coverage_mode == "strict" and (
        [len(by_family[f]) for f in by_family] != [14, 34, 6]
        or len(selected) != 54
    ):
        raise ValueError("exact temperature/onset and unique14/34/6 pair inventory required")
    levels = {level.level_id: level for level in atomic.levels}
    ground_targets = {r.upper_level_id for r in by_family["ground"]}
    if not ground_targets <= set(levels):
        raise ValueError("unknown upper level")
    if coverage_mode == "strict" and ground_targets != set(levels):
        raise ValueError("complete ground target inventory required")
    for r in selected:
        if r.upper_level_id not in levels:
            raise ValueError("unknown upper level")
        hi = levels[r.upper_level_id]
        if r.family == "ground":
            if (r.lower_level_id, r.lower_degeneracy, r.onset_policy, r.origin) != (
                "ar-i-ground",
                1,
                "shared_ground",
                "saved_fine",
            ):
                raise ValueError("ground coefficient identity mismatch")
            energy, weight = 0.0, 1
        else:
            if (
                r.lower_level_id not in levels
                or r.onset_policy != onset_policy
                or r.origin != "direct_average"
            ):
                raise ValueError("excited coefficient identity mismatch")
            lo = levels[r.lower_level_id]
            energy, weight = lo.energy_eV, lo.degeneracy
        gap = hi.energy_eV - energy
        if (
            abs(gap - r.atomic_gap_eV) > 1e-8
            or (weight, hi.degeneracy) != (r.lower_degeneracy, r.upper_degeneracy)
            or abs(r.nominal_threshold_eV - gap) > (0.01 if r.family == "ground" else 0.002)
        ):
            raise ValueError("atomic gap,weight or nominal threshold mismatch")
        expected = maxwellian_deexcitation_coefficient(
            r.excitation_m3_s,
            gap_eV=gap,
            temperature_eV=temperature_eV,
            lower_degeneracy=weight,
            upper_degeneracy=hi.degeneracy,
        )
        if not math.isclose(expected, r.deexcitation_m3_s, rel_tol=1e-10, abs_tol=0):
            raise ValueError("new-temperature detailed balance mismatch")
    ground = tuple(
        GroundExcitationCoefficient(
            r.process_id, r.upper_level_id, r.nominal_threshold_eV, r.excitation_m3_s
        )
        for r in by_family["ground"]
    )
    stepwise = tuple(
        StepwiseExcitationCoefficient(
            r.process_id, r.lower_level_id, r.upper_level_id, r.atomic_gap_eV, r.excitation_m3_s
        )
        for r in by_family["stepwise"]
    )
    if stepwise:
        validate_stepwise_coefficients(atomic, stepwise, coverage_mode="declared_subset")
    elif coverage_mode == "report_missing":
        stepwise_pair_inventory(atomic)
    else:
        raise ValueError("nonempty explicitly subset/complete stepwise input required")
    mixing = tuple(
        MixingCoefficient(
            r.process_id, r.lower_level_id, r.upper_level_id, r.atomic_gap_eV, r.excitation_m3_s
        )
        for r in by_family["mixing"]
    )
    fours = [level for level in atomic.levels if ".4s" in (level.configuration or "")]
    expected_mixing = {
        (lo.level_id, hi.level_id) for lo in fours for hi in fours if lo.energy_eV < hi.energy_eV
    }
    mixing_pairs = {(r.lower_level_id, r.upper_level_id) for r in mixing}
    if len(fours) != 4 or not mixing_pairs <= expected_mixing:
        raise ValueError("complete six4s mixing pairs required")
    if coverage_mode == "strict" and mixing_pairs != expected_mixing:
        raise ValueError("complete six4s mixing pairs required")
    if coverage_mode == "strict":
        missing_pairs: tuple[MissingPair, ...] = ()
    else:
        if expected_stepwise_pairs is None:
            expected_stepwise = tuple(stepwise_pair_inventory(atomic))
        else:
            expected_stepwise = tuple(expected_stepwise_pairs)
            if len(expected_stepwise) != len(set(expected_stepwise)):
                raise ValueError("declared stepwise inventory contains duplicate state pairs")
            inventory = set(stepwise_pair_inventory(atomic))
            if not set(expected_stepwise) <= inventory:
                raise ValueError("declared stepwise inventory contains unknown state pairs")
        selected_stepwise = {(r.lower_level_id, r.upper_level_id) for r in stepwise}
        missing: list[MissingPair] = [
            MissingPair("ground", "ar-i-ground", level_id)
            for level_id in levels
            if level_id not in ground_targets
        ]
        missing.extend(
            MissingPair("stepwise", lower, upper)
            for lower, upper in expected_stepwise
            if (lower, upper) not in selected_stepwise
        )
        missing.extend(
            MissingPair("mixing", lower, upper)
            for lower, upper in sorted(expected_mixing)
            if (lower, upper) not in mixing_pairs
        )
        missing_pairs = tuple(missing)
    if coverage_mode == "strict":
        coverage_basis: Literal["frozen_14_34_6", "declared_stepwise", "full_physical"] = (
            "frozen_14_34_6"
        )
        expected_stepwise_stored = tuple(
            (record.lower_level_id, record.upper_level_id) for record in stepwise
        )
    elif expected_stepwise_pairs is None:
        coverage_basis = "full_physical"
        expected_stepwise_stored = tuple(stepwise_pair_inventory(atomic))
    else:
        coverage_basis = "declared_stepwise"
        expected_stepwise_stored = tuple(expected_stepwise_pairs)
    return TemperatureRateSelection(
        electron_temperature_eV=temperature_eV,
        onset_policy=onset_policy,
        ground=ground,
        stepwise=stepwise,
        mixing=mixing,
        coverage_mode=coverage_mode,
        missing_pairs=missing_pairs,
        coverage_basis=coverage_basis,
        expected_stepwise_pairs=expected_stepwise_stored,
    )


def build_maxwellian_temperature_rate_selection(
    *,
    atomic: AtomicSnapshot,
    ground_mapped: tuple[MappedGroundExcitation, ...],
    stepwise_mapped: tuple[MappedStepwiseCrossSection, ...],
    mixing_mapped: tuple[Mapped4sMixing, ...],
    electron_temperature_eV: float,
    onset_policy: OnsetPolicy,
) -> TemperatureRateSelection:
    """Build the authoritative 14+34+6 Maxwellian rate selection at one electron temperature.

    Shared by steady Maxwellian M2 CR (``simulate.m2_forward``) and stiff transient
    Maxwellian CR provider construction (``kinetics.transient_cr``) so both models use
    identical electron-impact rate integration and stepwise coverage validation.
    """
    te = electron_temperature_eV
    ground_rows = average_maxwellian_ground_rates(ground_mapped, atomic, te)
    stepwise_rows = [
        average_excited_rate(item, atomic, te, onset_policy=onset_policy)[0]
        for item in stepwise_mapped
    ]
    mixing_rows = [
        average_excited_rate(item, atomic, te, onset_policy=onset_policy)[0]
        for item in mixing_mapped
    ]
    ground_coeffs = tuple(
        GroundExcitationCoefficient(
            r.process_id, r.upper_level_id, r.nominal_threshold_eV, r.excitation_m3_s
        )
        for r in ground_rows
    )
    stepwise_coeffs = tuple(
        StepwiseExcitationCoefficient(
            r.process_id,
            r.lower_level_id,
            r.upper_level_id,
            r.atomic_gap_eV,
            r.excitation_m3_s,
        )
        for r in stepwise_rows
    )
    validate_stepwise_coefficients(atomic, stepwise_coeffs, coverage_mode="declared_subset")
    mixing_coeffs = tuple(
        MixingCoefficient(
            r.process_id,
            r.lower_level_id,
            r.upper_level_id,
            r.atomic_gap_eV,
            r.excitation_m3_s,
        )
        for r in mixing_rows
    )
    return TemperatureRateSelection(
        electron_temperature_eV=te,
        onset_policy=onset_policy,
        ground=ground_coeffs,
        stepwise=stepwise_coeffs,
        mixing=mixing_coeffs,
        coverage_mode="strict",
        missing_pairs=(),
        coverage_basis="frozen_14_34_6",
        expected_stepwise_pairs=tuple(
            (c.lower_level_id, c.upper_level_id) for c in stepwise_coeffs
        ),
    )
