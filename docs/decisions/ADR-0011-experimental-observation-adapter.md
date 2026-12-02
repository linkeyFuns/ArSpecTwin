# ADR-0011: read-only experimental observation adapter

- Status: accepted as an experimental-data software boundary
- Date: 2026-09-15

## Context

The experimental intake gate validates each declared CSV independently, but downstream instrument
and inference code needs aligned arrays. Loading those arrays must not silently subtract dark
counts, interpolate calibration curves, infer missing masks, bypass human review, or discard failed
measurements.

## Decision

ArSpecTwin provides a read-only adapter from one exact intake manifest, its content-hashed audit
report, and the same data root to normalized in-memory observations. Each loaded observation keeps
the sample counts, dark counts, wavelength and uncertainty, ILSF, relative response and uncertainty,
three detector masks, source records, file hashes, calibration identity, and audit-report identity.

The adapter requires a detector mask and an explicit wavelength medium. It verifies exact pixel
alignment between the sample, dark, mask, and wavelength tables and confirms ILSF and response
coverage. Arrays are immutable and no dark subtraction, fitting, resampling, smoothing, or
uncertainty propagation occurs at this boundary.

The default `approved_only` policy loads only a human-approved intake. The explicit
`machine_valid` policy exists for software development and preserves
`approved_for_scientific_use: false`. Rejected human review is never bypassed. Every measurement
produces either a `loaded` record or a `blocked` record with a stable reason code.

## Consequences

- Later experimental files can enter through one public adapter without changing model APIs.
- Raw observations and dark frames remain distinguishable and traceable.
- Missing masks are not converted to an all-false assumption.
- Pixel mismatches and calibration coverage gaps remain visible per measurement.
- Development access cannot be confused with approval for a scientific claim.
- Later transformation stages must create separate versioned artifacts and tests.
