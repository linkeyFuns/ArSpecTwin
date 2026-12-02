# ADR-0006: M2/G2 readiness is separate from scientific evaluation

- Status: accepted
- Date: 2026-09-14

## Context

The reduced-CR software path exists, but its real collision rates, effective 4s relaxation,
experimental calibration, observations, and human approvals do not. A stage-gate command that
silently substituted placeholders or treated parse success as scientific acceptance would permit
an invalid M2 claim.

## Decision

1. G2 has a distinct, versioned readiness audit before any trend evaluation.
2. Every prerequisite records a confined path, exact SHA-256, semantic validator, and—where
   applicable—the required approval field and accepted value.
3. Unconfigured or pending inputs are `blocked`; identity or semantic violations are `failed`.
4. Every requirement remains in the report regardless of status.
5. A successful readiness audit produces only `ready_for_evaluation` and always leaves the
   scientific decision `not_evaluated`.
6. Trend metrics, numerical thresholds, required process ablations, and failure action must be
   human-reviewed and frozen before experimental results are evaluated.
7. The repository supplies no default G2 threshold.

## Consequences

The current gate truthfully reports that G2 cannot run. External inputs can be added one at a time
without weakening provenance or confusing infrastructure readiness with model validity.
