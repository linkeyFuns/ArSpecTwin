# ADR-0021: experimental weighted-objective boundary

- Status: accepted as a software-debug adapter, not a scientific experimental objective
- Date: 2026-09-15

## Context

The forward recorder already keeps every M1/M2 attempt, and calibrated comparison can calculate
a correlated Gaussian negative log likelihood if independently supplied count variance and an
approved full calibration covariance provider are available. Numerical readiness alone does not
authorize the provisional atomic/kinetic model, actual calibration or G2 validation for scientific
parameter inference. A scalar optimizer interface must not silently replace blocked trials with a
finite penalty or treat a provisional input as reviewed.

## Decision

`ExperimentalWeightedObjectiveAdapter` delegates every call to
`ExperimentalForwardTrialRecorder`. It exposes a reason-coded objective trial whose status is
separate from forward and weighted-likelihood status. Forward failures, unavailable weighted
likelihood and absent scientific authorization respectively block with distinct codes, without a
scalar. The scalar hook raises `ObjectiveTrialBlockedError` after the trial has been retained.

The default mode always blocks scalar use because this codebase has no completed scientific
authorization gate for experimental inverse analysis. `software_debug_only=True` permits a
finite negative log likelihood only if the existing likelihood comparison actually evaluated its
weighted path. Its result remains `scientific_use_status: not_authorized`; this flag is suitable
only for synthetic software checks and cannot be used to report physical experimental estimates.
No count variance, calibration covariance, atomic value or experimental datum is bundled by this
adapter. Excitation temperature remains distinct from electron temperature.

Tests use synthetic test-only observation/covariance fixtures to cover blocked and weighted-ready
paths, default refusal, explicit debug access, a nonfinite failed input and complete trial
retention. There is no optimizer run or experimental fit in these tests.

## Consequences

- Future orchestration can safely wire trial logging and a scalar debug hook without losing
  failed samples or confusing raw pixel comparison with a weighted objective.
- A human-approved scientific objective gate, real-data end-to-end rehearsal and experimental
  recovery/validation are separate milestones. This adapter does not satisfy them.
