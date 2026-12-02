# ADR-0023: same-upper-state M1 nominal line-candidate screen

- Status: accepted as an assumption-domain design ablation, not a line-selection approval
- Date: 2026-09-15

## Context

The local 4p→4s snapshot contains more transitions than the provisional 12-line subset, but no
additional 4p upper energies. Exchanging lines cannot widen the selected 4p energy interval.
However, different branches may change nominal count strength and blending. A fair M1 Fisher
comparison must retain the same upper-level set: the current M1 forward normalizes its effective
column density over *selected* upper states, so dropping one state would silently change the
parameter definition and create a spurious apparent gain.

## Decision

`screen_m1_line_candidates` compares a supplied baseline to a deterministic, explicitly
simulation-only alternative from an external transition pool. The alternative selects an
unsaturated, nominally highest isolated-peak-SNR transition per upper level and only then fills
remaining slots with strong, adequately spaced branches to match the baseline line count. Pair
spacing is checked against the local ILSF FWHM; all pool lines retain `selected`, proximity-
rejected, saturation-rejected, not-selected or not-evaluated status. It is a greedy design
comparator, not a globally optimal or human-reviewed selection.

The screen refuses to compare unequal upper-level sets or silently fall back from the restricted
flat-response, constant-Gaussian performance backend. For each valid set it reuses the existing
Asimov-count, shot/read/ADC weighted M1 Fisher grid with saturation masking and the same
instrument, excitation-temperature reference, column-density parameter, intrinsic width, crop
and fit-window contract. Both set attempts, numerical rank, available parameter standard
deviations, peak SNR and blocked/model-failed statuses are retained. A numerical comparison does
not name a scientific or experimental winner.

`M1CandidateScreenConfig` versions every ambiguous assumption; the CLI `model screen-m1-lines`
records its file hash alongside exact atomic/selection/instrument hashes and all atomic
source/version/date/hash/rights fields. It writes no third-party arrays or derived report to the
release. The local NIST-derived snapshot remains ignored with redistribution status `unknown`.
Tests use marked synthetic-only atomic/instrument fixtures, a resolution ablation, deliberately
low full-well saturation, upper-set mismatch and unsupported response backend. The selected
test-only alternative also agrees with the CPU generic-spectrometer count implementation at the
existing recorded tolerances: relative L2 below `1e-3` and maximum active-pixel relative error
below `7e-3` on a 30,001-point source grid. No candidate result uses an untested backend fallback.

## Consequences

- A bounded assumption-domain line exchange can be quantified without confusing peak SNR,
  energy leverage, Fisher precision or experimental performance.
- Human review, measured wavelength-dependent response/ILSF, line-radiance uncertainty,
  deblending, self-absorption sensitivity and independent diagnostic evidence are needed before
  finalizing an experimental line set or reporting an excitation temperature.
