# Architecture decision records

Significant changes to physical assumptions, schemas, numerical tolerances, or dependencies must be
recorded here as `ADR-NNNN-short-title.md` before a released version is changed.

- `ADR-0001-general-spectrometer-domain.md`: generic OES instrument domain and calibration boundary.
- `ADR-0002-reduced-cr-topology-and-rate-boundary.md`: 15-state Ar I topology, process
  switches, closed-model boundary, and external collision-rate requirements.
- `ADR-0003-bolsig-rate-import-boundary.md`: strict CSV interchange contract, exact process
  mapping, provenance hashes, and failed-row preservation for external BOLSIG+ results.
- `ADR-0004-batch-artifact-and-failure-contract.md`: deterministic batch seeds, QC statuses,
  failure retention, tier sizes, integrity hashes, and non-overwriting artifacts.
- `ADR-0005-experimental-intake-boundary.md`: non-destructive real-data intake and human approval.
- `ADR-0006-m2-g2-readiness-gate.md`: separates prerequisite readiness from scientific evaluation.
- `ADR-0007-physical-input-human-review-boundary.md`: binds machine-generated evidence to a
  separate, identified human decision without copying restricted cross-section arrays.
- `ADR-0008-bolsig-external-run-request.md`: freezes a solver-neutral external handoff while
  preserving the boundary between request preparation and actual rate generation.
- `ADR-0009-effective-relaxation-evidence-request.md`: collects condition-specific four-state
  closure evidence without supplying universal or fabricated relaxation rates.
- `ADR-0028-argon-forward-application-boundary.md`: common forward application entry with native model contracts and replay validation.
- `ADR-0029-scientific-model-taxonomy-and-presets.md`: orthogonal scientific model taxonomy and preset mapping.
- `ADR-0030-coupled-cr-timeline-solver-boundaries.md`: coupled CR timeline solver boundaries.
- `ADR-0031-autonomous-cr-kernel-data-layers-and-external-verification.md`: autonomous CR kernel, D0–D3 data layers (orthogonal to quality/license), and independent external verification layer.
- `ADR-0032-legacy-entry-lifecycle-and-retirement-gates.md`: lifecycle classification (`Active / Research / Legacy / Retirement Candidate`) and owner-approved retirement gates for legacy scripts and portals.
