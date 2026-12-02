# ADR-0012: experimental preprocessing boundary

- Status: accepted as a software interface; detector uncertainty evidence missing
- Date: 2026-09-15

## Context

The read-only observation adapter exposes aligned sample counts, matched dark counts, calibration
arrays and masks. The next boundary must support dark subtraction without modifying raw arrays or
silently assuming a detector gain, read-noise value, count distribution, negative-count clipping,
or scientific approval.

## Decision

ArSpecTwin provides a versioned preprocessing policy and an in-memory transformation that retains
every input measurement. The `dark_subtraction_enabled` switch applies exact one-to-one subtraction
only under the declared `same_exposure_and_detector_settings` contract. Its ablation override is
always recorded as `dark_subtraction_enabled: false`.

Negative corrected counts are never clipped. The policy either retains them as usable or masks them
while preserving the values and a separate negative-count mask. The default interface declares
`uncertainty_mode: unavailable` and therefore cannot claim weighted-inference readiness.

A `CountVarianceProvider` protocol permits a later, separately sourced detector-noise model. The
core checks provider identity, shape, finiteness, non-negativity, and strictly positive variance on
usable pixels. Missing or invalid providers become reason-coded blocked measurement records rather
than fallback weights.

## Consequences

- Raw and dark counts remain accessible and immutable after preprocessing.
- Dark subtraction has an explicit switch, physical matching requirement, test, and ablation path.
- Negative observations remain visible instead of becoming plausible zeros.
- No Poisson, gain, or read-noise assumption is introduced without an explicit provider.
- Weighted inference stays blocked until reviewed uncertainty inputs are supplied.
- Upstream and preprocessing failures remain one-for-one with manifest measurements.
