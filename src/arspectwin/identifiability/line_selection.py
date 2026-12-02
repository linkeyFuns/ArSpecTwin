"""Pre-experiment M1 line-set design audit, conditional on atomic and ILSF inputs.

Branch lines from one upper level are not independent excitation-energy samples. The
dimensionless energy span is a nominal Boltzmann-slope lever, not an uncertainty or an
experimental accuracy estimate. Instrument proximity ratios are geometry diagnostics,
not a claim that lines have been experimentally resolved.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.schemas import AtomicSnapshot, SourceRecord, Transition


@dataclass(frozen=True)
class AdjacentM1LinePair:
    shorter_wavelength_transition_id: str
    longer_wavelength_transition_id: str
    separation_m: float
    local_ilsf_fwhm_m: float
    local_pixel_width_m: float
    separation_over_local_ilsf_fwhm: float
    separation_over_local_pixel_width: float


@dataclass(frozen=True)
class M1LineSelectionAudit:
    snapshot_id: str
    instrument_model_id: str
    source_records: tuple[SourceRecord, ...]
    line_count: int
    unique_upper_level_count: int
    distinct_upper_energy_count: int
    independent_energy_contrast_count: int
    branching_redundancy_count: int
    branch_families: tuple[tuple[str, tuple[str, ...]], ...]
    upper_energy_min_eV: float
    upper_energy_max_eV: float
    upper_energy_span_eV: float
    reference_excitation_temperature_eV: float
    energy_span_over_reference_excitation_temperature: float
    temperature_contrast_status: Literal[
        "available_nominal_model_only", "unavailable_single_upper_energy"
    ]
    adjacent_pairs: tuple[AdjacentM1LinePair, ...]
    closest_adjacent_pair: AdjacentM1LinePair | None
    adjacent_pairs_closer_than_one_fwhm: int


def audit_m1_line_selection(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    instrument: GeneralSpectrometerModel,
    *,
    reference_excitation_temperature_eV: float,
) -> M1LineSelectionAudit:
    """Count independent upper-energy samples and inspect nominal line spacing.

    All wavelength calculations use metres. The reference excitation temperature is
    explicit and must never be interpreted as electron temperature. The supplied
    instrument is a calculation context, not evidence of calibration.
    """

    if (
        not np.isfinite(reference_excitation_temperature_eV)
        or reference_excitation_temperature_eV <= 0.0
    ):
        raise ValueError("reference excitation temperature must be positive and finite")
    if not transitions:
        raise ValueError("line selection must contain at least one transition")
    by_id = {transition.transition_id: transition for transition in snapshot.transitions}
    identifiers = [transition.transition_id for transition in transitions]
    if len(set(identifiers)) != len(identifiers) or any(
        by_id.get(transition.transition_id) != transition for transition in transitions
    ):
        raise ValueError("selected transitions must be unique members of the atomic snapshot")
    if any(
        transition.wavelength_medium != instrument.wavelength_medium
        for transition in transitions
    ):
        raise ValueError("line and instrument wavelength medium must match")

    ordered = tuple(sorted(transitions, key=lambda line: (line.wavelength_nm, line.transition_id)))
    centers_m = np.array([line.wavelength_nm * 1e-9 for line in ordered], dtype=np.float64)
    if (
        np.any(centers_m <= instrument.pixel_edges_m[0])
        or np.any(centers_m >= instrument.pixel_edges_m[-1])
        or np.any(centers_m < instrument.ilsf_wavelength_m[0])
        or np.any(centers_m > instrument.ilsf_wavelength_m[-1])
    ):
        raise ValueError("selected line is outside the instrument pixel and ILSF domain")

    levels = {level.level_id: level for level in snapshot.levels}
    groups: dict[str, list[str]] = {}
    for line in transitions:
        groups.setdefault(line.upper_level_id, []).append(line.transition_id)
    energies_eV = np.array(
        [levels[level_id].energy_eV for level_id in groups], dtype=np.float64
    )
    distinct = len(set(energies_eV.tolist()))
    span_eV = float(np.max(energies_eV) - np.min(energies_eV))
    families = tuple(sorted(
        (level_id, tuple(sorted(line_ids)))
        for level_id, line_ids in groups.items() if len(line_ids) > 1
    ))

    pixel_widths_m = np.diff(instrument.pixel_edges_m)
    pairs: list[AdjacentM1LinePair] = []
    for shorter, longer, left_m, right_m in zip(
        ordered[:-1], ordered[1:], centers_m[:-1], centers_m[1:], strict=True
    ):
        midpoint_m = float(0.5 * (left_m + right_m))
        local_fwhm_m = float(np.interp(
            midpoint_m, instrument.ilsf_wavelength_m, instrument.ilsf_fwhm_m
        ))
        pixel_index = int(np.searchsorted(instrument.pixel_edges_m, midpoint_m, side="right") - 1)
        local_pixel_width_m = float(pixel_widths_m[pixel_index])
        separation_m = float(right_m - left_m)
        pairs.append(AdjacentM1LinePair(
            shorter_wavelength_transition_id=shorter.transition_id,
            longer_wavelength_transition_id=longer.transition_id,
            separation_m=separation_m,
            local_ilsf_fwhm_m=local_fwhm_m,
            local_pixel_width_m=local_pixel_width_m,
            separation_over_local_ilsf_fwhm=separation_m / local_fwhm_m,
            separation_over_local_pixel_width=separation_m / local_pixel_width_m,
        ))

    return M1LineSelectionAudit(
        snapshot_id=snapshot.snapshot_id,
        instrument_model_id=instrument.model_id,
        source_records=snapshot.sources,
        line_count=len(transitions),
        unique_upper_level_count=len(groups),
        distinct_upper_energy_count=distinct,
        independent_energy_contrast_count=max(0, distinct - 1),
        branching_redundancy_count=len(transitions) - len(groups),
        branch_families=families,
        upper_energy_min_eV=float(np.min(energies_eV)),
        upper_energy_max_eV=float(np.max(energies_eV)),
        upper_energy_span_eV=span_eV,
        reference_excitation_temperature_eV=reference_excitation_temperature_eV,
        energy_span_over_reference_excitation_temperature=(
            span_eV / reference_excitation_temperature_eV
        ),
        temperature_contrast_status=(
            "available_nominal_model_only" if distinct > 1
            else "unavailable_single_upper_energy"
        ),
        adjacent_pairs=tuple(pairs),
        closest_adjacent_pair=min(pairs, key=lambda pair: pair.separation_m) if pairs else None,
        adjacent_pairs_closer_than_one_fwhm=sum(
            pair.separation_over_local_ilsf_fwhm < 1.0 for pair in pairs
        ),
    )
