"""Compare declared radiative branches without equating a band sum to a lifetime."""

from __future__ import annotations

import math
from typing import Any

from arspectwin.schemas import AtomicSnapshot, WavelengthKind


def compare_radiative_coverage(
    baseline: AtomicSnapshot,
    candidate: AtomicSnapshot,
    *,
    window_nm: tuple[float, float],
) -> dict[str, Any]:
    """Require a same-source/state superset, retaining every original transition exactly.

    The result concerns known branch sums only. It grants no physical completeness,
    lifetime, population, rate-source or human-review approval.
    """
    lo, hi = window_nm
    if not all(math.isfinite(x) for x in window_nm) or not 0 < lo < hi:
        raise ValueError("positive finite increasing display window required")
    baseline = AtomicSnapshot.model_validate(baseline.model_dump())
    candidate = AtomicSnapshot.model_validate(candidate.model_dump())
    if {s.source_id: s for s in baseline.sources} != {s.source_id: s for s in candidate.sources}:
        raise ValueError("source identity mismatch: this is not a filter-only comparison")
    levels = {s.level_id: s for s in baseline.levels}
    if levels != {s.level_id: s for s in candidate.levels}:
        raise ValueError("level identity mismatch: this is not a filter-only comparison")
    for snapshot in (baseline, candidate):
        pairs = [(t.upper_level_id, t.lower_level_id) for t in snapshot.transitions]
        if len(pairs) != len(set(pairs)):
            raise ValueError("duplicate state pair would double-count a radiative branch")
        if any(
            not math.isfinite(t.einstein_a_s) or not math.isfinite(t.wavelength_nm)
            for t in snapshot.transitions
        ):
            raise ValueError("finite positive A values and wavelengths required")
    if any(not lo <= t.wavelength_nm <= hi for t in baseline.transitions):
        raise ValueError("baseline transitions lie outside the stated display window")
    old = {t.transition_id: t for t in baseline.transitions}
    wider = {t.transition_id: t for t in candidate.transitions}
    if any(wider.get(identity) != transition for identity, transition in old.items()):
        raise ValueError("retained transition missing or changed")
    rows = []
    uppers = {t.upper_level_id for t in candidate.transitions}
    for identity in sorted(uppers, key=lambda x: (levels[x].energy_eV, x)):
        before = [t for t in baseline.transitions if t.upper_level_id == identity]
        after = [t for t in candidate.transitions if t.upper_level_id == identity]
        inside = [t for t in after if lo <= t.wavelength_nm <= hi]
        a0 = math.fsum(t.einstein_a_s for t in before)
        aw = math.fsum(t.einstein_a_s for t in inside)
        a1 = math.fsum(t.einstein_a_s for t in after)
        if not all(math.isfinite(a) for a in (a0, aw, a1)):
            raise ValueError("finite radiative branch sums required")
        rows.append(
            dict(
                upper_level_id=identity,
                energy_eV=levels[identity].energy_eV,
                j_value=levels[identity].j_value,
                baseline_branch_count=len(before),
                candidate_in_window_branch_count=len(inside),
                candidate_branch_count=len(after),
                baseline_A_sum_s=a0,
                candidate_in_window_A_sum_s=aw,
                candidate_A_sum_s=a1,
                added_A_sum_s=a1 - a0,
                baseline_over_candidate_A_sum=a0 / a1,
            )
        )
    added = []
    for t in sorted(candidate.transitions, key=lambda t: (t.wavelength_nm, t.transition_id)):
        if t.transition_id in old:
            continue
        outside = not lo <= t.wavelength_nm <= hi
        reason = (
            "outside_window"
            if outside
            else "ritz_only_in_window"
            if t.wavelength_kind is WavelengthKind.RITZ and t.observed_wavelength_nm is None
            else "additional_in_window"
        )
        added.append(dict(t.model_dump(mode="json"), reason=reason))
    return dict(
        schema_version="1.0.0",
        baseline_snapshot_id=baseline.snapshot_id,
        candidate_snapshot_id=candidate.snapshot_id,
        window_nm=[lo, hi],
        baseline_transition_count=len(baseline.transitions),
        candidate_transition_count=len(candidate.transitions),
        upper_levels=rows,
        added_branches=added,
        physical_lifetime_completeness_proven=False,
        human_review_granted=False,
        population_solved=False,
        historical_inputs_modified=False,
    )
