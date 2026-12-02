# ADR-0022: M1 line-selection energy and spacing audit

- Status: accepted as a pre-experiment design diagnostic, not a physical-data review
- Date: 2026-09-15

## Context

The first-year plan calls for 8–12 frozen Ar I target lines and later excitation-temperature
identifiability analysis. Counting transitions alone is misleading: multiple 4p→4s branches may
share an upper level and therefore carry the same nominal Boltzmann energy coordinate. Likewise,
a nominal separation filter does not report actual spacing against the selected instrument's
wavelength-dependent ILSF and pixel geometry. The local atomic snapshot has unresolved
redistribution rights, so its numerical arrays and derived table are not added to the release.

## Decision

`audit_m1_line_selection` accepts a validated external atomic snapshot, selected transition
records, a spectrometer model and an explicit effective excitation-temperature reference. It
checks exact transition membership, one wavelength medium and instrument pixel/ILSF coverage.
It groups transitions by stable upper-level ID, counts distinct upper energies and branch
redundancy, and calculates the upper-energy span divided by the reference excitation temperature.
For a nominal Boltzmann law after degeneracy correction, this dimensionless span is the maximum
log-population contrast across the selected upper energies. It is not a fitted temperature,
uncertainty estimate or electron temperature.

For adjacent wavelength-sorted lines, the audit calculates SI separation, local interpolated
ILSF FWHM and actual local pixel width. A pair closer than one nominal FWHM is flagged as a
geometric design risk, not called unresolved; a pair farther apart is not called experimentally
resolved. The CLI `model audit-m1-lines` prints source/version/date/hash/rights plus exact input
file hashes and refuses any source drift during calculation. It writes no third-party data.

Synthetic test-only physics/design cases prove that an added branch does not increase independent
energy contrast, a coarser ILSF ablation changes the spacing flag but not atomic energy leverage,
a single upper energy cannot determine a Boltzmann slope, and medium/domain violations block.
The actual provisional Ar I selection was run locally; its rights-unknown atomic table and any
derived line-level report remain local and outside the release.

## Consequences

- Human line selection can weigh energy leverage and branching against instrument spacing,
  intensity and independent diagnostic requirements instead of treating all line counts alike.
- No choice of a new atomic line is invented by this audit. Quantitative excitation-temperature
  precision still requires response/ILSF calibration, line-radiance uncertainty, shared-branch
  covariance, blends, optical-depth checks and experimental validation.
