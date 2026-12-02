# ADR-0007: physical-input human-review boundary

- Status: accepted
- Date: 2026-09-14

## Context

The local NIST ASD snapshot, candidate line selection, reduced-CR topology, and LXCat export can be
cross-checked by software, but scientific suitability and data-use rights require an identified
human decision. Editing the original manifests to look reviewed would destroy the distinction
between machine checks and scientific approval.

## Decision

The software creates an immutable, content-hashed review packet that resolves the exact input file
hashes, atomic provenance, selected transitions, topology states and switches, and the 14
ground-excitation mappings. It records thresholds and identifiers but excludes LXCat energy and
cross-section arrays, respecting the source's redistribution restriction.

Human approval or rejection is stored in a separate decision record bound to the packet ID and
canonical content hash. The decision must identify the reviewer, include a timezone-aware time, and
cover every checklist item exactly once. Machine generation cannot populate an approved decision.

The packet always records that no reviewed 4s-to-4p stepwise source is supplied. The corresponding
process switch remains disabled unless a separate reviewed source, physical test, and ablation path
are provided.

## Consequences

- Machine consistency is auditable without being mislabeled as scientific validation.
- Any packet change invalidates the prior human decision by hash.
- Contributor-owned cross-section tables remain local and are not copied into the tracked report.
- M2/G2 remains blocked until this and the other independent physical, calibration, observation,
  and evaluation-plan requirements are genuinely satisfied.
