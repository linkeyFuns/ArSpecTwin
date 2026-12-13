"""Spectral peak detection, line identification, blending, and branching diagnostics (V06-03).

Reuses the audited NIST ASD coverage rows (preserving incomplete rows lacking Einstein A)
and computable AtomicSnapshot transitions. Explicitly distinguishes:
- Air vs vacuum wavelength media (converting via Peck-Reeder within 185-1700 nm only);
- Observed vs Ritz wavelengths;
- Complete computable transitions (with Einstein A) vs identification-only rows (no fabricated
  line strengths);
- Unique vs ambiguous/blended peak assignments (never auto-forcing a unique match).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.signal import find_peaks

from arspectwin.atomic.nist import NistAsdCoverageRow
from arspectwin.schemas import AtomicSnapshot, Transition, WavelengthKind, WavelengthMedium
from arspectwin.spectra.coordinates import convert_wavelength_medium
from arspectwin.spectra.photon_energy import PhotonEnergyConvention, transition_photon_energy_J

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class DetectedPeak:
    """Empirical peak measurements extracted from a 1-D spectrum."""

    peak_index: int
    wavelength_nm: float
    wavelength_medium: WavelengthMedium
    peak_height: float
    baseline: float
    prominence: float
    integrated_area: float
    fwhm_nm: float | None
    left_edge_nm: float
    right_edge_nm: float


@dataclass(frozen=True)
class CatalogLineEntry:
    """Normalized catalog line record separating computable transitions from position-only rows."""

    species: str
    source_row: int | None
    transition_id: str | None
    upper_level_id: str | None
    lower_level_id: str | None
    wavelength_nm: float
    wavelength_medium: WavelengthMedium
    wavelength_kind: WavelengthKind
    observed_wavelength_nm: float | None
    ritz_wavelength_nm: float | None
    einstein_a_s: float | None
    computable_line_strength: bool
    missing_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class LineCandidate:
    """One candidate catalog line matched to a detected spectral peak."""

    entry: CatalogLineEntry
    matched_wavelength_nm: float
    delta_wavelength_nm: float
    within_match_tolerance: bool
    within_blend_radius: bool


@dataclass(frozen=True)
class PeakIdentification:
    """Identification outcome for one detected peak with explicit ambiguity and blending flags."""

    peak: DetectedPeak
    assignment_status: Literal["unique", "ambiguous", "unmatched"]
    blended: bool
    candidates: tuple[LineCandidate, ...]
    nearby_blend_candidates: tuple[LineCandidate, ...]
    nearest_candidate_separation_nm: float | None
    resolution_adequacy: Literal["resolved", "blended_at_instrument_fwhm", "unknown_resolution"]
    uncertainty_note: str


@dataclass(frozen=True)
class BranchingRatioEntry:
    """Theoretical photon and energy branching ratios for one transition from a shared upper."""

    species: str
    upper_level_id: str
    transition_id: str
    wavelength_nm: float
    wavelength_medium: WavelengthMedium
    einstein_a_s: float
    photon_branching_ratio: float
    energy_branching_ratio: float


@dataclass(frozen=True)
class IdentificationInventorySummary:
    """Explicit separation of registered source rows vs computable quantitative transitions."""

    total_registered_rows: int
    rows_with_wavelength: int
    computable_transitions: int
    identification_only_rows: int
    by_species: dict[str, dict[str, int]]


def catalog_entries_from_nist_coverage(
    species: str,
    coverage: tuple[NistAsdCoverageRow, ...],
    snapshot: AtomicSnapshot | None = None,
) -> tuple[CatalogLineEntry, ...]:
    """Build catalog entries from full NIST coverage, keeping incomplete rows without A_ki."""
    transitions_by_id: dict[str, Transition] = (
        {t.transition_id: t for t in snapshot.transitions} if snapshot is not None else {}
    )
    entries: list[CatalogLineEntry] = []
    for row in coverage:
        pos = row.position
        if pos is None:
            continue
        transition = transitions_by_id.get(row.transition_id) if row.transition_id else None
        entries.append(
            CatalogLineEntry(
                species=species,
                source_row=row.source_row,
                transition_id=row.transition_id,
                upper_level_id=transition.upper_level_id if transition is not None else None,
                lower_level_id=transition.lower_level_id if transition is not None else None,
                wavelength_nm=pos.wavelength_nm,
                wavelength_medium=pos.wavelength_medium,
                wavelength_kind=pos.wavelength_kind,
                observed_wavelength_nm=pos.observed_wavelength_nm,
                ritz_wavelength_nm=pos.ritz_wavelength_nm,
                einstein_a_s=pos.einstein_a_s,
                computable_line_strength=(
                    row.transition_id is not None and pos.einstein_a_s is not None
                ),
                missing_fields=row.missing_fields,
            )
        )
    return tuple(entries)


def catalog_entries_from_snapshot(snapshot: AtomicSnapshot) -> tuple[CatalogLineEntry, ...]:
    """Build catalog entries from an AtomicSnapshot (all transitions are computable)."""
    levels = {lvl.level_id: lvl for lvl in snapshot.levels}
    return tuple(
        CatalogLineEntry(
            species=levels[t.upper_level_id].species,
            source_row=None,
            transition_id=t.transition_id,
            upper_level_id=t.upper_level_id,
            lower_level_id=t.lower_level_id,
            wavelength_nm=t.wavelength_nm,
            wavelength_medium=t.wavelength_medium,
            wavelength_kind=t.wavelength_kind,
            observed_wavelength_nm=t.observed_wavelength_nm,
            ritz_wavelength_nm=t.ritz_wavelength_nm,
            einstein_a_s=t.einstein_a_s,
            computable_line_strength=True,
            missing_fields=(),
        )
        for t in snapshot.transitions
    )


def summarize_catalog_inventory(
    coverage_by_species: dict[str, tuple[NistAsdCoverageRow, ...]],
) -> IdentificationInventorySummary:
    """Count total registered rows vs computable transitions (never conflating the two)."""
    total_rows = 0
    with_wl = 0
    computable = 0
    id_only = 0
    by_species: dict[str, dict[str, int]] = {}
    for species, rows in sorted(coverage_by_species.items()):
        sp_total = len(rows)
        sp_wl = sum(r.position is not None for r in rows)
        sp_comp = sum(
            r.position is not None
            and r.transition_id is not None
            and r.position.einstein_a_s is not None
            for r in rows
        )
        sp_id_only = sp_wl - sp_comp
        total_rows += sp_total
        with_wl += sp_wl
        computable += sp_comp
        id_only += sp_id_only
        by_species[species] = {
            "registered_rows": sp_total,
            "rows_with_wavelength": sp_wl,
            "computable_transitions": sp_comp,
            "identification_only_rows": sp_id_only,
        }
    return IdentificationInventorySummary(
        total_registered_rows=total_rows,
        rows_with_wavelength=with_wl,
        computable_transitions=computable,
        identification_only_rows=id_only,
        by_species=by_species,
    )


def detect_spectral_peaks(
    wavelength_nm: ArrayLike,
    intensity: ArrayLike,
    *,
    wavelength_medium: WavelengthMedium,
    min_prominence: float,
    min_height: float | None = None,
    min_distance_samples: int = 1,
    baseline: float | None = None,
) -> tuple[DetectedPeak, ...]:
    """Detect local spectral peaks and estimate center, baseline-subtracted area, and FWHM."""
    wl = np.asarray(wavelength_nm, dtype=np.float64)
    y = np.asarray(intensity, dtype=np.float64)
    if wl.ndim != 1 or y.shape != wl.shape or wl.size < 3:
        raise ValueError("wavelength_nm and intensity must be matching 1-D arrays with >= 3 points")
    if not np.all(np.isfinite(wl)) or not np.all(np.isfinite(y)) or np.any(np.diff(wl) <= 0.0):
        raise ValueError("wavelength_nm must be finite strictly increasing and intensity finite")
    if not math.isfinite(min_prominence) or min_prominence <= 0.0:
        raise ValueError("min_prominence must be finite and positive")
    if min_height is not None and not math.isfinite(min_height):
        raise ValueError("min_height must be finite when provided")
    if type(min_distance_samples) is not int or min_distance_samples < 1:
        raise ValueError("min_distance_samples must be an integer >= 1")

    base = float(np.percentile(y, 10.0)) if baseline is None else float(baseline)
    if not math.isfinite(base):
        raise ValueError("baseline must be finite")
    y_corr = y - base
    indices, props = find_peaks(
        y_corr,
        prominence=min_prominence,
        height=None if min_height is None else (min_height - base),
        distance=min_distance_samples,
    )
    if indices.size == 0:
        return ()

    peaks: list[DetectedPeak] = []
    prominences = props["prominences"]
    left_bases = props["left_bases"]
    right_bases = props["right_bases"]

    for i, idx_raw in enumerate(indices):
        idx = int(idx_raw)
        height_above = float(y_corr[idx])
        prom = float(prominences[i])
        lb = int(left_bases[i])
        rb = int(right_bases[i])

        # Centered 3-point Lagrange parabola vertex (avoids catastrophic cancellation near x1).
        center_nm = float(wl[idx])
        if 0 < idx < wl.size - 1:
            x0, x1, x2 = float(wl[idx - 1]), float(wl[idx]), float(wl[idx + 1])
            y0, y1, y2 = float(y_corr[idx - 1]), float(y_corr[idx]), float(y_corr[idx + 1])
            d0 = x0 - x1
            d2 = x2 - x1
            denom = d0 * d2 * (d0 - d2)
            if denom != 0.0:
                dy0 = y0 - y1
                dy2 = y2 - y1
                quad_a = (dy0 * d2 - dy2 * d0) / denom
                if quad_a < 0.0:
                    quad_b = (dy2 * d0 * d0 - dy0 * d2 * d2) / denom
                    vertex = x1 - quad_b / (2.0 * quad_a)
                    if x0 < vertex < x2:
                        center_nm = float(vertex)

        # Empirical FWHM via linear interpolation of half-maximum crossings within [lb, rb].
        half_max = 0.5 * height_above
        left_half: float | None = None
        for k in range(idx, lb, -1):
            if y_corr[k - 1] <= half_max <= y_corr[k] and y_corr[k] > y_corr[k - 1]:
                frac = (half_max - y_corr[k - 1]) / (y_corr[k] - y_corr[k - 1])
                left_half = float(wl[k - 1] + frac * (wl[k] - wl[k - 1]))
                break
        right_half: float | None = None
        for k in range(idx, rb):
            if y_corr[k + 1] <= half_max <= y_corr[k] and y_corr[k] > y_corr[k + 1]:
                frac = (half_max - y_corr[k + 1]) / (y_corr[k] - y_corr[k + 1])
                right_half = float(wl[k + 1] + frac * (wl[k] - wl[k + 1]))
                break
        fwhm_nm = (
            float(right_half - left_half)
            if left_half is not None and right_half is not None and right_half > left_half
            else None
        )

        seg_wl = wl[lb : rb + 1]
        seg_y = np.maximum(y_corr[lb : rb + 1], 0.0)
        area = float(np.trapezoid(seg_y, seg_wl))

        peaks.append(
            DetectedPeak(
                peak_index=idx,
                wavelength_nm=center_nm,
                wavelength_medium=wavelength_medium,
                peak_height=float(y[idx]),
                baseline=base,
                prominence=prom,
                integrated_area=area,
                fwhm_nm=fwhm_nm,
                left_edge_nm=float(wl[lb]),
                right_edge_nm=float(wl[rb]),
            )
        )
    return tuple(peaks)


def _precompute_catalog_wavelengths(
    catalog: tuple[CatalogLineEntry, ...],
    target_medium: WavelengthMedium,
) -> tuple[list[tuple[CatalogLineEntry, float]], int]:
    """Precompute catalog line wavelengths in target_medium, counting out-of-range skips."""
    resolved: list[tuple[CatalogLineEntry, float]] = []
    skipped_out_of_domain = 0
    same_medium: list[CatalogLineEntry] = []
    other_medium: list[CatalogLineEntry] = []
    for entry in catalog:
        if entry.wavelength_medium is target_medium:
            same_medium.append(entry)
        else:
            other_medium.append(entry)

    for entry in same_medium:
        resolved.append((entry, entry.wavelength_nm))

    if other_medium:
        # Peck-Reeder air/vacuum conversion is valid inside 185-1700 nm only; convert valid batch.
        valid_entries: list[CatalogLineEntry] = []
        valid_wls_m: list[float] = []
        for entry in other_medium:
            if 185.0 <= entry.wavelength_nm <= 1700.0:
                valid_entries.append(entry)
                valid_wls_m.append(entry.wavelength_nm * 1e-9)
            else:
                skipped_out_of_domain += 1
        if valid_entries:
            # Convert per source medium batch (all other_medium share the opposite medium).
            src_medium = valid_entries[0].wavelength_medium
            try:
                converted_m = convert_wavelength_medium(
                    np.asarray(valid_wls_m, dtype=np.float64),
                    source=src_medium,
                    target=target_medium,
                )
                for entry, wl_m in zip(valid_entries, converted_m.tolist(), strict=True):
                    resolved.append((entry, float(wl_m * 1e9)))
            except ValueError:
                # Fallback individually if an endpoint sits just outside dispersion bounds.
                for entry in valid_entries:
                    try:
                        conv = convert_wavelength_medium(
                            np.array([entry.wavelength_nm * 1e-9], dtype=np.float64),
                            source=entry.wavelength_medium,
                            target=target_medium,
                        )
                        resolved.append((entry, float(conv[0] * 1e9)))
                    except ValueError:
                        skipped_out_of_domain += 1
    return resolved, skipped_out_of_domain


def identify_spectral_peaks(
    peaks: tuple[DetectedPeak, ...],
    catalog: tuple[CatalogLineEntry, ...],
    *,
    match_tolerance_nm: float,
    instrument_fwhm_nm: float | None = None,
    blend_radius_multiplier: float = 1.5,
) -> tuple[PeakIdentification, ...]:
    """Match detected peaks against catalog entries with explicit blending and ambiguity."""
    if not math.isfinite(match_tolerance_nm) or match_tolerance_nm <= 0.0:
        raise ValueError("match_tolerance_nm must be finite and positive")
    if instrument_fwhm_nm is not None and (
        not math.isfinite(instrument_fwhm_nm) or instrument_fwhm_nm <= 0.0
    ):
        raise ValueError("instrument_fwhm_nm must be finite and positive when provided")
    if not math.isfinite(blend_radius_multiplier) or blend_radius_multiplier <= 0.0:
        raise ValueError("blend_radius_multiplier must be finite and positive")

    blend_radius_nm = (
        max(match_tolerance_nm, blend_radius_multiplier * instrument_fwhm_nm)
        if instrument_fwhm_nm is not None
        else match_tolerance_nm
    )

    cache_by_medium: dict[WavelengthMedium, tuple[list[tuple[CatalogLineEntry, float]], int]] = {}
    identifications: list[PeakIdentification] = []
    for peak in peaks:
        if peak.wavelength_medium not in cache_by_medium:
            cache_by_medium[peak.wavelength_medium] = _precompute_catalog_wavelengths(
                catalog, peak.wavelength_medium
            )
        resolved_catalog, skipped_out_of_domain = cache_by_medium[peak.wavelength_medium]

        matched: list[LineCandidate] = []
        nearby: list[LineCandidate] = []
        for entry, wl_nm in resolved_catalog:
            delta = peak.wavelength_nm - wl_nm
            abs_delta = abs(delta)
            if abs_delta <= blend_radius_nm:
                cand = LineCandidate(
                    entry=entry,
                    matched_wavelength_nm=wl_nm,
                    delta_wavelength_nm=delta,
                    within_match_tolerance=abs_delta <= match_tolerance_nm,
                    within_blend_radius=True,
                )
                nearby.append(cand)
                if cand.within_match_tolerance:
                    matched.append(cand)

        matched.sort(key=lambda c: abs(c.delta_wavelength_nm))
        nearby.sort(key=lambda c: abs(c.delta_wavelength_nm))

        nearest_sep: float | None = None
        if len(nearby) >= 2:
            wls = sorted(c.matched_wavelength_nm for c in nearby)
            nearest_sep = min(wls[i + 1] - wls[i] for i in range(len(wls) - 1))

        blended = len(nearby) >= 2
        out_of_domain_suffix = (
            f" ({skipped_out_of_domain} opposite-medium catalog entry/entries outside "
            "185-1700 nm Peck-Reeder air/vacuum domain could not be converted.)"
            if skipped_out_of_domain > 0
            and not (185.0 <= peak.wavelength_nm <= 1700.0)
            else ""
        )
        if len(matched) == 0:
            status: Literal["unique", "ambiguous", "unmatched"] = "unmatched"
            note = (
                f"No catalog line within +/-{match_tolerance_nm:.4g} nm "
                f"({peak.wavelength_medium.value}).{out_of_domain_suffix}"
            )
        elif len(matched) == 1 and not blended:
            status = "unique"
            only = matched[0].entry
            if only.computable_line_strength:
                note = (
                    f"Single isolated match ({only.species} {only.transition_id}, "
                    f"kind={only.wavelength_kind.value}).{out_of_domain_suffix}"
                )
            else:
                note = (
                    f"Single wavelength match ({only.species}, source_row={only.source_row}) "
                    "but Einstein A / level metadata incomplete; identification only, "
                    f"no quantitative line strength.{out_of_domain_suffix}"
                )
        else:
            status = "ambiguous"
            id_only_count = sum(not c.entry.computable_line_strength for c in nearby)
            note = (
                f"Ambiguous/blended peak: {len(matched)} candidate(s) within match tolerance and "
                f"{len(nearby)} line(s) within blend radius {blend_radius_nm:.4g} nm "
                f"({id_only_count} incomplete/identification-only); automatic unique assignment "
                f"withheld.{out_of_domain_suffix}"
            )

        if instrument_fwhm_nm is None or status == "unmatched":
            adequacy: Literal["resolved", "blended_at_instrument_fwhm", "unknown_resolution"] = (
                "unknown_resolution"
            )
        elif blended:
            adequacy = "blended_at_instrument_fwhm"
        else:
            adequacy = "resolved"

        identifications.append(
            PeakIdentification(
                peak=peak,
                assignment_status=status,
                blended=blended,
                candidates=tuple(matched),
                nearby_blend_candidates=tuple(nearby),
                nearest_candidate_separation_nm=nearest_sep,
                resolution_adequacy=adequacy,
                uncertainty_note=note,
            )
        )
    return tuple(identifications)


def compute_branching_ratios(
    snapshot: AtomicSnapshot,
    *,
    photon_energy_convention: PhotonEnergyConvention = (
        PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE
    ),
) -> dict[str, tuple[BranchingRatioEntry, ...]]:
    """Compute optically thin photon & energy branching ratios within the supplied snapshot.

    Note: Ratios are normalized over the transitions present in ``snapshot`` for each upper
    level; they represent total radiative branching fractions only when all radiative decay
    channels from that upper level are included in the snapshot.
    """
    levels = {lvl.level_id: lvl for lvl in snapshot.levels}
    by_upper: dict[str, list[Transition]] = {}
    for transition in snapshot.transitions:
        by_upper.setdefault(transition.upper_level_id, []).append(transition)

    result: dict[str, tuple[BranchingRatioEntry, ...]] = {}
    for upper_id, transitions in sorted(by_upper.items()):
        t_tuple = tuple(sorted(transitions, key=lambda t: t.wavelength_nm))
        energies_j = transition_photon_energy_J(snapshot, t_tuple, photon_energy_convention)
        a_vals = np.array([t.einstein_a_s for t in t_tuple], dtype=np.float64)
        total_a = float(np.sum(a_vals))
        energy_weights = a_vals * energies_j
        total_energy_weight = float(np.sum(energy_weights))
        species = levels[upper_id].species
        result[upper_id] = tuple(
            BranchingRatioEntry(
                species=species,
                upper_level_id=upper_id,
                transition_id=t.transition_id,
                wavelength_nm=t.wavelength_nm,
                wavelength_medium=t.wavelength_medium,
                einstein_a_s=t.einstein_a_s,
                photon_branching_ratio=float(a_val / total_a),
                energy_branching_ratio=float(ew / total_energy_weight),
            )
            for t, a_val, ew in zip(t_tuple, a_vals, energy_weights, strict=True)
        )
    return result
